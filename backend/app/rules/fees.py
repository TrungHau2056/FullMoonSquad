"""Mức phí shop nhập thêm, đặt chồng lên hợp đồng gốc. Hàm thuần, không đọc kho.

Hợp đồng gốc không bị sửa. Trong thời hạn của mức phí mới, hợp đồng gốc cùng loại (đối tác, cách trả, loại thẻ) bị cắt đi
đúng đoạn đó, nên mỗi ngày vẫn chỉ có một mức phí cho mỗi loại. Nhiều mức chồng nhau thì mức bắt đầu muộn hơn được dùng.
Ngoài phần trăm, phí cố định và hoa hồng, mọi điều khoản khác (phí thanh toán, khấu trừ, số ngày trả tiền) lấy từ hợp đồng gốc.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable

FEE_FIELDS = ("percent_bps", "fixed_fee_vnd", "commission_bps")
FeesOf = Callable[[dict], list[dict]]  # đơn hàng → các mức phí shop nhập được dùng cho đơn đó


def scope_of(contract: dict) -> tuple:
    return tuple((contract.get(k) or "").strip() for k in ("provider", "method", "rail"))


def _shift(iso: str, days: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def _cut(row: dict, start: str, end: str | None) -> list[dict]:
    """Bỏ đoạn [start, end] khỏi thời hạn của một dòng, trả về các đoạn còn lại."""
    lo, hi = row["effective_from"], row["effective_to"] or None
    if not lo or (hi and hi < start) or (end and end < lo):
        return [row]
    out = []
    if lo < start:
        out.append(row | dict(effective_to=_shift(start, -1)))
    if end and (hi is None or end < hi):
        out.append(row | dict(effective_from=_shift(end, 1)))
    return out


def with_versions(contracts: list[dict], versions: list[dict]) -> list[dict]:
    """Biểu phí thật sự áp dụng = hợp đồng gốc + các mức phí shop nhập."""
    rows, base = list(contracts), {c["contract_id"]: c for c in contracts}
    for v in sorted(versions, key=lambda v: (v["effective_from"], v["created_at"])):
        b = base[v["base_contract_id"]]
        rows = [p for r in rows for p in (_cut(r, v["effective_from"], v["effective_to"]) if scope_of(r) == scope_of(b) else [r])]
        rows.append(b | {k: v[k] for k in FEE_FIELDS} | dict(
            fee_version_id=v["fee_version_id"], effective_from=v["effective_from"], effective_to=v["effective_to"]))
    return rows


def conflicting(version: dict, others: list[dict]) -> dict | None:
    """Mức phí đang có bị trùng kỳ với mức mới. Mức không ghi ngày kết thúc thì tự dừng khi có mức sau, nên không tính là trùng."""
    a, end = version["effective_from"], version["effective_to"]
    for o in others:
        b, o_end = o["effective_from"], o["effective_to"]
        if a == b or (o_end and b <= a <= o_end) or (end and a <= b <= end):
            return o
    return None


def fee_text(c: dict) -> str:
    """Mức phí viết cho người đọc: "phí 1,5% + 11.000 ₫ mỗi đơn"."""
    pct = lambda n: f"{int(n) / 100:g}".replace(".", ",") + "%"  # noqa: E731
    parts = [f"hoa hồng {pct(c['commission_bps'])}" if c["commission_bps"] else "",
             f"phí {pct(c['percent_bps'])}" if c["percent_bps"] else "",
             f"{int(c['fixed_fee_vnd']):,} ₫ mỗi đơn".replace(",", ".") if c["fixed_fee_vnd"] else ""]
    return " + ".join(p for p in parts if p) or "không mất phí"


def fee_checks(data: dict[str, list[dict]]) -> dict[str, dict]:
    """Phí thanh toán và hoa hồng của từng đơn: đối tác thật sự đã trừ bao nhiêu, sổ kế toán (642, 6422) đã ghi bao nhiêu.
    `deducted_vnd` là None khi đối tác chưa trả tiền hoặc sao kê nhập tay không tách phí."""
    lines: dict[str, list[dict]] = {}
    for x in data["settlement_lines"]:
        if x.get("fee_vnd") is not None and x["provider_txn_id"]:
            lines.setdefault(x["provider_txn_id"], []).append(x)
    booked: dict[str, int] = {}
    for g in data["gl_journal"]:
        if str(g.get("account_code")).startswith("642"):
            booked[g["order_id"]] = booked.get(g["order_id"], 0) + (g.get("debit_vnd") or 0) - (g.get("credit_vnd") or 0)
    cod = {s["order_id"]: s for s in data["cod_shipments"]}
    out: dict[str, dict] = {}
    for p in data["payments"]:
        mine = lines.get(p["provider_txn_id"])
        s = cod.get(p["order_id"])
        if s:
            took = s["carrier_fee_vnd"] if s["remit_status"] == "REMITTED" else None
        else:
            took = -sum(x["net_vnd"] for x in mine if x["line_type"] in ("PAYMENT_FEE", "COMMISSION")) if mine else None
        row = out.setdefault(p["order_id"], dict(deducted_vnd=None, booked_vnd=booked.get(p["order_id"], 0)))
        if took is not None:
            row["deducted_vnd"] = took if s else (row["deducted_vnd"] or 0) + took
    return out
