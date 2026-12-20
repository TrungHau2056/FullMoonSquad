"""Pha 1: đối soát hàng loạt cho mọi merchant. Không gọi AI.

Forecast → Evaluate → Analyze → Recommend, rồi lưu finding, chỉ số và ghi audit. Hành động chỉ được
lập khi người dùng xin bản nháp (POST /findings/{id}/draft).
Chạy theo merchant nên song song hóa được (merchant_id là khóa phân vùng).
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..audit.log import VN_TZ
from ..rules import calendar as cal
from ..rules.channels import recommend
from ..rules.evaluate import evaluate_merchant
from ..rules.fees import FeesOf
from ..rules.imported import with_imports
from ..rules.metrics import by_channel, merchant_summary


def merchant_ids(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT merchant_id FROM merchants ORDER BY merchant_id")]


def source_data(conn, merchant_id: str) -> dict[str, list[dict]]:
    """Mọi chứng từ của shop, gồm cả sao kê shop tự nhập."""
    return with_imports(db.MerchantScope(conn, merchant_id).load_all(), repo.imported_bank_rows(conn, merchant_id))


def analyse(conn, merchant_id: str, cutoff: date = cal.CUTOFF_DATE, fees_of: FeesOf | None = None,
            imported: list[dict] = ()) -> tuple[dict, list[dict]]:
    """Tính kết quả của một merchant, không ghi gì. Trả về (bản tổng hợp, các finding)."""
    scope = db.MerchantScope(conn, merchant_id)
    data = with_imports(scope.load_all(), imported)
    result = evaluate_merchant(data, cutoff, fees_of)
    findings = result["findings"]
    dup = {r["record_id"] for r in db.rows(conn, "SELECT record_id FROM ingest_issues WHERE merchant_id = ? "
                                                 "AND code = 'duplicate_source_row'", (merchant_id,))}
    for f in findings:
        if dup & set(f["evidence_refs"]):
            f["data_issues"] = sorted(set(f["data_issues"]) | {"duplicate_source_row"})
    shown = [f for f in findings if config.in_scope(f)]
    channels = by_channel(shown)
    merchant = data["merchants"][0]
    analysis = dict(merchant=merchant, summary=merchant_summary(shown, result["non_revenue"], result["batch_checks"]),
                    channels=channels, recommendation=recommend(merchant, channels),
                    batch_checks=result["batch_checks"], cutoff_date=cutoff.isoformat(), rule_version=config.RULE_VERSION)
    return analysis, findings


def reconcile_merchant(conn, merchant_id: str, cutoff: date = cal.CUTOFF_DATE, fees_of: FeesOf | None = None,
                       imported: list[dict] = ()) -> list[ev.Event]:
    """Tính và lưu kết quả của một merchant. Trả về các sự kiện để phát vào nhật ký.
    Bên gọi mở giao dịch."""
    analysis, findings = analyse(conn, merchant_id, cutoff, fees_of, imported)
    repo.save_findings(conn, findings)
    repo.save_analysis(conn, merchant_id, analysis)
    return [(ev.FINDING_GENERATED, "system:rule-engine", merchant_id, f["finding_id"],
             dict(finding_id=f["finding_id"], order_id=f["order_id"], code=f["root_cause_code"],
                  exposure_vnd=f["open_exposure_vnd"], priority=f["priority"], rule_version=f["rule_version"],
                  classifier=f["classifier"], source_refs=f["evidence_refs"])) for f in findings]


def reconcile_all(conn, bus: ev.EventBus) -> None:
    """Tính lại mọi merchant. Nhật ký chỉ nhận một lần cho mỗi bộ kết quả: khởi động lại mà số không đổi thì không ghi thêm."""
    # Kho chia đôi (Postgres): chỉ khóa kho chung lúc ghi nhật ký, không khóa trong vài giây tính toán.
    with db.transaction(getattr(conn, "local", conn)):
        events = [e for m in merchant_ids(conn) for e in reconcile_merchant(conn, m)]
        digest = hashlib.sha256(json.dumps(events, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        with db.transaction(conn):
            if repo.first_time(conn, f"findings:{digest}", datetime.now(VN_TZ).isoformat(timespec="seconds")):
                bus.publish_many(events)
