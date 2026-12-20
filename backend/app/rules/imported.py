"""Đưa dòng sao kê shop tự nhập vào dữ liệu đối soát. Hàm thuần: nhận dữ liệu nguồn, trả bản có thêm dòng mới.

Tiền về của đơn được tính qua bảng kê của đối tác (settlement) khớp với sao kê. File sao kê shop nhập chỉ có dòng tiền, nên:
- dòng mang mã bảng kê đã có thì khớp với bảng kê đó;
- khoản tiền vào nhận ra được một đơn thì dựng thành một bảng kê một dòng cho đơn đó;
- khoản không nhận ra đơn chỉ nằm ở sao kê, không cộng vào đơn nào.
"""
from __future__ import annotations


def with_imports(data: dict[str, list[dict]], rows: list[dict]) -> dict[str, list[dict]]:
    rows = [r for r in rows if r["source_type"] == "bank"]
    if not rows:
        return data
    blank = lambda table: dict.fromkeys(next(iter(data[table]), {}))  # noqa: E731 - đủ cột như bảng gốc
    orders = {o["order_id"]: o for o in data["sales_orders"]}
    payment = {p["order_id"]: p for p in data["payments"]}
    in_bank = {b["end_to_end_id"] for b in data["bank_statement"]}
    open_batches = {s["bank_reference"]: s for s in data["settlements"] if s["bank_reference"] and s["bank_reference"] not in in_bank}
    banks, settlements, lines = [], [], []
    for r in rows:
        line_id, day, amount, text = f"{r.get('import_id') or 'IMP-NEW'}-{r['line_no']}", r["record_date"], r["amount_vnd"], r["description"]
        words = f"{r['row_key']} {text}".upper().split()
        batch = next((ref for ref, s in open_batches.items() if ref.upper() in words and s["total_vnd"] == amount), "")
        bank = blank("bank_statement") | dict(
            bank_line_id=line_id, merchant_id=r["merchant_id"], booking_date=day, value_date=day, amount_vnd=amount, counterparty="",
            counterparty_account="", description=text, bank_ref=r["row_key"], end_to_end_id=batch, txn_type="IMPORTED")
        banks.append(bank)
        o = orders.get(r["order_id"])
        if batch or not o or amount <= 0:
            continue
        p = payment.get(o["order_id"]) or {}
        bank["end_to_end_id"] = line_id
        both = dict(settlement_id=line_id, merchant_id=r["merchant_id"], provider=p.get("provider") or o.get("provider") or "")
        settlements.append(blank("settlements") | both | dict(payout_date=day, total_vnd=amount, bank_reference=line_id, status="PAID"))
        # fee_vnd để trống: sao kê không cho biết phí đối tác đã trừ
        lines.append(blank("settlement_lines") | both | dict(
            line_id=line_id, provider_txn_id=p.get("provider_txn_id") or "", channel_order_ref=o["channel_order_ref"], line_type="SALE",
            gross_vnd=amount, fee_vnd=None, net_vnd=amount, line_status="PAID", description=text))
    return data | dict(bank_statement=data["bank_statement"] + banks, settlements=data["settlements"] + settlements,
                       settlement_lines=data["settlement_lines"] + lines)
