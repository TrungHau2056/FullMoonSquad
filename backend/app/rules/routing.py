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
    "CLAIM_CARRIER": "Đề nghị đối tác chuyển tiền COD",
    "CLAIM_PROVIDER": "Đề nghị đối tác xem lại khoản đã trừ",
    "PROVIDER_REQUEST": "Đề nghị đối tác xác nhận và chuyển tiền",
    "LINK_CORRECTION": "Đề xuất sửa liên kết chứng từ",
    "COLLECT_BALANCE": "Thu nốt phần khách còn thiếu",
    "CASH_SHORTAGE_REVIEW": "Kiểm tra lại ca thu ngân, ghi nhận phần thiếu quỹ",
    "WRITE_OFF": "Đề xuất xóa khoản không thu hồi được",
    "RECEIPT_ENTRY": "Bút toán ghi nhận tiền về (Nợ 112 / Có 131)",
}
# Cùng là đòi đối tác, nhưng tên việc phải nói đúng nguyên nhân của đơn.
CLAIM_LABELS = {
    "FEE_OVERCHARGE": "Đề nghị đối tác hoàn phí thu dư",
    "CHARGEBACK": "Phản hồi tranh chấp thẻ",
    "SHIPPING_OMITTED": "Đề nghị đối tác bổ sung phí ship",
    "PAYOUT_NETTING": "Đề nghị đối tác xem lại tiền phạt",
}


WALLET_METHODS = ("EWALLET", "ESCROW")  # trả tiền vào ví hoặc số dư của shop, shop tự rút về ngân hàng
POS_CHECK_LABEL = "Kiểm tra máy POS, thu lại khách hoặc ghi nhận thất thoát"  # PROVIDER_REQUEST chưa rõ đối tác
ONLINE_CHECK_LABEL = "Kiểm tra giao dịch thanh toán, thu lại khách hoặc ghi nhận thất thoát"  # như trên, đơn online không có máy POS


def action_label(action_type: str, code: str | None, method: str | None = None) -> str:
    if action_type == "PROVIDER_REQUEST" and code == "SETTLEMENT_LATE" and method in WALLET_METHODS:
        return "Kiểm tra số dư ví đối tác"  # tiền có thể đã vào ví: xem ví, có thì rút, chưa có mới hỏi đối tác
    if action_type == "LEDGER_FIX" and code == "CHARGEBACK":
        return "Ghi sổ khoản bị trừ tranh chấp"
    return (CLAIM_LABELS.get(code) if action_type == "CLAIM_PROVIDER" else None) or ACTION_LABELS[action_type]


# Hành động thay đổi sổ sách: luôn cần 2 người duyệt (đề 6.4).
LEDGER_TYPES = {"LEDGER_FIX", "LINK_CORRECTION", "WRITE_OFF", "RECEIPT_ENTRY"}
# Loại hành động người dùng được tự lập (viết tay) khi AI không có bản nháp.
MANUAL_TYPES = {"REFUND", "LEDGER_FIX", "CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST", "LINK_CORRECTION",
                "COLLECT_BALANCE", "CASH_SHORTAGE_REVIEW"}


def route(code: str | None) -> dict:
    if code is None:
        return dict(category="unknown", priority="P1", owner="merchant_finance", ai=True)
    cat, pri, owner, ai = ROUTES[code]
    return dict(category=cat, priority=pri, owner=owner, ai=ai)


def required_approvals(action_type: str, amount: int, limit: int = config.TWO_APPROVER_THRESHOLD_VND) -> int:
    """1 người duyệt có tên; 2 người khi vượt hạn mức của shop (mặc định và tối đa 1.000.000 ₫) hoặc có sửa sổ.

    Ngưỡng áp cho từng hành động (BRD). Việc cộng dồn nhiều hành động như ghi chú BPMN còn chờ
    An Nguyên chốt (Sequence Diagram, mục "To confirm" số 5).
    """
    if action_type in LEDGER_TYPES or amount > limit:
        return 2
    return 1


def recommended_actions(f: dict, limit: int = config.TWO_APPROVER_THRESHOLD_VND) -> list[dict]:
    """Hành động rule đề xuất cho một finding (loại, số tiền, đội, số người duyệt). Chưa lưu, chưa ai lập.

    Hành động chỉ được lưu (trạng thái PROPOSED) khi người dùng xin bản nháp: AI viết lời, hoặc người tự viết.
    Ca WAIT và ca khớp không có hành động.
    """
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
        if code == "CHARGEBACK" and ex.get("ledger_amount"):  # root_causes.csv: khiếu nại, đồng thời dự phòng số đã bị trừ
            out.append(("LEDGER_FIX", ex["ledger_amount"], "merchant_finance", None))
    elif code in ("ORDER_MAPPING_ERROR", "TRANSFER_UNMATCHED"):
        amt = f["received_vnd"] or f["entitled_net_vnd"] or 0
        out.append(("LINK_CORRECTION", amt, f["owner"], None))
    elif code == "PARTIAL_PAYMENT":  # root_causes.csv: thu nốt phần thiếu hoặc điều chỉnh nếu chấp nhận giảm giá
        out.append(("COLLECT_BALANCE", exp, "merchant_finance", None))
    elif code == "CASH_DRAWER_SHORT":  # root_causes.csv: truy ca thu ngân, bồi hoàn hoặc ghi nhận thiếu quỹ
        out.append(("CASH_SHORTAGE_REVIEW", exp, "store_ops", None))
    elif code == "FALSE_PAYMENT_SUCCESS":
        out.append(("PROVIDER_REQUEST", exp, "payment_ops", f["provider"] or None))  # không có giao dịch cổng: chưa biết hỏi ai
    elif code is None:
        out.append(("LINK_CORRECTION", 0, "merchant_finance", None))

    return [dict(action_id=f"ACT-{oid}-{i}", action_type=atype, label=(POS_CHECK_LABEL if f.get("channel", "POS") == "POS" else ONLINE_CHECK_LABEL) if atype == "PROVIDER_REQUEST" and not recipient else action_label(atype, code, f.get("method")),
                 amount_vnd=int(amount or 0), owner=owner, recipient=recipient,
                 required_approvals=required_approvals(atype, int(amount or 0), limit), priority=f["priority"])
            for i, (atype, amount, owner, recipient) in enumerate(out, 1)]
