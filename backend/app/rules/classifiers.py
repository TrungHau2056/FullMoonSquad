"""Evaluate: chuỗi phân loại mã nguyên nhân (Chain of Responsibility + Specification).

Mỗi classifier lo đúng 1 mã (hoặc 1 nhóm nhỏ). Chuỗi chạy theo `order`, classifier đầu tiên
trả Verdict là kết luận (mỗi đơn báo 1 lần, chống đếm trùng).

Thêm mã mới: viết 1 class kế thừa Classifier, gắn @register(order=...). Không sửa class cũ.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .context import OrderContext, s, vnd

TRANSFER_MATCH_WINDOW_DAYS = 3


@dataclass
class Verdict:
    code: str | None
    exposure: int
    needs_ai: bool = False
    state: str | None = None
    steps: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)


class Classifier:
    code: str = ""
    order: int = 100

    def classify(self, c: OrderContext) -> Verdict | None:  # pragma: no cover - interface
        raise NotImplementedError


REGISTRY: list[Classifier] = []


def register(order: int):
    def deco(cls):
        inst = cls()
        inst.order = order
        REGISTRY.append(inst)
        REGISTRY.sort(key=lambda x: x.order)
        return cls
    return deco


def run_chain(c: OrderContext) -> tuple[Verdict, str]:
    for clf in REGISTRY:
        v = clf.classify(c)
        if v is not None:
            return v, type(clf).__name__
    return Verdict(code=None, exposure=c.entitled - c.received, state="NEEDS_INVESTIGATION",
                   steps=["Không classifier nào giải thích được chênh lệch: cần người xem."]), "Fallback"


# ------------------------------------------------------------------ các classifier

@register(order=0)
class MissingContract(Classifier):
    """Không áp được hợp đồng (thiếu, thiếu ngày hiệu lực, rail không hỗ trợ): không tính net, không đoán."""

    def classify(self, c):
        if c.contract is None:
            err = next((i for i in c.issues if i in ("missing_contract", "missing_contract_effective_date",
                                                      "unsupported_card_rail")), "missing_contract")
            return Verdict(code=None, exposure=0, state="NEEDS_INVESTIGATION", extra={"error": err})


@register(order=5)
class AmbiguousProviderRef(Classifier):
    """Mã provider trỏ tới nhiều đơn cùng merchant: mơ hồ thì NEEDS_REVIEW, không tự chọn đơn (BRD 8.2)."""

    def classify(self, c):
        if not c.ambiguous:
            return None
        steps = [f"{p['payment_id']} có mã provider {s(p['provider_order_ref'])} trùng nhiều đơn cùng merchant; "
                 "không tự chọn đơn." for p in c.ambiguous]
        return Verdict(code=None, exposure=0, state="NEEDS_INVESTIGATION", steps=steps,
                       extra={"error": "ambiguous_provider_ref",
                              "ambiguous_payments": [p["payment_id"] for p in c.ambiguous]})


# Tiền của khách (P0) đứng trước lỗi gắn mã: mỗi đơn chỉ 1 mã, nên P0 không được bị mã P1 che mất.
# An toàn vì payment đã được gán theo mã phía provider (MerchantBook.pay_target) trước khi phân loại.
@register(order=15)
class OrderMappingError(Classifier):
    """Giao dịch ghi mã đơn A nhưng mã phía provider xác định đơn B cùng merchant."""
    code = "ORDER_MAPPING_ERROR"

    def classify(self, c):
        pt = c.book.pay_target
        conflicts = [p for p in c.claims + c.pays if p["order_id"] != pt.get(p["payment_id"])]
        if not conflicts:
            return None
        steps = [f"{p['payment_id']} ghi {p['order_id']} nhưng mã provider {s(p['provider_order_ref'])} "
                 f"xác định {pt[p['payment_id']]} cùng merchant." for p in conflicts]
        steps.append("Bằng chứng mâu thuẫn: chưa kết luận thiếu tiền, chuyển Investigator.")
        return Verdict(self.code, 0, needs_ai=True, steps=steps,
                       extra={"mapping": [(p["payment_id"], p["order_id"], pt[p["payment_id"]]) for p in conflicts]})


@register(order=10)
class CancelNotRefunded(Classifier):
    code = "CANCEL_NOT_REFUNDED"

    def classify(self, c):
        if c.order["order_status"] == "CANCELLED" and c.captured and c.refunded < c.captured_gross:
            return Verdict(self.code, -c.received if c.received else -c.entitled,
                           steps=[f"Đơn đã hủy nhưng đã capture {vnd(c.captured_gross)}, chưa có refund khớp."],
                           extra={"refund_amount": c.captured_gross - c.refunded})


@register(order=12)
class DuplicateCapture(Classifier):
    code = "DUPLICATE_CAPTURE"

    def classify(self, c):
        extra_paid = c.captured_gross - c.nb.customer_paid
        if len(c.captured) > 1 and c.refunded < extra_paid:
            return Verdict(self.code, c.entitled - c.received, steps=[
                f"{len(c.captured)} capture cho cùng đơn ({', '.join(p['payment_id'] for p in c.captured)}), "
                f"tổng {vnd(c.captured_gross)}; không có refund khớp.",
                f"Đã nhận {vnd(c.received)} so với net hợp đồng {vnd(c.entitled)}."],
                extra={"refund_amount": extra_paid - c.refunded})


@register(order=40)
class FalsePaymentSuccess(Classifier):
    code = "FALSE_PAYMENT_SUCCESS"

    def classify(self, c):
        if not c.is_cod and not c.captured and c.order["payment_status_reported"] == "SUCCESS":
            return Verdict(self.code, c.entitled, needs_ai=True, steps=[
                "Đơn báo thanh toán thành công nhưng không có capture, settlement hay báo có ngân hàng."])


@register(order=50)
class NoMoneyEvent(Classifier):
    """Chưa phát sinh tiền phải nhận (COD chưa thu, chưa thanh toán): không phải ngoại lệ."""

    def classify(self, c):
        if not c.has_money_event:
            return Verdict("NONE", 0, state="NOT_COLLECTED" if c.is_cod else "NO_CAPTURE",
                           steps=["Chưa phát sinh tiền phải nhận, không phải ngoại lệ."])


@register(order=60)
class MatchedOrFeeNotAccrued(Classifier):
    def classify(self, c):
        # Dung sai 0 ₫: nhận thiếu đi tiếp chuỗi; nhận THỪA không có giải thích thì rơi về fallback
        # (NEEDS_INVESTIGATION, exposure âm), không được báo là "khớp".
        if c.received != c.entitled:
            return None
        steps = [f"Đã nhận {vnd(c.received)} vào ngân hàng, khớp net hợp đồng."]
        if c.fee_total and not any(j["account"] == "FEE_EXPENSE" for j in c.book.gl_for.get(c.oid, [])):
            steps.append(f"Sổ cái chưa có bút toán phí {vnd(c.fee_total)}.")
            return Verdict("FEE_NOT_ACCRUED", 0, steps=steps, extra={"ledger_amount": c.fee_total})
        return Verdict("NONE", 0, steps=steps)


@register(order=70)
class FeeOvercharge(Classifier):
    code = "FEE_OVERCHARGE"

    def classify(self, c):
        if c.received > 0 and c.line_fee is not None and c.line_fee > c.fee_total:
            return Verdict(self.code, c.entitled - c.received, steps=[
                f"Phí đã thu {vnd(c.line_fee)} lớn hơn phí hợp đồng {vnd(c.fee_total)}."])


@register(order=80)
class ProviderHold(Classifier):
    code = "PROVIDER_HOLD"

    def classify(self, c):
        if not c.held:
            return None
        steps = ["Dòng settlement đang ở trạng thái HELD (provider giữ tiền)."]
        if c.overdue:
            return Verdict(self.code, c.entitled - c.received, steps=steps)
        return Verdict("IN_TRANSIT", 0, steps=steps)


@register(order=90)
class TransferUnmatched(Classifier):
    """Chuyển khoản không có báo có mang mã tham chiếu, nhưng có báo có chưa gắn cùng số tiền."""
    code = "TRANSFER_UNMATCHED"

    def classify(self, c):
        if c.order["method"] != "TRANSFER" or c.received > 0:
            return None
        d0 = date.fromisoformat(c.order["order_time"][:10])
        cands = [b for b in c.book.unlinked_credits()
                 if b["txn_type"] == "CREDIT_TRANSFER" and b["amount_vnd"] == c.entitled
                 and abs((date.fromisoformat(b["value_date"]) - d0).days) <= TRANSFER_MATCH_WINDOW_DAYS]
        if not cands:
            return None
        c.refs.extend(b["bank_line_id"] for b in cands)
        return Verdict(self.code, 0, needs_ai=True, steps=[
            f"Không có báo có mang mã {c.captured[0]['provider_txn_id']}; có {len(cands)} báo có chưa gắn "
            f"cùng số tiền trong ±{TRANSFER_MATCH_WINDOW_DAYS} ngày."],
            extra={"candidates": [b["bank_line_id"] for b in cands]})


@register(order=100)
class LateOrInTransit(Classifier):
    """Chưa có tiền về: quá ân hạn là ngoại lệ, còn trong hạn là IN_TRANSIT (không phải mất tiền)."""

    def classify(self, c):
        if c.received >= c.entitled:
            return None
        gap = c.entitled - c.received
        if c.overdue:
            code = "COD_NOT_REMITTED" if c.is_cod else "SETTLEMENT_LATE"
            return Verdict(code, gap, steps=[
                f"Chưa có payout khớp sau ân hạn {c.grace:%d/%m/%Y}; còn thiếu {vnd(gap)}."])
        return Verdict("IN_TRANSIT", 0, steps=[
            f"Còn trong cửa sổ quyết toán (ân hạn tới {c.grace:%d/%m/%Y}); {vnd(gap)} đang về."])
