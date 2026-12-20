"""Forecast + Evaluate cho mọi đơn của 1 merchant. Hàm thuần, không dùng AI.

build_context (context.py) → run_chain (classifiers.py) → finding object (BRD 9.2).
"""
from __future__ import annotations

from datetime import date

from .. import config
from . import calendar as cal
from .classifiers import Verdict, run_chain
from .context import MerchantBook, OrderContext, build_context
from .fees import FeesOf
from .routing import route


DATA_MISSING_ERRORS = {"missing_contract", "missing_contract_effective_date", "unsupported_card_rail"}


def finding_status(code: str | None, money_state: str, extra: dict) -> str:
    """Trạng thái finding theo docs/tech/Sequence_Diagram.md (Status list).

    MATCHED: mọi chứng từ khớp. WAIT: trong hạn payout + 1 ngày làm việc ân hạn, hoặc chưa phát sinh tiền phải nhận
    (COD đang giao / hãng chưa thu, chưa có thanh toán thành công: reconciliation-rules.md "không có ngày payout
    kỳ vọng", không phải ngoại lệ). DATA_MISSING: thiếu hợp đồng / ngày hiệu lực / rail. NEEDS_REVIEW: bằng chứng
    mâu thuẫn mà không luật nào khớp. OPEN: luật đã xác nhận ngoại lệ.
    """
    if code == "IN_TRANSIT" or (code == "NONE" and money_state in ("NOT_COLLECTED", "NO_CAPTURE")):
        return "WAIT"
    if code == "NONE":
        return "MATCHED"
    if code is None:
        return "DATA_MISSING" if extra.get("error") in DATA_MISSING_ERRORS else "NEEDS_REVIEW"
    return "OPEN"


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
        channel=o["channel"], method=c.method, provider=c.provider, order_time=o["order_time"],
        gmv_vnd=o["gmv_vnd"], order_status=o["order_status"],
        # Để trống như tập luyện tập của BTC khi chưa có thu thành công / COD chưa thu, hoặc không xác định
        # được rail thẻ từ phí thực thu (exposure vẫn tính theo rail nội địa, xem extra.assumption).
        contractual_net_vnd=c.entitled if (c.nb and c.has_money_event and not c.rail_assumed) else None,
        entitled_net_vnd=c.entitled if c.nb else None,
        net_breakdown=c.nb.as_dict() if c.nb else None,
        contract_id=c.contract["contract_id"] if c.contract else None,
        sla_business_days=(7 if c.is_cod else int(c.contract["sla_business_days"] or 0)) if c.contract else None,
        expected_payout_date=c.expected.isoformat() if c.expected else None,
        grace_end_date=c.grace.isoformat() if c.grace else None,
        recheck_date=c.recheck.isoformat() if (c.recheck and v.code == "IN_TRANSIT") else None,
        # Tranh chấp thẻ: tiền đã về rồi mới bị ghi nợ lại, đối tác không trả chậm nên không đếm ngày trễ.
        days_overdue=(cal.days_overdue(c.expected, c.cutoff)
                      if (c.expected and is_exc and v.exposure > 0 and v.code != "CHARGEBACK") else 0),
        received_vnd=c.received,
        in_transit_vnd=(c.entitled - c.received) if v.code == "IN_TRANSIT" else 0,
        open_exposure_vnd=v.exposure, root_cause_code=v.code, category=r["category"],
        is_exception=int(is_exc), money_state=state, status=finding_status(v.code, state, v.extra),
        priority=r["priority"], owner=r["owner"],
        needs_ai=bool(v.needs_ai or r["ai"]), evidence_refs=refs,
        reasoning=c.steps + v.steps, date_reasoning=c.date_steps,
        classifier=classifier, rule_version=config.RULE_VERSION, cutoff_date=c.cutoff.isoformat(),
        data_issues=sorted(set(c.issues)),
        extra=v.extra | ({"assumption": "card_rail_domestic"} if c.rail_assumed else {}),
    ) | ({"fee_version_id": c.contract["fee_version_id"]} if c.contract and c.contract.get("fee_version_id") else {})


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
        elif (b["txn_type"] == "CASH_DEPOSIT" and b.get("counterparty_account") == owner_acc) \
                or b["txn_type"] == "OWNER_FUNDS":
            kind, note = "OWNER_FUNDS", "Chủ tự nạp tiền: không phải doanh thu; ghi nhận làm tín hiệu AML"
        else:
            kind, note = "UNKNOWN_CREDIT", "Khoản có không rõ nguồn: ghi nhận và phân loại"
        out.append(dict(bank_line_id=b["bank_line_id"], value_date=b["value_date"], amount_vnd=b["amount_vnd"],
                        txn_type=b["txn_type"], kind=kind, note=note,
                        issue_code="unlinked_transfer" if kind == "UNLINKED_TRANSFER" else "non_revenue_credit"))
    # Khoản nợ không gắn đơn (phí tài khoản...): cũng tách khỏi doanh thu, không phân bổ vào đơn.
    for b in book.data["bank_statement"]:
        if b["bank_line_id"] in book.used_bank or (b["amount_vnd"] or 0) >= 0:
            continue
        kind = "ACCOUNT_FEE" if b["txn_type"] == "ACCOUNT_FEE" else "UNKNOWN_DEBIT"
        out.append(dict(bank_line_id=b["bank_line_id"], value_date=b["value_date"], amount_vnd=b["amount_vnd"],
                        txn_type=b["txn_type"], kind=kind,
                        note="Phí dịch vụ tài khoản, không phải chi phí bán hàng của đơn" if kind == "ACCOUNT_FEE"
                        else "Khoản nợ không gắn đơn: ghi nhận và phân loại", issue_code="non_revenue_debit"))
    return out


def evaluate_merchant(data: dict[str, list[dict]], cutoff: date = cal.CUTOFF_DATE, fees_of: FeesOf | None = None) -> dict:
    """fees_of: mức phí shop nhập dùng cho từng đơn. Không truyền thì chỉ tính theo hợp đồng gốc."""
    book = MerchantBook(data)
    findings = []
    for o in data["sales_orders"]:
        if fees_of:
            book.use_fees(fees_of(o))
        findings.append(evaluate_order(book, o, cutoff))
    return dict(findings=findings, batch_checks=book.batch_checks,
                non_revenue=classify_unlinked_credits(book, findings))
