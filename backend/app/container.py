"""Composition root: nơi DUY NHẤT nối port với adapter cụ thể.

Đổi nguồn dữ liệu, LLM hay đối tác chỉ sửa biến môi trường hoặc file này:
  DATA_SOURCE=csv      DATA_DIR=data/fixture
  LLM_PROVIDER=mock
  DATABASE_URL=postgresql://...   (bỏ trống: SQLite)
"""
from __future__ import annotations

import os
import shutil
import threading
from dataclasses import dataclass, field

from . import config, db
from . import events as ev
from . import repository as repo
from . import telemetry
from .adapters.llm import make_provider
from .adapters.llm.faulty import FaultInjectingProvider
from .adapters.sources import SOURCES
from .agents.runner import AgentRunner
from .ai_gateway.gateway import AIGateway
from .approvals.service import ApprovalService
from .audit import log as audit
from .chat.service import ChatService
from .services.credits import CreditService
from .services.fees import FeeService
from .services.imports import ImportService
from .services.period import PeriodService
from .services.reconciliation import reconcile_all
from .services.reviews import ReviewService
from .services.shop_settings import ShopSettings
from .services.bank_view import BankView
from .services.offers import Offers
from .services.own_tasks import OwnTasks


@dataclass
class Container:
    conn: object
    bus: ev.EventBus
    gateway: AIGateway
    runner: AgentRunner
    approvals: ApprovalService
    ingest_report: dict
    root_codes: set[str]
    chat: ChatService
    fees: FeeService
    settings: ShopSettings
    tasks: OwnTasks
    bank: BankView
    offers: Offers
    imports: ImportService
    reviews: ReviewService
    credits: CreditService
    period: PeriodService
    lock: threading.RLock = field(default_factory=threading.RLock)


def build(reset: bool = True) -> Container:
    if reset and config.VAR_DIR.exists():
        shutil.rmtree(config.VAR_DIR, ignore_errors=True)
    config.VAR_DIR.mkdir(parents=True, exist_ok=True)

    source = SOURCES[os.environ.get("DATA_SOURCE", "csv")](config.DATA_DIR)
    report = source.ingest()

    conn = db.connect()
    if config.DATABASE_URL:
        from .adapters.postgres import PgState, SplitStore, Unreachable  # chỉ cần thư viện Postgres khi có dùng
        try:
            conn = SplitStore(conn, PgState(config.DATABASE_URL))
        except Unreachable as e:
            # Bản demo: thà chạy tạm để xem được số liệu còn hơn sập cả web (Supabase miễn phí tự dừng khi ít dùng).
            # Việc làm trong lúc này sẽ mất, nên phải báo rõ ở log và GET /system. Bản thật thì dừng hẳn.
            if not config.DEMO_MODE:
                raise
            telemetry.log("state_store_down", 40, error=type(e).__name__)
    repo.init(conn)
    audit.init(conn)
    bus = ev.EventBus()

    def traced(payload: dict) -> dict:
        """Gắn request_id để từ một dòng nhật ký lần ra request. Nhật ký lúc khởi động không có request nào."""
        rid = telemetry.current_request_id()
        return payload | {"request_id": rid} if rid else payload

    bus.subscribe("*", lambda et, actor, mid, sid, payload: audit.append(conn, et, actor, mid, sid, traced(payload)),
                  batch=lambda events: audit.append_many(conn, [(*e[:4], traced(e[4])) for e in events]))

    provider = make_provider(os.environ.get("LLM_PROVIDER", "mock"))
    gateway = AIGateway(provider)

    def gateway_for(simulate: str | None) -> AIGateway:
        if simulate and config.DEMO_MODE:
            return AIGateway(FaultInjectingProvider(provider, simulate))
        return gateway

    root_codes = {r["code"] for r in db.reference(conn, "root_causes")}
    runner = AgentRunner(conn, bus, gateway_for, root_codes)
    from .api.security import USERS
    approvals = ApprovalService(conn, bus, runner, USERS)
    fees, settings = FeeService(conn, bus, approvals), ShopSettings(conn, bus)
    bank = BankView(conn, bus, fees)
    c = Container(conn=conn, bus=bus, gateway=gateway, runner=runner, approvals=approvals, ingest_report=report,
                  root_codes=root_codes, chat=ChatService(conn, bus, gateway, approvals),
                  fees=fees, settings=settings, tasks=OwnTasks(conn, bus), bank=bank, offers=Offers(conn, bus, bank),
                  imports=ImportService(conn, bus, fees, settings), reviews=ReviewService(conn, bus),
                  credits=CreditService(conn, bus, fees, approvals), period=PeriodService(conn, bus, fees, approvals))
    reconcile_all(conn, bus)
    if hasattr(conn, "state"):
        copied = sum(conn.mirror(USERS).values())
        telemetry.log("mirror", rows=copied)
        if copied:
            c.fees.remirror()
    return c
