"""Pha 1: đối soát hàng loạt cho mọi merchant. Không gọi AI.

Forecast → Evaluate → Analyze → Recommend, rồi lưu finding, chỉ số và ghi audit. Hành động chỉ được
lập khi người dùng xin bản nháp (POST /findings/{id}/draft).
Chạy theo merchant nên song song hóa được (merchant_id là khóa phân vùng).
"""
from __future__ import annotations

from datetime import date

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..rules import calendar as cal
from ..rules.channels import recommend
from ..rules.evaluate import evaluate_merchant
from ..rules.metrics import by_channel, merchant_summary


def merchant_ids(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT merchant_id FROM merchants ORDER BY merchant_id")]


def reconcile_merchant(conn, bus: ev.EventBus, merchant_id: str, cutoff: date = cal.CUTOFF_DATE) -> dict:
    scope = db.MerchantScope(conn, merchant_id)
    data = scope.load_all()
    result = evaluate_merchant(data, cutoff)
    findings = result["findings"]
    dup = {r["record_id"] for r in db.rows(conn, "SELECT record_id FROM ingest_issues WHERE merchant_id = ? "
                                                 "AND code = 'duplicate_source_row'", (merchant_id,))}
    for f in findings:
        if dup & set(f["evidence_refs"]):
            f["data_issues"] = sorted(set(f["data_issues"]) | {"duplicate_source_row"})
    channels = by_channel(findings)
    merchant = data["merchants"][0]
    analysis = dict(merchant=merchant, summary=merchant_summary(findings, result["non_revenue"], result["batch_checks"]),
                    channels=channels, recommendation=recommend(merchant, channels),
                    batch_checks=result["batch_checks"], cutoff_date=cutoff.isoformat(), rule_version=config.RULE_VERSION)
    with db.transaction(conn):  # kết quả và nhật ký của một merchant vào kho cùng lúc
        repo.save_findings(conn, findings)
        repo.save_analysis(conn, merchant_id, analysis)
        bus.publish_many([
            (ev.FINDING_GENERATED, "system:rule-engine", merchant_id, f["finding_id"],
             dict(finding_id=f["finding_id"], order_id=f["order_id"], code=f["root_cause_code"],
                  exposure_vnd=f["open_exposure_vnd"], priority=f["priority"], rule_version=f["rule_version"],
                  classifier=f["classifier"], source_refs=f["evidence_refs"])) for f in findings])
    return analysis


def reconcile_all(conn, bus: ev.EventBus) -> dict[str, dict]:
    with db.transaction(conn):
        return {m: reconcile_merchant(conn, bus, m) for m in merchant_ids(conn)}
