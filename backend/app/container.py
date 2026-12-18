"""Composition root: nơi DUY NHẤT nối port với adapter cụ thể.

Đổi nguồn dữ liệu, LLM hay đối tác chỉ sửa biến môi trường hoặc file này:
  DATA_SOURCE=csv      DATA_DIR=data/fixture
  LLM_PROVIDER=mock
"""
from __future__ import annotations

import os
import shutil
import threading
from dataclasses import dataclass, field

from . import config, db
from . import events as ev
from . import repository as repo
from .adapters.llm import make_provider
from .adapters.llm.faulty import FaultInjectingProvider
from .adapters.partners import MockPartners
from .adapters.sources import SOURCES
from .agents.runner import AgentRunner
from .ai_gateway.gateway import AIGateway
from .approvals.service import ApprovalService
from .audit import log as audit
from .services.reconciliation import reconcile_all


@dataclass
class Container:
    conn: object
    bus: ev.EventBus
    gateway: AIGateway
    partners: MockPartners
    runner: AgentRunner
    approvals: ApprovalService
    ingest_report: dict
    root_codes: set[str]
    lock: threading.RLock = field(default_factory=threading.RLock)


def build(reset: bool = True) -> Container:
    if reset and config.VAR_DIR.exists():
        shutil.rmtree(config.VAR_DIR, ignore_errors=True)
    config.VAR_DIR.mkdir(parents=True, exist_ok=True)

    source = SOURCES[os.environ.get("DATA_SOURCE", "csv")](config.DATA_DIR)
    report = source.ingest()

    conn = db.connect()
    repo.init(conn)
    audit.init(conn)
    bus = ev.EventBus()
    bus.subscribe("*", lambda et, actor, mid, sid, payload: audit.append(conn, et, actor, mid, sid, payload))

    provider = make_provider(os.environ.get("LLM_PROVIDER", "mock"))
    gateway = AIGateway(provider)

    def gateway_for(simulate: str | None) -> AIGateway:
        if simulate and config.DEMO_MODE:
            return AIGateway(FaultInjectingProvider(provider, simulate))
        return gateway

    root_codes = {r["code"] for r in db.reference(conn, "root_causes")}
    partners = MockPartners()
    c = Container(conn=conn, bus=bus, gateway=gateway, partners=partners,
                  runner=AgentRunner(conn, bus, gateway_for, root_codes),
                  approvals=ApprovalService(conn, bus, partners), ingest_report=report, root_codes=root_codes)
    reconcile_all(conn, bus)
    return c
