"""Forecast: dựng ngữ cảnh đối soát cho 1 đơn (net hợp đồng, ngày payout, tiền đã về).

Các classifier (classifiers.py) chỉ đọc OrderContext, không tự truy vấn dữ liệu.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from . import calendar as cal
from .money import NetBreakdown, contractual_net


def s(v) -> str:
    return (v or "").strip()


def dt(v: str) -> datetime:
    return datetime.fromisoformat(v)


def vnd(n: int | None) -> str:
    return "—" if n is None else f"{n:,}".replace(",", ".") + " ₫"


class MerchantBook:
    """Chỉ mục chứng từ của 1 merchant để ghép theo KHÓA (không dựa mô tả hay thứ tự dòng)."""

    def __init__(self, data: dict[str, list[dict]]):
        self.data = data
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
        for ln in data["settlement_lines"]:
            self.lines_by_settlement[ln["settlement_id"]].append(ln)
            hits = self.by_ref.get(s(ln["channel_order_ref"]), []) if s(ln["channel_order_ref"]) else []
            target = hits[0] if len(hits) == 1 else (
                self.txn_order.get(s(ln["provider_txn_id"])) if s(ln["provider_txn_id"]) else None)
            if target:
                self.lines_for[target].append(ln)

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
            self.batch_checks.append(dict(
                settlement_id=sid, provider=st["provider"], total_vnd=st["total_vnd"], lines_total_vnd=lines_total,
                bank_line_id=bank["bank_line_id"] if bank else None,
                bank_amount_vnd=bank["amount_vnd"] if bank else None,
                lines_match=lines_total == st["total_vnd"], bank_match=ok_bank, status=st.get("status")))
        for p in data["payments"]:
            for b in self.bank_by_e2e.get(s(p["provider_txn_id"]), []) if s(p["provider_txn_id"]) else []:
                self.used_bank.add(b["bank_line_id"])

        self.refunds_for = _group(data["refunds"], "order_id")
        self.ship_for = {x["order_id"]: x for x in data["cod_shipments"]}
        self.gl_for = _group(data["gl_journal"], "order_id")
        self.tickets_for = _group(data["ops_tickets"], "order_id")

    def unlinked_credits(self) -> list[dict]:
        return [b for b in self.data["bank_statement"]
                if b["bank_line_id"] not in self.used_bank and (b["amount_vnd"] or 0) > 0]

    def contracts_for(self, provider: str, d: date) -> list[dict]:
        """Hợp đồng hiệu lực tại ngày d. Hợp đồng thiếu effective_from bị bỏ (không đoán ngày hiệu lực)."""
        iso = d.isoformat()
        return [c for c in self.data["merchant_provider_contracts"]
                if c["provider"] == provider and s(c["effective_from"]) and c["effective_from"] <= iso
                and (not s(c["effective_to"]) or iso <= c["effective_to"])]

    def undated_contracts(self, provider: str) -> list[dict]:
        return [c for c in self.data["merchant_provider_contracts"]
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
                return c, nb, f"rail {c['rail']}, phí khớp phí đã thu", None
    c = next((c for c in cands if s(c["rail"]) == "domestic"), None)
    if c is None:
        # Nhiều hợp đồng cùng hiệu lực, không có rail nội địa để mặc định: không đoán.
        return None, None, None, "unsupported_card_rail"
    return c, _net_for(o, c), "rail domestic, phí đã thu không khớp rail nào nên dùng nội địa", None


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
    lines: list[dict] = field(default_factory=list)
    shipment: dict | None = None
    is_cod: bool = False
    has_money_event: bool = False
    contract: dict | None = None
    nb: NetBreakdown | None = None
    line_fee: int | None = None
    expected: date | None = None
    grace: date | None = None
    recheck: date | None = None
    issues: list[str] = field(default_factory=list)
    ambiguous: list[dict] = field(default_factory=list)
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


def build_context(book: MerchantBook, o: dict, cutoff: date = cal.CUTOFF_DATE) -> OrderContext:
    oid = o["order_id"]
    c = OrderContext(order=o, book=book, cutoff=cutoff)
    c.pays = book.pays_for.get(oid, [])
    c.claims = book.claims_for.get(oid, [])
    c.ambiguous = book.ambiguous_for.get(oid, [])
    if c.ambiguous:
        c.issues.append("ambiguous_provider_ref")
    c.captured = [p for p in c.pays if p["status"] == "CAPTURED"]
    c.lines = book.lines_for.get(oid, [])
    c.shipment = book.ship_for.get(oid)
    c.is_cod = o["fulfillment"] == "COD" or o["method"] == "COD"
    c.refs = [oid] + [p["payment_id"] for p in c.pays + c.claims] + [p["provider_txn_id"] for p in c.pays]
    c.refs += [ln["line_id"] for ln in c.lines] + sorted({ln["settlement_id"] for ln in c.lines})
    if c.shipment:
        c.refs.append(c.shipment["shipment_id"])
    c.refs += [t["ticket_id"] for t in book.tickets_for.get(oid, [])]

    if c.is_cod:
        anchor_ts = dt(o["order_time"])
        c.has_money_event = bool(c.shipment and c.shipment["cod_collected"] == "Y")
    else:
        caps = sorted(p["captured_at"] for p in c.captured if p["captured_at"])
        anchor_ts = dt(caps[0]) if caps else None
        c.has_money_event = bool(c.captured)

    contract_day = (anchor_ts or dt(o["order_time"])).date()
    c.line_fee = c.lines[0]["fee_vnd"] if c.lines else None
    for p in c.pays:
        if s(p.get("card_rail")) and s(p.get("card_rail")) not in KNOWN_RAILS:
            c.issues.append("unsupported_card_rail")
    c.contract, c.nb, rail_note, err = pick_contract(book, o, contract_day, c.line_fee)
    if c.contract is None:
        c.issues.append(err)
        c.steps.append({
            "missing_contract": f"Không có hợp đồng {o['provider']} hiệu lực tại {contract_day:%d/%m/%Y}.",
            "missing_contract_effective_date": f"Hợp đồng {o['provider']} thiếu ngày hiệu lực, không áp được.",
            "unsupported_card_rail": f"Nhiều rail {o['provider']} cùng hiệu lực, phí đã thu không khớp và không có rail nội địa.",
        }[err])
        c.date_steps.append("Không có hợp đồng áp được nên chưa tính ngày payout.")
        return c
    c.refs.append(c.contract["contract_id"])
    nb = c.nb
    c.steps.append(f"Hợp đồng {c.contract['contract_id']} ({o['provider']}" + (f", {rail_note}" if rail_note else "")
                   + f"), hiệu lực tại {contract_day:%d/%m/%Y}.")
    c.steps.append(
        f"Seller basis {vnd(nb.seller_basis)}"
        + (f" + trợ giá {vnd(nb.platform_subsidy)}" if nb.platform_subsidy else "")
        + (f" + ship khách trả {vnd(nb.shipping_customer)}" if nb.shipping_customer else "")
        + f" − phí xử lý {vnd(nb.processing_fee)}"
        + (f" − hoa hồng {vnd(nb.commission)}" if nb.commission else "")
        + (f" − khấu trừ {vnd(nb.withholding)}" if nb.withholding else "")
        + f" = net {vnd(nb.contractual_net)}.")

    cutoff_hour = None if c.contract["cutoff_hour"] in (None, "") else int(c.contract["cutoff_hour"])
    sla = 7 if c.is_cod else int(c.contract["sla_business_days"] or 0)
    if c.has_money_event and anchor_ts:
        anchor = cal.anchor_day(anchor_ts, cutoff_hour)
        c.expected = cal.add_business_days(anchor, sla)
        c.grace = cal.grace_end(c.expected)
        c.recheck = cal.recheck_date(c.expected)
        label = "đặt đơn (COD)" if c.is_cod else "capture"
        c.date_steps.append(f"Mốc {label}: {anchor_ts:%H:%M} ngày {anchor_ts:%d/%m/%Y}.")
        if anchor != anchor_ts.date():
            c.date_steps.append(f"Ngày nghỉ hoặc sau giờ cutoff, nên bắt đầu đếm từ {anchor:%d/%m/%Y}.")
        c.date_steps.append(f"Cộng {sla} ngày làm việc: dự kiến {c.expected:%d/%m/%Y}, ân hạn tới {c.grace:%d/%m/%Y}.")
        c.overdue = cal.is_overdue(c.expected, cutoff)
    elif c.is_cod:
        c.issues.append("no_payout_date")
        c.date_steps.append("Hãng chưa xác nhận đã thu COD nên chưa có ngày payout.")
    else:
        c.issues.append("no_payout_date")
        c.date_steps.append("Không có capture thành công nên chưa có ngày payout.")

    for ln in c.lines:
        bank = book.settlement_in_bank.get(ln["settlement_id"])
        if ln["line_status"] == "PAID" and bank:
            c.received += ln["net_vnd"] or 0
            c.refs.append(bank["bank_line_id"])
    if o["method"] == "TRANSFER":
        for p in c.captured:
            for b in book.bank_by_e2e.get(s(p["provider_txn_id"]), []):
                c.received += b["amount_vnd"]
                c.refs.append(b["bank_line_id"])
    c.held = any(ln["line_status"] == "HELD" for ln in c.lines)
    c.refunded = sum(r["amount_vnd"] or 0 for r in book.refunds_for.get(oid, []))
    c.captured_gross = sum(p["amount_vnd"] or 0 for p in c.captured)
    c.refs += [j["journal_id"] for j in book.gl_for.get(oid, [])]
    return c
