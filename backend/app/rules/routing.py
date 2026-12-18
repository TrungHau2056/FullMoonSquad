"""Bảng định tuyến mã nguyên nhân → ưu tiên, đội phụ trách, hành động đề xuất (BRD 10.2, 5.2).

Ưu tiên là tất định, không dùng AI. Mọi hành động chỉ là ĐỀ XUẤT.
"""
from __future__ import annotations

from .. import config

# code: (category, priority, owner, cần Investigator)
ROUTES: dict[str, tuple[str, str, str, bool]] = {
    "DUPLICATE_CAPTURE": ("excess", "P0", "payment_ops", False),
    "CANCEL_NOT_REFUNDED": ("excess", "P0", "merchant_finance", False),
    "CHARGEBACK": ("loss", "P0", "payment_ops", False),
    "COD_NOT_REMITTED": ("delay", "P1", "carrier_ops", False),
    "PROVIDER_HOLD": ("delay", "P1", "payment_ops", False),
    "SETTLEMENT_LATE": ("delay", "P1", "payment_ops", False),
    "FEE_OVERCHARGE": ("loss", "P1", "payment_ops", False),
    "PARTIAL_PAYMENT": ("loss", "P1", "merchant_finance", False),
    # Owner theo reference/root_causes.csv của BTC (default_owner).
    "SHIPPING_OMITTED": ("loss", "P1", "payment_ops", False),
    "PAYOUT_NETTING": ("loss", "P1", "marketplace_ops", False),
    "CASH_DRAWER_SHORT": ("loss", "P2", "store_ops", False),
    "ORDER_MAPPING_ERROR": ("bookkeeping", "P1", "payment_ops", True),
    "TRANSFER_UNMATCHED": ("bookkeeping", "P1", "bank_recon", True),
    "FALSE_PAYMENT_SUCCESS": ("loss", "P1", "payment_ops", True),
    "FEE_NOT_ACCRUED": ("bookkeeping", "P2", "merchant_finance", False),
    "COMMISSION_NOT_ACCRUED": ("bookkeeping", "P2", "merchant_finance", False),
    "PLATFORM_SUBSIDY_MISSING": ("bookkeeping", "P2", "merchant_finance", False),
    "REFUND_NOT_SYNCED": ("bookkeeping", "P2", "merchant_finance", False),
    "STALE_FEE_SCHEDULE": ("bookkeeping", "P2", "merchant_finance", False),
    "WITHHOLDING_NOT_ACCRUED": ("bookkeeping", "P2", "merchant_finance", False),
    "IN_TRANSIT": ("none", "WAIT", "", False),
    "NONE": ("none", "", "", False),
}
PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "WAIT": 3, "": 4}

ACTION_LABELS = {
    "REFUND": "Đề xuất hoàn tiền khách",
    "LEDGER_FIX": "Đề xuất bút toán sửa sổ",
    "CLAIM_CARRIER": "Hồ sơ đòi tiền hãng vận chuyển",
    "CLAIM_PROVIDER": "Hồ sơ đòi phí thu dư",
    "PROVIDER_REQUEST": "Yêu cầu provider xác nhận và chuyển tiền",
    "LINK_CORRECTION": "Đề xuất sửa liên kết chứng từ",
    "WAIT": "Chờ, không cần làm gì",
}
LEDGER_TYPES = {"LEDGER_FIX", "LINK_CORRECTION"}


def route(code: str | None) -> dict:
    if code is None:
        return dict(category="unknown", priority="P1", owner="merchant_finance", ai=True)
    cat, pri, owner, ai = ROUTES[code]
    return dict(category=cat, priority=pri, owner=owner, ai=ai)


def required_approvals(action_type: str, amount: int) -> int:
    """1 người duyệt có tên; 2 người khi > 1.000.000 ₫ hoặc có sửa sổ. WAIT không cần."""
    if action_type == "WAIT":
        return 0
    if action_type in LEDGER_TYPES or amount > config.TWO_APPROVER_THRESHOLD_VND:
        return 2
    return 1


def actions_for(f: dict) -> list[dict]:
    code = f["root_cause_code"]
    oid = f["order_id"]
    exp = f["open_exposure_vnd"]
    ex = f["extra"]
    out: list[tuple[str, int, str, str | None]] = []  # (type, amount, owner, recipient)
    if code == "DUPLICATE_CAPTURE":
        out += [("REFUND", ex.get("refund_amount", 0), "payment_ops", f"{f['provider']} (cổng thanh toán)"),
                ("LEDGER_FIX", abs(exp), "merchant_finance", None)]
    elif code == "CANCEL_NOT_REFUNDED":
        out += [("REFUND", ex.get("refund_amount", 0), "merchant_finance", f"{f['provider']} (cổng thanh toán)"),
                ("LEDGER_FIX", abs(exp), "merchant_finance", None)]
    elif code == "COD_NOT_REMITTED":
        out.append(("CLAIM_CARRIER", exp, "carrier_ops", f"{f['provider']} (hãng vận chuyển)"))
    elif code in ("SETTLEMENT_LATE", "PROVIDER_HOLD"):
        out.append(("PROVIDER_REQUEST", exp, "payment_ops", f"{f['provider']}"))
    elif code == "FEE_OVERCHARGE":
        out.append(("CLAIM_PROVIDER", exp, "payment_ops", f"{f['provider']}"))
    elif code in ("FEE_NOT_ACCRUED", "COMMISSION_NOT_ACCRUED", "WITHHOLDING_NOT_ACCRUED", "STALE_FEE_SCHEDULE",
                  "PLATFORM_SUBSIDY_MISSING", "REFUND_NOT_SYNCED"):
        out.append(("LEDGER_FIX", ex.get("ledger_amount", 0), "merchant_finance", None))
    elif code in ("CHARGEBACK", "SHIPPING_OMITTED", "PAYOUT_NETTING"):
        out.append(("CLAIM_PROVIDER", exp, f["owner"], f"{f['provider']}"))
    elif code in ("ORDER_MAPPING_ERROR", "TRANSFER_UNMATCHED"):
        amt = f["received_vnd"] or f["entitled_net_vnd"] or 0
        out.append(("LINK_CORRECTION", amt, f["owner"], None))
    elif code == "FALSE_PAYMENT_SUCCESS":
        out.append(("PROVIDER_REQUEST", exp, "payment_ops", f"{f['provider']}"))
    elif code == "IN_TRANSIT":
        out.append(("WAIT", 0, "", None))
    elif code is None:
        out.append(("LINK_CORRECTION", 0, "merchant_finance", None))

    actions = []
    for i, (atype, amount, owner, recipient) in enumerate(out, 1):
        if atype == "WAIT":
            status = "WAITING"
        elif f["needs_ai"]:
            status = "NEEDS_INVESTIGATION"
        else:
            status = "PROPOSED"
        actions.append(dict(
            action_id=f"ACT-{oid}-{i}", finding_id=f["finding_id"], merchant_id=f["merchant_id"], order_id=oid,
            action_type=atype, label=ACTION_LABELS[atype], amount_vnd=int(amount or 0), owner=owner,
            recipient=recipient, required_approvals=required_approvals(atype, int(amount or 0)),
            priority=f["priority"], status=status, maker=None, approver1=None, approver2=None,
            recheck_date=f.get("recheck_date"), evidence_refs=f["evidence_refs"]))
    return actions
