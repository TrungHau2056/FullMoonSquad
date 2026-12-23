"""Evaluate: chuỗi phân loại mã nguyên nhân (Chain of Responsibility + Specification).

Mỗi classifier lo đúng 1 mã (hoặc 1 nhóm nhỏ). Chuỗi chạy theo `order`, classifier đầu tiên
trả Verdict là kết luận (mỗi đơn báo 1 lần, chống đếm trùng).

Thêm mã mới: viết 1 class kế thừa Classifier, gắn @register(order=...). Không sửa class cũ.

Exposure (reconciliation-rules.md mục Exposure): quyền lợi tại ngày chốt − tiền thực quy về đơn.
Dương là cửa hàng đang thiếu, âm là đang giữ thừa, 0 khi tiền không lệch (kể cả ca chỉ sai sổ).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .context import OrderContext, fee_under, n0, s, vnd

HOLD_REASONS = {"RISK_REVIEW": "đối tác đang kiểm tra rủi ro"}


def _day(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _when(iso: str) -> str:
    """2026-09-03T14:20:00+07:00 -> 14:20 ngày 03/09/2026."""
    return f"{iso[11:16]} ngày {_day(iso)}"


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
    why = "Chưa xác định được nguyên nhân chênh lệch: cần người xem."
    if c.contract and c.contract.get("fee_version_id") and c.received > c.entitled:
        why = (f"Đối tác trả {vnd(c.received)}, nhiều hơn {vnd(c.received - c.entitled)} so với mức phí shop nhập: có thể đối tác "
               "chưa áp dụng mức mới, hoặc mức phí hay ngày áp dụng nhập chưa đúng. Cần kiểm tra thông báo phí của đối tác.")
    return Verdict(code=None, exposure=c.entitled - c.received, state="NEEDS_INVESTIGATION", steps=[why]), "Fallback"


# ------------------------------------------------------------------ các classifier

@register(order=-10)
class FalsePaymentSuccess(Classifier):
    """OMS báo đã thu nhưng cổng không có giao dịch còn hiệu lực nào (chỉ có FAILED hoặc không có gì).

    Đứng trước MissingContract: đơn không có giao dịch thì cũng không có nhà cung cấp để tra hợp đồng.
    Không áp khi có payment khác đang ghi nhầm vào đơn này (đó là ORDER_MAPPING_ERROR).
    Exposure = số khách phải trả (worked_examples SAMPLE-18): khách chưa trả gì nên không có phí để trừ.
    """
    code = "FALSE_PAYMENT_SUCCESS"

    def classify(self, c):
        live = [p for p in c.pays if p["status"] in ("CAPTURED", "HELD", "PARTIAL", "PENDING", "COD")]
        if c.is_cod or live or c.claims or c.order["payment_status_reported"] != "SUCCESS":
            return None
        failed = [p for p in c.pays if p["status"] == "FAILED"]
        steps = ["Đơn báo thanh toán thành công nhưng không có giao dịch trên cổng, không có tiền đối tác trả và ngân hàng không báo có."]
        if failed:
            steps.append(f"Cổng chỉ ghi giao dịch thất bại: {', '.join(p['payment_id'] for p in failed)}.")
        else:
            steps.append("Không có giao dịch cổng nào mang mã đơn này.")
        return Verdict(self.code, c.customer_payable, needs_ai=True, steps=steps,
                       extra={"customer_payable_vnd": c.customer_payable})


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
        steps = [f"{p['payment_id']} có mã tham chiếu {s(p['provider_order_ref'])} trùng nhiều đơn của shop; "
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
        steps = [f"{p['payment_id']} ghi {p['order_id']} nhưng mã tham chiếu {s(p['provider_order_ref'])} "
                 f"là của {pt[p['payment_id']]}." for p in conflicts]
        if c.claims and not c.pays:
            steps.append(f"{c.oid} không còn giao dịch nào của riêng mình: kiểm tra đơn được trả bằng cách nào "
                         "trước khi gọi là thất thoát.")
        else:
            steps.append(f"Khoản tiền tính một lần cho {c.oid}; không thu lại khách của đơn này.")
        steps.append("Chứng từ mâu thuẫn: chưa kết luận thiếu tiền, cần kiểm tra thêm.")
        return Verdict(self.code, 0, needs_ai=True, steps=steps,
                       extra={"mapping": [(p["payment_id"], p["order_id"], pt[p["payment_id"]]) for p in conflicts]})


@register(order=10)
class CancelNotRefunded(Classifier):
    code = "CANCEL_NOT_REFUNDED"

    def classify(self, c):
        if c.order["order_status"] == "CANCELLED" and c.captured and c.refunded < c.captured_gross:
            return Verdict(self.code, -c.received if c.received else -c.entitled,
                           steps=[f"Đơn đã hủy nhưng khách đã bị trừ {vnd(c.captured_gross)}, chưa có khoản hoàn tiền nào khớp."],
                           extra={"refund_amount": c.captured_gross - c.refunded})


@register(order=12)
class DuplicateCapture(Classifier):
    code = "DUPLICATE_CAPTURE"

    def classify(self, c):
        extra_paid = c.captured_gross - c.nb.customer_paid
        if len(c.captured) > 1 and c.refunded < extra_paid:
            return Verdict(self.code, c.entitled - c.received, steps=[
                f"{len(c.captured)} giao dịch thành công cho cùng đơn ({', '.join(p['payment_id'] for p in c.captured)}), "
                f"tổng {vnd(c.captured_gross)}; chưa có khoản hoàn tiền nào khớp.",
                f"Đã nhận {vnd(c.received)} so với {vnd(c.entitled)} phải nhận theo hợp đồng."],
                extra={"refund_amount": extra_paid - c.refunded})


@register(order=20)
class RefundNotSynced(Classifier):
    """Cổng đã hoàn khách (refunds + dòng refund trên payout) nhưng sổ phải thu vẫn ghi doanh thu đơn.

    Chỉ chạy khi nguồn có ar_subledger. Quyền lợi sau hoàn = net hợp đồng − số đã hoàn
    (phí cổng không được trả lại, worked_examples SAMPLE-07).
    """
    code = "REFUND_NOT_SYNCED"

    def classify(self, c):
        if not c.ar or c.refunded <= 0 or not c.has_money_event:
            return None
        entitled = c.entitled - c.refunded
        if n0(c.ar["revenue_511_vnd"]) <= 0:  # sổ đã đảo doanh thu
            if entitled == c.received:
                return Verdict("NONE", 0, steps=["Hoàn tiền đã ghi đủ ở cổng thanh toán, tiền đối tác trả và sổ."])
            return None
        return Verdict(self.code, entitled - c.received, steps=[
            f"Cổng đã hoàn {vnd(c.refunded)} và đã trừ lại trong tiền trả shop (đơn này còn nhận {vnd(c.received)}).",
            f"Sổ phải thu vẫn ghi doanh thu {vnd(n0(c.ar['revenue_511_vnd']))}: chưa đảo doanh thu và VAT."],
            extra={"ledger_amount": c.refunded, "entitled_after_refund_vnd": entitled})


@register(order=22)
class Chargeback(Classifier):
    """Khoản đã về rồi bị ngân hàng ghi nợ tranh chấp (nối bằng mã đơn kênh trên lệnh ghi nợ)."""
    code = "CHARGEBACK"

    def classify(self, c):
        if not c.chargebacks:
            return None
        debit = -sum(b["amount_vnd"] for b in c.chargebacks)
        steps = [f"Ngân hàng ghi nợ tranh chấp {vnd(debit)} ({', '.join(b['bank_line_id'] for b in c.chargebacks)}) "
                 f"sau khi tiền đã về."]
        extra = {"chargeback_vnd": debit}
        # Danh mục nguyên nhân của BTC: khoản bị trừ gồm tiền tranh chấp cộng phí xử lý. Sao kê chỉ có một số gộp.
        if debit > c.customer_payable > 0:
            extra |= {"disputed_vnd": c.customer_payable, "dispute_fee_vnd": debit - c.customer_payable}
            steps.append(f"Trong đó {vnd(c.customer_payable)} là tiền khách đã trả; {vnd(debit - c.customer_payable)} trừ thêm "
                         "nhiều khả năng là phí xử lý tranh chấp, cần đối tác xác nhận.")
        before = c.received + debit
        steps.append(f"Đơn này đã về {vnd(before)}, sau khi bị trừ thì shop âm {vnd(-c.received)}." if c.received < 0 else
                     f"Tiền shop thực nhận cho đơn này là {vnd(c.received)}, theo hợp đồng phải là {vnd(c.entitled)}.")
        if not any(j["amount_vnd"] == debit for j in c.book.gl_for.get(c.oid, [])):
            extra["ledger_amount"] = debit
            steps.append("Sổ chưa ghi khoản bị trừ này.")
        return Verdict(self.code, c.entitled - c.received, steps=steps, extra=extra)


@register(order=25)
class PartialPayment(Classifier):
    """Cổng chỉ ghi nhận một phần số khách phải trả. Phần thiếu là công nợ khách."""
    code = "PARTIAL_PAYMENT"

    def classify(self, c):
        if not c.partial_pays or c.captured:
            return None
        paid = sum(p["amount_vnd"] or 0 for p in c.partial_pays)
        return Verdict(self.code, c.entitled - c.received, steps=[
            f"Khách mới trả {vnd(paid)} trên {vnd(c.customer_payable)} phải trả; "
            f"thiếu {vnd(c.customer_payable - paid)}."],
            extra={"paid_vnd": paid, "shortfall_vnd": c.customer_payable - paid})


@register(order=27)
class ProviderHoldPayment(Classifier):
    """Cổng/sàn giữ giao dịch (payment HELD). Quá hạn theo lịch dự kiến nội bộ thì là PROVIDER_HOLD."""

    def classify(self, c):
        if not c.held_pays or c.captured:
            return None
        reasons = sorted({s(p.get("failure_reason")) for p in c.held_pays if s(p.get("failure_reason"))})
        steps = [f"Giao dịch {', '.join(p['payment_id'] for p in c.held_pays)} đang bị đối tác giữ"
                 + (f", lý do: {', '.join(HOLD_REASONS.get(x, x) for x in reasons)}." if reasons else ".")]
        extra = {"projected_payout_date": c.sched_expected.isoformat() if c.sched_expected else None,
                 "projected_grace_end_date": c.sched_grace.isoformat() if c.sched_grace else None,
                 "hold_reason": reasons}
        if c.sched_overdue:
            steps.append(f"Đã quá ân hạn tạm tính ({c.sched_grace:%d/%m/%Y}).")
            return Verdict("PROVIDER_HOLD", c.entitled - c.received, steps=steps, extra=extra)
        return Verdict("IN_TRANSIT", 0, steps=steps + ["Còn trong hạn tạm tính, tiếp tục theo dõi."], extra=extra)


@register(order=30)
class TransferUnmatched(Classifier):
    """Chuyển khoản không có báo có mang mã tham chiếu, nhưng có báo có chưa gắn cùng số tiền.

    Ghép ứng viên theo số tiền và ngày; tên người chuyển (token) chỉ là bằng chứng phụ. Exposure 0 vì tiền
    đã vào tài khoản: đây là tiền chưa đối ứng, không phải khách chưa trả (root_causes.csv).
    """
    code = "TRANSFER_UNMATCHED"

    def classify(self, c):
        pays = c.captured or c.pending_pays
        if c.method != "TRANSFER" or c.received > 0 or not pays:
            return None
        amounts = {c.entitled} | {p["amount_vnd"] for p in pays if p.get("amount_vnd")}
        d0 = date.fromisoformat(c.order["order_time"][:10])
        cands = [b for b in c.book.unlinked_credits()
                 if b["txn_type"] == "CREDIT_TRANSFER" and b["amount_vnd"] in amounts
                 and abs((date.fromisoformat(b["value_date"]) - d0).days) <= TRANSFER_MATCH_WINDOW_DAYS]
        if not cands:
            return None
        payers = {s(p.get("payer_name")) for p in pays if s(p.get("payer_name"))}
        same_payer = [b["bank_line_id"] for b in cands if s(b.get("counterparty")) in payers]
        c.refs.extend(b["bank_line_id"] for b in cands)
        ref = s(pays[0].get("provider_txn_id"))
        steps = [f"{f'Không có báo có mang mã {ref}' if ref else 'Giao dịch chuyển khoản không có mã tham chiếu'}; có {len(cands)} báo có chưa gắn "
                 f"cùng số tiền trong ±{TRANSFER_MATCH_WINDOW_DAYS} ngày."]
        if same_payer:
            steps.append(f"Tên người chuyển trên {', '.join(same_payer)} trùng người trả của giao dịch.")
        return Verdict(self.code, 0, needs_ai=True, steps=steps,
                       extra={"candidates": [b["bank_line_id"] for b in cands], "same_payer": same_payer})


@register(order=35)
class CashDrawer(Classifier):
    """Tiền mặt không có payout: đối chiếu với biên bản kiểm quỹ cùng ngày (reconciliation-rules.md)."""

    def classify(self, c):
        if c.method != "CASH" or not c.captured:
            return None
        day = s(c.captured[0].get("captured_at") or c.captured[0].get("initiated_at"))[:10]
        drawer = c.book.drawer_for_day.get(day)
        info = {"business_date": day, "pos_cash_total_vnd": c.book.cash_total_by_day.get(day, 0)}
        if drawer:
            info |= {"expected_cash_vnd": n0(drawer["expected_cash_vnd"]),
                     "counted_cash_vnd": n0(drawer["counted_cash_vnd"]), "variance_vnd": n0(drawer["variance_vnd"])}
        if c.oid in c.book.cash_short_for:
            short, _ = c.book.cash_short_for[c.oid]
            return Verdict("CASH_DRAWER_SHORT", short, steps=[
                f"Biên bản kiểm quỹ ngày {_day(day)}: thiếu {vnd(short)} so với máy POS.",
                "Chưa xác định khoản thiếu thuộc đơn nào. Khi xuất kết quả, khoản này ghi vào đơn tiền mặt lớn nhất trong ngày theo quy ước của đề."],
                extra=info | {"shortage_vnd": short})
        if not drawer:
            c.issues.append("missing_cash_drawer")
            return Verdict("NONE", 0, steps=[f"Tiền mặt, không qua đối tác; chưa có biên bản kiểm quỹ ngày {_day(day)}."],
                           extra=info)
        note = "khớp" if n0(drawer["variance_vnd"]) >= 0 else "thiếu, chưa xác định thuộc đơn nào"
        return Verdict("NONE", 0, steps=[f"Tiền mặt, không qua đối tác; biên bản kiểm quỹ ngày {_day(day)} {note}."],
                       extra=info)


@register(order=50)
class NoMoneyEvent(Classifier):
    """Chưa phát sinh tiền phải nhận (COD chưa thu, chưa thanh toán): không phải ngoại lệ."""

    def classify(self, c):
        if not c.has_money_event:
            return Verdict("NONE", 0, state="NOT_COLLECTED" if c.is_cod else "NO_CAPTURE",
                           steps=["Chưa phát sinh tiền phải nhận, không phải ngoại lệ."])


@register(order=55)
class PayoutNetting(Classifier):
    """Payout trừ phạt gắn với đơn, trong khi hàng giao không muộn hơn cam kết."""
    code = "PAYOUT_NETTING"

    def classify(self, c):
        if not c.has_line("PENALTY"):
            return None
        o = c.order
        if not (s(o.get("delivered_at")) and s(o.get("promise_deliver_by"))
                and s(o["delivered_at"]) <= s(o["promise_deliver_by"])):
            return None  # giao trễ hoặc thiếu mốc: phạt có thể đúng, để các luật sau / người xem
        penalty = -c.line_sum("PENALTY")
        return Verdict(self.code, c.entitled - c.received, steps=[
            f"Đối tác trừ tiền phạt {vnd(penalty)} nhưng hàng giao lúc {_when(o['delivered_at'])}, "
            f"không muộn hơn hạn cam kết {_when(o['promise_deliver_by'])}."], extra={"penalty_vnd": penalty})


def _bookkeeping_from_ar(c: OrderContext) -> Verdict | None:
    """So sổ phải thu với dòng settlement cùng loại (reconciliation-rules.md, Sổ và sao kê)."""
    ar = c.ar
    steps = [f"Đã nhận {vnd(c.received)} vào ngân hàng, khớp số tiền theo hợp đồng."]
    fee_line = -c.line_sum("PAYMENT_FEE")
    fee_booked = n0(ar["fee_booked_vnd"])
    if fee_booked < fee_line:
        old = [k for k in c.book.expired_contracts(c.provider, c.contract_day) if fee_under(c, k) == fee_booked]
        if old and fee_booked > 0:
            steps.append(f"Đối tác trừ phí {vnd(fee_line)} đúng biểu phí hiện hành; sổ ghi {vnd(fee_booked)} theo "
                         f"biểu phí đã hết hiệu lực {old[0]['contract_id']} (đến {_day(old[0]['effective_to'])}).")
            return Verdict("STALE_FEE_SCHEDULE", 0, steps=steps,
                           extra={"ledger_amount": fee_line - fee_booked, "stale_contract_id": old[0]["contract_id"]})
        steps.append(f"Sổ chưa ghi đủ phí cổng: đối tác đã trừ {vnd(fee_line)}, sổ ghi {vnd(fee_booked)}.")
        return Verdict("FEE_NOT_ACCRUED", 0, steps=steps, extra={"ledger_amount": fee_line - fee_booked})
    for code, ltype, col, label in (
            ("COMMISSION_NOT_ACCRUED", "COMMISSION", "commission_booked_vnd", "hoa hồng sàn"),
            ("WITHHOLDING_NOT_ACCRUED", "WITHHOLDING", "withholding_booked_vnd", "khoản khấu trừ")):
        on_line, booked = -c.line_sum(ltype), n0(ar[col])
        if booked < on_line:
            steps.append(f"Đối tác đã trừ {label} {vnd(on_line)}, sổ mới ghi {vnd(booked)}.")
            return Verdict(code, 0, steps=steps, extra={"ledger_amount": on_line - booked})
    liability = n0(ar["liability_3387_vnd"])
    if liability and c.has_line("PLATFORM_SUBSIDY"):
        steps.append(f"Tiền sàn trả có trợ giá {vnd(c.line_sum('PLATFORM_SUBSIDY'))}; sổ chỉ ghi doanh thu hàng hóa, "
                     f"treo {vnd(liability)} ở tài khoản 3387.")
        return Verdict("PLATFORM_SUBSIDY_MISSING", 0, steps=steps, extra={"ledger_amount": liability})
    if n0(ar["open_ar_vnd"]):
        c.issues.append("open_ar_unexplained")
        steps.append(f"Sổ phải thu còn mở {vnd(n0(ar['open_ar_vnd']))} không khớp loại dòng nào: cần kế toán xem.")
    return Verdict("NONE", 0, steps=steps)


@register(order=60)
class MatchedOrFeeNotAccrued(Classifier):
    def classify(self, c):
        # Dung sai 0 ₫: nhận thiếu đi tiếp chuỗi; nhận THỪA không có giải thích thì rơi về fallback
        # (NEEDS_INVESTIGATION, exposure âm), không được báo là "khớp".
        if c.received != c.entitled:
            return None
        if c.ar:
            return _bookkeeping_from_ar(c)
        steps = [f"Đã nhận {vnd(c.received)} vào ngân hàng, khớp số tiền theo hợp đồng."]
        if c.fee_total and not any(j["account"] == "FEE_EXPENSE" for j in c.book.gl_for.get(c.oid, [])):
            steps.append(f"Sổ cái chưa có bút toán phí {vnd(c.fee_total)}.")
            return Verdict("FEE_NOT_ACCRUED", 0, steps=steps, extra={"ledger_amount": c.fee_total})
        return Verdict("NONE", 0, steps=steps)


@register(order=70)
class FeeOvercharge(Classifier):
    code = "FEE_OVERCHARGE"

    def classify(self, c):
        if c.received > 0 and c.line_fee is not None and c.line_fee > c.fee_total:
            steps = [f"Phí đã thu {vnd(c.line_fee)} lớn hơn phí hợp đồng {vnd(c.fee_total)}."]
            extra = {"overcharge_vnd": c.line_fee - c.fee_total}
            if c.rail_assumed:
                steps.append("Giả định thẻ nội địa: phí thực trừ không khớp thẻ nội địa lẫn quốc tế, phần vượt tính theo phí nội địa.")
                extra["assumption"] = "card_rail_domestic"
            return Verdict(self.code, c.entitled - c.received, steps=steps, extra=extra)


@register(order=75)
class ShippingOmitted(Classifier):
    """Khách đã trả cả ship, nhưng dòng settlement chỉ có tiền hàng."""
    code = "SHIPPING_OMITTED"

    def classify(self, c):
        ship = c.nb.shipping_customer if c.nb else 0
        if not c.lines or not ship or c.entitled - c.received != ship:
            return None
        sale = c.line_sum("SALE")
        if sale != c.customer_payable - ship:
            return None
        return Verdict(self.code, ship, steps=[
            f"Khách trả {vnd(c.customer_payable)} gồm phí ship {vnd(ship)}; đối tác chỉ trả tiền hàng {vnd(sale)}."],
            extra={"shipping_vnd": ship})


@register(order=78)
class MoneyInWallet(Classifier):
    """Sàn hoặc ví điện tử đã quyết toán đơn nhưng ngân hàng chưa nhận: tiền ở ví của shop, chỉ nhắc rút, không đòi."""

    def classify(self, c):
        if c.method not in ("ESCROW", "EWALLET") or c.received or c.held or not any(ln["line_status"] == "PAID" for ln in c.lines):
            return None
        return Verdict("IN_TRANSIT", 0, steps=[
            f"{'Sàn' if c.method == 'ESCROW' else 'Ví điện tử'} đã quyết toán {vnd(sum(ln['net_vnd'] or 0 for ln in c.lines))} nhưng tài khoản ngân hàng chưa nhận. "
            "Tiền đang ở ví của shop: rút về ngân hàng."], extra={"in_wallet": True})


@register(order=80)
class ProviderHold(Classifier):
    code = "PROVIDER_HOLD"

    def classify(self, c):
        if not c.held:
            return None
        steps = ["Đối tác đang giữ khoản tiền này."]
        if c.overdue:
            return Verdict(self.code, c.entitled - c.received, steps=steps)
        return Verdict("IN_TRANSIT", 0, steps=steps)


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
                f"Chưa thấy {vnd(gap)} về ngân hàng sau ân hạn {c.grace:%d/%m/%Y}."])
        return Verdict("IN_TRANSIT", 0, steps=[
            f"Còn trong hạn đối tác trả tiền (ân hạn tới {c.grace:%d/%m/%Y}); {vnd(gap)} đang về."])
