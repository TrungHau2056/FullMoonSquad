"""Forecast + Evaluate cho mọi đơn của 1 merchant. Hàm thuần, không dùng AI.

build_context (context.py) → run_chain (classifiers.py) → finding object (BRD 9.2).
"""
from __future__ import annotations

from datetime import date

from .. import config
from . import calendar as cal
from .classifiers import Verdict, run_chain
from .context import MerchantBook, OrderContext, build_context
from .routing import route


def to_finding(c: OrderContext, v: Verdict, classifier: str) -> dict:
    o = c.order
    r = route(v.code)
    is_exc = v.code not in ("NONE", "IN_TRANSIT")
    state = v.state or {"NONE": "MATCHED", "IN_TRANSIT": "IN_TRANSIT"}.get(v.code or "")
    if not state:
        if v.exposure < 0:
            state = "CUSTOMER_MONEY"
        elif v.needs_ai or v.code is None:
            state = "NEEDS_INVESTIGATION"
        elif v.exposure > 0:
            state = "SHORTAGE"
        else:
            state = "BOOKKEEPING"
    seen: set[str] = set()
    refs = [x for x in c.refs if x and not (x in seen or seen.add(x))]
    return dict(
        finding_id=f"FND-{o['order_id']}", merchant_id=o["merchant_id"], order_id=o["order_id"],
        channel=o["channel"], method=o["method"], provider=o["provider"], order_time=o["order_time"],
        gmv_vnd=o["gmv_vnd"], order_status=o["order_status"],
        contractual_net_vnd=c.entitled if (c.nb and c.has_money_event) else None,
        entitled_net_vnd=c.entitled if c.nb else None,
        net_breakdown=c.nb.as_dict() if c.nb else None,
        contract_id=c.contract["contract_id"] if c.contract else None,
        sla_business_days=(7 if c.is_cod else int(c.contract["sla_business_days"] or 0)) if c.contract else None,
        expected_payout_date=c.expected.isoformat() if c.expected else None,
        grace_end_date=c.grace.isoformat() if c.grace else None,
        recheck_date=c.recheck.isoformat() if (c.recheck and v.code == "IN_TRANSIT") else None,
        days_overdue=cal.days_overdue(c.expected, c.cutoff) if (c.expected and is_exc and v.exposure > 0) else 0,
        received_vnd=c.received,
        in_transit_vnd=(c.entitled - c.received) if v.code == "IN_TRANSIT" else 0,
        open_exposure_vnd=v.exposure, root_cause_code=v.code, category=r["category"],
        is_exception=int(is_exc), money_state=state, priority=r["priority"], owner=r["owner"],
        needs_ai=bool(v.needs_ai or r["ai"]), evidence_refs=refs,
        reasoning=c.steps + v.steps, date_reasoning=c.date_steps,
        classifier=classifier, rule_version=config.RULE_VERSION, cutoff_date=c.cutoff.isoformat(),
        data_issues=sorted(set(c.issues)),
        extra=v.extra,
    )


def evaluate_order(book: MerchantBook, o: dict, cutoff: date = cal.CUTOFF_DATE) -> dict:
    c = build_context(book, o, cutoff)
    v, name = run_chain(c)
    return to_finding(c, v, name)


def classify_unlinked_credits(book: MerchantBook, findings: list[dict]) -> list[dict]:
    """Khoản có không gắn đơn: ghi nhận và phân loại (không loại bỏ), không phân bổ vào đơn."""
    owner_acc = next((m["owner_account"] for m in book.data["merchants"]), None)
    candidate_ids = {x for f in findings for x in f["extra"].get("candidates", [])}
    out = []
    for b in book.unlinked_credits():
        if b["bank_line_id"] in candidate_ids:
            kind, note = "UNLINKED_TRANSFER", "Báo có chưa gắn đơn, chờ Investigator đề xuất liên kết"
        elif b["txn_type"] == "INTEREST":
            kind, note = "INTEREST", "Lãi tiền gửi, không phải doanh thu bán hàng"
        elif b["txn_type"] == "CASH_DEPOSIT" and b["counterparty_account"] == owner_acc:
            kind, note = "OWNER_FUNDS", "Chủ tự nạp tiền: không phải doanh thu; ghi nhận làm tín hiệu AML"
        else:
            kind, note = "UNKNOWN_CREDIT", "Khoản có không rõ nguồn: ghi nhận và phân loại"
        out.append(dict(bank_line_id=b["bank_line_id"], value_date=b["value_date"], amount_vnd=b["amount_vnd"],
                        txn_type=b["txn_type"], kind=kind, note=note,
                        issue_code="unlinked_transfer" if kind == "UNLINKED_TRANSFER" else "non_revenue_credit"))
    return out


def evaluate_merchant(data: dict[str, list[dict]], cutoff: date = cal.CUTOFF_DATE) -> dict:
    book = MerchantBook(data)
    findings = [evaluate_order(book, o, cutoff) for o in data["sales_orders"]]
    return dict(findings=findings, batch_checks=book.batch_checks,
                non_revenue=classify_unlinked_credits(book, findings))
