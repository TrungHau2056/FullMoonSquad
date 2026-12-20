"""Forecast: dựng ngữ cảnh đối soát cho 1 đơn (net hợp đồng, ngày payout, tiền đã về).

Các classifier (classifiers.py) chỉ đọc OrderContext, không tự truy vấn dữ liệu.

Mô hình nội bộ là mô hình của fixture, mở rộng thêm để chạy được dataset BTC (adapters/official.py):
- payment có thể HELD / PARTIAL / PENDING, ngoài CAPTURED / FAILED / COD;
- dòng payout có line_type (SALE, PAYMENT_FEE, COMMISSION, WITHHOLDING, SHIPPING_FEE, PLATFORM_SUBSIDY, REFUND,
  PENALTY, ADJUSTMENT), net_vnd có dấu; fixture chỉ có dòng SALE gộp gross/fee/net;
- bảng tùy chọn ar_subledger, cash_drawer_daily (fixture không có thì phần kiểm tương ứng bỏ qua).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from . import calendar as cal
from .channels import PROVIDER_NAMES
from .fees import fee_text, scope_of, with_versions
from .money import NetBreakdown, bps, contractual_net


def s(v) -> str:
    return (v or "").strip()


def dt(v: str) -> datetime:
    return datetime.fromisoformat(v)


def partner(code: str) -> str:
    """Tên đối tác để viết cho người đọc: JNT -> J&T."""
    return PROVIDER_NAMES.get(code, code)


def vnd(n: int | None) -> str:
    return "—" if n is None else f"{n:,}".replace(",", ".") + " ₫"


def n0(v) -> int:
    return int(v or 0)


def customer_payable(o: dict) -> int:
    """Số khách phải trả = seller basis − trợ giá sàn + ship khách trả (reconciliation-rules.md, Thành tiền)."""
    if o.get("customer_payable_vnd") not in (None, ""):
        return int(o["customer_payable_vnd"])
    return (n0(o["gmv_vnd"]) - n0(o["discount_merchant_vnd"]) - n0(o["platform_subsidy_vnd"])
            + n0(o["shipping_fee_customer_vnd"]))


# Trạng thái payment nội bộ có tiền thật phía cổng (không gồm FAILED).
LIVE_PAYMENT_STATES = {"CAPTURED", "HELD", "PARTIAL", "PENDING", "COD"}
# Dòng payout cộng/trừ theo hợp đồng; phần còn lại (REFUND, PENALTY, ADJUSTMENT) là sự kiện riêng.
REFUND_DONE = {"", "COMPLETED", "SUCCESS", "DONE"}


class MerchantBook:
    """Chỉ mục chứng từ của 1 merchant để ghép theo KHÓA (không dựa mô tả hay thứ tự dòng)."""

    def __init__(self, data: dict[str, list[dict]]):
        self.data = data
        self.contracts = data["merchant_provider_contracts"]  # biểu phí đang dùng, đổi bằng use_fees()
        self._by_fees: dict[tuple, list[dict]] = {(): self.contracts}
        self.orders = {o["order_id"]: o for o in data["sales_orders"]}
        self.by_ref: dict[str, list[str]] = defaultdict(list)
        for o in data["sales_orders"]:
            if s(o["channel_order_ref"]):  # mã rỗng không bao giờ được dùng để ghép
                self.by_ref[s(o["channel_order_ref"])].append(o["order_id"])

        # payment → đơn: ưu tiên mã phía provider nếu nó xác định duy nhất một đơn.
        self.pay_target: dict[str, str | None] = {}
        self.pays_for: dict[str, list[dict]] = defaultdict(list)
        self.claims_for: dict[str, list[dict]] = defaultdict(list)
        self.txn_order: dict[str, str] = {}
        # Mã provider trỏ tới nhiều đơn: mơ hồ → NEEDS_REVIEW (BRD 8.2), không tự chọn.
        self.ambiguous_for: dict[str, list[dict]] = defaultdict(list)
        for p in data["payments"]:
            hits = self.by_ref.get(s(p["provider_order_ref"]), []) if s(p["provider_order_ref"]) else []
            target = hits[0] if len(hits) == 1 else (p["order_id"] if p["order_id"] in self.orders else None)
            if len(hits) > 1 and target:
                self.ambiguous_for[target].append(p)
            self.pay_target[p["payment_id"]] = target
            if target:
                self.pays_for[target].append(p)
                if s(p["provider_txn_id"]):
                    self.txn_order[s(p["provider_txn_id"])] = target
                if p["order_id"] != target:
                    self.claims_for[p["order_id"]].append(p)

        self.settlements = {x["settlement_id"]: x for x in data["settlements"]}
        self.bank_by_e2e: dict[str, list[dict]] = defaultdict(list)
        for b in data["bank_statement"]:
            if s(b["end_to_end_id"]):
                self.bank_by_e2e[s(b["end_to_end_id"])].append(b)

        self.lines_by_settlement: dict[str, list[dict]] = defaultdict(list)
        self.lines_for: dict[str, list[dict]] = defaultdict(list)
        # Dòng không gắn được đơn (vd. adjustment không mã đơn = chi phí kỳ, reconciliation-rules.md):
        # giữ lại ở cấp batch, KHÔNG phân bổ vào đơn nào.
        self.period_lines: list[dict] = []
        for ln in data["settlement_lines"]:
            self.lines_by_settlement[ln["settlement_id"]].append(ln)
            hits = self.by_ref.get(s(ln["channel_order_ref"]), []) if s(ln["channel_order_ref"]) else []
            target = hits[0] if len(hits) == 1 else (
                self.txn_order.get(s(ln["provider_txn_id"])) if s(ln["provider_txn_id"]) else None)
            if target:
                self.lines_for[target].append(ln)
            else:
                self.period_lines.append(ln)

        # Kiểm tổng ở cấp batch trước khi quy chênh lệch cho từng đơn.
        self.batch_checks: list[dict] = []
        self.used_bank: set[str] = set()
        self.settlement_in_bank: dict[str, dict | None] = {}
        for sid, st in self.settlements.items():
            lines_total = sum(ln["net_vnd"] or 0 for ln in self.lines_by_settlement[sid])
            bank = next(iter(self.bank_by_e2e.get(s(st["bank_reference"]), [])), None)
            ok_bank = bank is not None and bank["amount_vnd"] == st["total_vnd"]
            if bank:
                self.used_bank.add(bank["bank_line_id"])
            self.settlement_in_bank[sid] = bank if ok_bank else None
            period = [ln for ln in self.lines_by_settlement[sid] if ln in self.period_lines]
            self.batch_checks.append(dict(
                settlement_id=sid, provider=st["provider"], total_vnd=st["total_vnd"], lines_total_vnd=lines_total,
                bank_line_id=bank["bank_line_id"] if bank else None,
                bank_amount_vnd=bank["amount_vnd"] if bank else None,
                lines_match=lines_total == st["total_vnd"], bank_match=ok_bank, status=st.get("status"),
                period_cost_vnd=sum(ln["net_vnd"] or 0 for ln in period),
                period_line_ids=[ln["line_id"] for ln in period]))
        for p in data["payments"]:
            for b in self.bank_by_e2e.get(s(p["provider_txn_id"]), []) if s(p["provider_txn_id"]) else []:
                self.used_bank.add(b["bank_line_id"])

        # Ghi nợ tranh chấp của cổng: sao kê BTC chỉ mang mã đơn kênh trong nội dung lệnh. Nối bằng KHÓA: một
        # token phải trùng nguyên vẹn đúng một channel_order_ref của merchant, và đơn đó phải có giao dịch với
        # chính nhà cung cấp ghi nợ. Không dựa vào câu chữ hay vị trí của mã trong nội dung.
        self.chargebacks_for: dict[str, list[dict]] = defaultdict(list)
        for b in data["bank_statement"]:
            if b.get("txn_type") != "CHARGEBACK":
                continue
            hits = {oid for tok in s(b.get("description")).split() for oid in self.by_ref.get(tok, [])}
            hits = {oid for oid in hits
                    if any(s(p.get("provider")).upper() == s(b.get("counterparty")).upper() for p in self.pays_for[oid])}
            if len(hits) == 1:
                oid = hits.pop()
                self.chargebacks_for[oid].append(b)
                self.used_bank.add(b["bank_line_id"])

        self.refunds_for = _group(data["refunds"], "order_id")
        self.ship_for = {x["order_id"]: x for x in data["cod_shipments"]}
        self.gl_for = _group(data["gl_journal"], "order_id")
        self.tickets_for = _group(data["ops_tickets"], "order_id")
        self.ar_for = {x["order_id"]: x for x in data.get("ar_subledger", [])}
        self._init_cash_drawer(data)

    def _init_cash_drawer(self, data: dict) -> None:
        """Tiền mặt không có payout: so biên bản kiểm quỹ với tổng payment CASH cùng merchant, cùng ngày.

        Thiếu quỹ gán cho đơn tiền mặt có customer_payable lớn nhất trong ngày, bằng nhau thì order_id lớn nhất
        (reconciliation-rules.md, mục Sổ và sao kê).
        """
        self.drawer_for_day = {s(d["business_date"]): d for d in data.get("cash_drawer_daily", [])}
        self.cash_orders_by_day: dict[str, list[str]] = defaultdict(list)
        self.cash_total_by_day: dict[str, int] = defaultdict(int)
        for p in data["payments"]:
            o = self.orders.get(self.pay_target.get(p["payment_id"]) or "")
            if o is None or (p.get("method") or o.get("method")) != "CASH" or p["status"] != "CAPTURED":
                continue
            day = s(p.get("captured_at") or p.get("initiated_at"))[:10]
            self.cash_orders_by_day[day].append(o["order_id"])
            self.cash_total_by_day[day] += n0(p["amount_vnd"])
        self.cash_short_for: dict[str, tuple[int, dict]] = {}
        for day, d in self.drawer_for_day.items():
            short = -n0(d["variance_vnd"])
            cands = self.cash_orders_by_day.get(day, [])
            if short > 0 and cands:
                best = max(cands, key=lambda oid: (customer_payable(self.orders[oid]), oid))
                self.cash_short_for[best] = (short, d)

    def unlinked_credits(self) -> list[dict]:
        return [b for b in self.data["bank_statement"]
                if b["bank_line_id"] not in self.used_bank and (b["amount_vnd"] or 0) > 0]

    def use_fees(self, versions: list[dict]) -> None:
        """Chọn các mức phí shop nhập cho những đơn được tính sau đó."""
        key = tuple(v["fee_version_id"] for v in versions)
        if key not in self._by_fees:
            self._by_fees[key] = with_versions(self.data["merchant_provider_contracts"], versions)
        self.contracts = self._by_fees[key]

    def base_contracts_for(self, provider: str, d: date) -> list[dict]:
        """Như contracts_for nhưng theo hợp đồng gốc, chưa áp mức phí shop nhập."""
        return self.contracts_for(provider, d, rows=self.data["merchant_provider_contracts"])

    def contracts_for(self, provider: str, d: date, method: str | None = None, rows: list[dict] | None = None) -> list[dict]:
        """Hợp đồng hiệu lực tại ngày d. Hợp đồng thiếu effective_from bị bỏ (không đoán ngày hiệu lực)."""
        iso = d.isoformat()
        return [c for c in (self.contracts if rows is None else rows)
                if c["provider"] == provider and (not method or not s(c.get("method")) or c["method"] == method)
                and s(c["effective_from"]) and c["effective_from"] <= iso
                and (not s(c["effective_to"]) or iso <= c["effective_to"])]

    def expired_contracts(self, provider: str, d: date, method: str | None = None) -> list[dict]:
        """Biểu phí cùng nhà cung cấp đã hết hiệu lực trước ngày d (dùng để nhận ra sổ nội bộ dùng biểu cũ)."""
        iso = d.isoformat()
        return [c for c in self.contracts
                if c["provider"] == provider and (not method or not s(c.get("method")) or c["method"] == method)
                and s(c["effective_to"]) and c["effective_to"] < iso]

    def undated_contracts(self, provider: str) -> list[dict]:
        return [c for c in self.contracts
                if c["provider"] == provider and not s(c["effective_from"])]


def _group(rows: list[dict], key: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        out[r[key]].append(r)
    return out


def _net_for(o: dict, c: dict) -> NetBreakdown:
    return contractual_net(
        gmv=o["gmv_vnd"], discount_merchant=o["discount_merchant_vnd"] or 0,
        platform_subsidy=o["platform_subsidy_vnd"] or 0, shipping_customer=o["shipping_fee_customer_vnd"] or 0,
        shipping_merchant=o["shipping_fee_merchant_vnd"] or 0, percent_bps=c["percent_bps"] or 0,
        fixed_fee=c["fixed_fee_vnd"] or 0, commission_bps=c["commission_bps"] or 0,
        withholding_bps=c["withholding_bps"] or 0, payment_fee_bps=c.get("payment_fee_bps") or 0)


KNOWN_RAILS = {"domestic", "international"}
RAIL_NAMES = {"domestic": "thẻ nội địa", "international": "thẻ quốc tế"}


def pick_contract(book: MerchantBook, o: dict, d: date, line_fee: int | None):
    """Rail thẻ: dùng rail có phí bằng phí đã thực thu; không khớp thì dùng nội địa.

    Trả (contract, net, ghi chú, mã lỗi). Mã lỗi theo BRD 14: missing_contract,
    missing_contract_effective_date, unsupported_card_rail.
    """
    cands = book.contracts_for(o["provider"], d)
    if not cands:
        err = "missing_contract_effective_date" if book.undated_contracts(o["provider"]) else "missing_contract"
        return None, None, None, err
    if len(cands) == 1:
        return cands[0], _net_for(o, cands[0]), None, None
    if line_fee is not None:
        for c in cands:
            nb = _net_for(o, c)
            if nb.processing_fee + nb.commission + nb.withholding == line_fee:
                return c, nb, f"{RAIL_NAMES.get(s(c['rail']), s(c['rail']))}, khớp phí đã trừ", None
        # Shop đã nhập mức mới mà đối tác còn trừ mức cũ: nhận loại thẻ theo hợp đồng gốc rồi so với mức mới của đúng loại đó.
        for b in book.base_contracts_for(o["provider"], d):
            nb = _net_for(o, b)
            if nb.processing_fee + nb.commission + nb.withholding == line_fee and (c := next((c for c in cands if scope_of(c) == scope_of(b)), None)):
                return c, _net_for(o, c), f"{RAIL_NAMES.get(s(c['rail']), s(c['rail']))}, theo mức phí cũ đối tác đang trừ", None
    c = next((c for c in cands if s(c["rail"]) == "domestic"), None)
    if c is None:
        # Nhiều hợp đồng cùng hiệu lực, không có rail nội địa để mặc định: không đoán.
        return None, None, None, "unsupported_card_rail"
    why = "chưa có phí thực trừ" if line_fee is None else "phí thực trừ không khớp thẻ nội địa lẫn quốc tế"
    return c, _net_for(o, c), f"giả định thẻ nội địa, {why}", None


@dataclass
class OrderContext:
    order: dict
    book: MerchantBook
    cutoff: date
    refs: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    date_steps: list[str] = field(default_factory=list)
    pays: list[dict] = field(default_factory=list)
    claims: list[dict] = field(default_factory=list)
    captured: list[dict] = field(default_factory=list)
    held_pays: list[dict] = field(default_factory=list)
    partial_pays: list[dict] = field(default_factory=list)
    pending_pays: list[dict] = field(default_factory=list)
    lines: list[dict] = field(default_factory=list)
    shipment: dict | None = None
    is_cod: bool = False
    has_money_event: bool = False
    provider: str = ""
    method: str = ""
    contract: dict | None = None
    nb: NetBreakdown | None = None
    line_fee: int | None = None
    rail_assumed: bool = False
    contract_day: date | None = None
    expected: date | None = None
    grace: date | None = None
    recheck: date | None = None
    # Lịch dự kiến nội bộ cho giao dịch bị giữ / thu một phần: chỉ để đánh giá quá hạn, không phải
    # ngày payout kỳ vọng chính thức (reconciliation-rules.md: "Có thể dùng lịch dự kiến nội bộ").
    sched_expected: date | None = None
    sched_grace: date | None = None
    sched_overdue: bool = False
    issues: list[str] = field(default_factory=list)
    ambiguous: list[dict] = field(default_factory=list)
    chargebacks: list[dict] = field(default_factory=list)
    ar: dict | None = None
    received: int = 0
    held: bool = False
    overdue: bool = False
    refunded: int = 0
    captured_gross: int = 0

    @property
    def oid(self) -> str:
        return self.order["order_id"]

    @property
    def entitled(self) -> int:
        return self.nb.contractual_net if self.nb else 0

    @property
    def fee_total(self) -> int:
        return (self.nb.processing_fee + self.nb.commission + self.nb.withholding) if self.nb else 0

    @property
    def customer_payable(self) -> int:
        return customer_payable(self.order)

    def line_sum(self, *types: str) -> int:
        """Tổng net (có dấu) các dòng payout của đơn theo loại."""
        return sum(ln["net_vnd"] or 0 for ln in self.lines if s(ln.get("line_type")).upper() in types)

    def has_line(self, *types: str) -> bool:
        return any(s(ln.get("line_type")).upper() in types for ln in self.lines)


def _anchor_ts(p: dict) -> datetime | None:
    v = s(p.get("captured_at")) or s(p.get("initiated_at"))
    return dt(v) if v else None


def build_context(book: MerchantBook, o: dict, cutoff: date = cal.CUTOFF_DATE) -> OrderContext:
    oid = o["order_id"]
    c = OrderContext(order=o, book=book, cutoff=cutoff)
    c.pays = book.pays_for.get(oid, [])
    c.claims = book.claims_for.get(oid, [])
    c.ambiguous = book.ambiguous_for.get(oid, [])
    if c.ambiguous:
        c.issues.append("ambiguous_provider_ref")
    c.captured = [p for p in c.pays if p["status"] == "CAPTURED"]
    c.held_pays = [p for p in c.pays if p["status"] == "HELD"]
    c.partial_pays = [p for p in c.pays if p["status"] == "PARTIAL"]
    c.pending_pays = [p for p in c.pays if p["status"] == "PENDING"]
    c.lines = book.lines_for.get(oid, [])
    c.shipment = book.ship_for.get(oid)
    c.chargebacks = book.chargebacks_for.get(oid, [])
    c.ar = book.ar_for.get(oid)
    # Đơn của BTC không ghi nhà cung cấp/phương thức: lấy từ payment đã ghép theo mã cổng, rồi tới payment
    # đang ghi nhầm vào đơn này. Fixture ghi sẵn trên đơn.
    src_pay = next(iter(c.pays or c.claims), None)
    c.provider = s(o.get("provider")) or (s(src_pay.get("provider")) if src_pay else "")
    c.method = s(o.get("method")) or (s(src_pay.get("method")) if src_pay else "")
    o = c.order = o | {"provider": c.provider, "method": c.method}
    c.is_cod = o.get("fulfillment") == "COD" or c.method == "COD"
    c.refs = [oid] + [p["payment_id"] for p in c.pays + c.claims] + [p["provider_txn_id"] for p in c.pays]
    c.refs += [ln["line_id"] for ln in c.lines] + sorted({ln["settlement_id"] for ln in c.lines} - {ln["line_id"] for ln in c.lines})
    if c.shipment:
        c.refs.append(c.shipment["shipment_id"])
    c.refs += [t["ticket_id"] for t in book.tickets_for.get(oid, [])]

    sched_ts = None
    if c.is_cod:
        anchor_ts = dt(o["order_time"])
        c.has_money_event = bool(c.shipment and c.shipment["cod_collected"] == "Y")
    else:
        caps = sorted(t for t in (_anchor_ts(p) for p in c.captured) if t)
        anchor_ts = caps[0] if caps else None
        c.has_money_event = bool(c.captured)
        others = sorted(t for t in (_anchor_ts(p) for p in c.held_pays + c.partial_pays) if t)
        sched_ts = others[0] if others else None

    contract_day = c.contract_day = (anchor_ts or sched_ts or dt(o["order_time"])).date()
    with_fee = [ln for ln in c.lines if ln["fee_vnd"] is not None]  # dòng dựng từ sao kê shop nhập không có phí
    if with_fee:
        # Phí của MỘT giao dịch (thu trùng có hai bộ dòng): gom dòng theo provider_txn_id, lấy giao dịch đầu.
        by_txn: dict[str, int] = defaultdict(int)
        for ln in with_fee:
            by_txn[s(ln["provider_txn_id"])] += ln["fee_vnd"] or 0
        first = next((s(p["provider_txn_id"]) for p in c.captured if s(p["provider_txn_id"]) in by_txn),
                     s(c.lines[0]["provider_txn_id"]))
        c.line_fee = by_txn[first]
    else:  # chưa có payout: phí cổng đang hiển thị trên payment (nếu nguồn có)
        fees = [p.get("fee_vnd") for p in c.captured + c.held_pays + c.partial_pays if p.get("fee_vnd") not in (None, "")]
        c.line_fee = int(fees[0]) if fees else None
    for p in c.pays:
        if s(p.get("card_rail")) and s(p.get("card_rail")) not in KNOWN_RAILS:
            c.issues.append("unsupported_card_rail")
    if not c.provider:
        c.issues.append("missing_contract")
        c.steps.append("Không có giao dịch cổng nào cho đơn nên không xác định được đối tác và hợp đồng.")
        c.date_steps.append("Không có giao dịch nên không có ngày tiền về.")
        c.refs += [j["journal_id"] for j in book.gl_for.get(oid, [])]
        return c
    c.contract, c.nb, rail_note, err = pick_contract(book, o, contract_day, c.line_fee)
    if c.contract is None:
        c.issues.append(err)
        c.steps.append({
            "missing_contract": f"Không có hợp đồng {partner(c.provider)} hiệu lực ngày {contract_day:%d/%m/%Y}.",
            "missing_contract_effective_date": f"Hợp đồng {partner(c.provider)} thiếu ngày hiệu lực, không áp được.",
            "unsupported_card_rail": f"{partner(c.provider)} có nhiều mức phí theo loại thẻ, phí đã trừ không khớp mức nào và không có mức thẻ nội địa.",
        }[err])
        c.date_steps.append("Không có hợp đồng áp được nên chưa tính ngày tiền về.")
        return c
    # Phí đã thu không khớp rail nào: exposure tính theo rail nội địa và ghi là giả định
    # (reconciliation-rules.md; tập luyện tập để trống net hợp đồng của các đơn này).
    c.rail_assumed = bool(rail_note and "không khớp" in rail_note and c.line_fee is not None)
    c.refs.append(c.contract["contract_id"])
    nb = c.nb
    if c.contract.get("fee_version_id"):
        c.steps.append(f"Mức phí {partner(c.provider)} do shop nhập" + (f" ({rail_note})" if rail_note else "")
                       + f": {fee_text(c.contract)}, áp dụng từ {date.fromisoformat(c.contract['effective_from']):%d/%m/%Y}.")
    else:
        c.steps.append(f"Hợp đồng {c.contract['contract_id']} ({partner(c.provider)}" + (f", {rail_note}" if rail_note else "")
                       + f"), hiệu lực ngày {contract_day:%d/%m/%Y}.")
    c.steps.append(
        f"Tiền hàng {vnd(nb.seller_basis)}"
        + (f" + trợ giá {vnd(nb.platform_subsidy)}" if nb.platform_subsidy else "")
        + (f" + phí ship khách trả {vnd(nb.shipping_customer)}" if nb.shipping_customer else "")
        + f" − phí thanh toán {vnd(nb.processing_fee)}"
        + (f" − hoa hồng {vnd(nb.commission)}" if nb.commission else "")
        + (f" − khấu trừ {vnd(nb.withholding)}" if nb.withholding else "")
        + (f" − phí ship shop chịu {vnd(nb.shipping_merchant)}" if nb.shipping_merchant else "")
        + f" = phải nhận {vnd(nb.contractual_net)}.")

    cutoff_hour = None if c.contract["cutoff_hour"] in (None, "") else int(c.contract["cutoff_hour"])
    sla = 7 if c.is_cod else int(c.contract["sla_business_days"] or 0)
    if c.has_money_event and anchor_ts:
        anchor = cal.anchor_day(anchor_ts, cutoff_hour)
        c.expected = cal.add_business_days(anchor, sla)
        c.grace = cal.grace_end(c.expected)
        c.recheck = cal.recheck_date(c.expected)
        label = "Đặt đơn (COD)" if c.is_cod else "Khách thanh toán"
        c.date_steps.append(f"{label} lúc {anchor_ts:%H:%M} ngày {anchor_ts:%d/%m/%Y}.")
        if anchor != anchor_ts.date():
            c.date_steps.append(f"Vào ngày nghỉ hoặc sau giờ chốt nên bắt đầu đếm từ {anchor:%d/%m/%Y}.")
        c.date_steps.append(f"Cộng {sla} ngày làm việc: dự kiến {c.expected:%d/%m/%Y}, ân hạn tới {c.grace:%d/%m/%Y}.")
        c.overdue = cal.is_overdue(c.expected, cutoff)
    elif c.is_cod:
        c.issues.append("no_payout_date")
        c.date_steps.append("Hãng chưa xác nhận đã thu COD nên chưa có ngày tiền về.")
    else:
        c.issues.append("no_payout_date")
        c.date_steps.append("Chưa có giao dịch thành công đủ tiền nên chưa có ngày dự kiến tiền về.")
        if sched_ts:
            c.sched_expected = cal.expected_payout(sched_ts, cutoff_hour, sla)
            c.sched_grace = cal.grace_end(c.sched_expected)
            c.sched_overdue = cal.is_overdue(c.sched_expected, cutoff)
            c.date_steps.append(
                f"Ngày tạm tính để theo dõi: từ {sched_ts:%H:%M} ngày {sched_ts:%d/%m/%Y}, "
                f"cộng {sla} ngày làm việc là {c.sched_expected:%d/%m/%Y}, ân hạn tới {c.sched_grace:%d/%m/%Y}.")

    for ln in c.lines:
        bank = book.settlement_in_bank.get(ln["settlement_id"])
        if ln["line_status"] == "PAID" and bank:
            c.received += ln["net_vnd"] or 0
            c.refs.append(bank["bank_line_id"])
    if c.method == "TRANSFER":
        for p in c.captured:
            for b in book.bank_by_e2e.get(s(p["provider_txn_id"]), []):
                c.received += b["amount_vnd"]
                c.refs.append(b["bank_line_id"])
    for b in c.chargebacks:  # tiền đã về rồi bị ghi nợ lại
        c.received += b["amount_vnd"]
        c.refs.append(b["bank_line_id"])
    c.held = any(ln["line_status"] == "HELD" for ln in c.lines) or bool(c.held_pays)
    c.refunded = sum(r["amount_vnd"] or 0 for r in book.refunds_for.get(oid, [])
                     if s(r.get("status")).upper() in REFUND_DONE)
    c.refs += [r["refund_id"] for r in book.refunds_for.get(oid, [])]
    c.captured_gross = sum(p["amount_vnd"] or 0 for p in c.captured)
    c.refs += [j["journal_id"] for j in book.gl_for.get(oid, [])]
    return c


def fee_under(c: OrderContext, contract: dict) -> int:
    """Phí xử lý theo một biểu phí bất kỳ (dùng để so sổ nội bộ với biểu cũ)."""
    cp = c.customer_payable
    return (bps(cp, n0(contract["percent_bps"])) + n0(contract["fixed_fee_vnd"])
            + bps(cp, n0(contract.get("payment_fee_bps"))))
