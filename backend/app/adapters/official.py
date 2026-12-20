"""Adapter dataset chính thức của BTC (anti-corruption layer).

Đọc gói `ai-merchant-revenue-assurance/` (data/*.csv, reference/*.csv) và chuyển sang mô hình nội bộ mà
rule engine dùng (tên cột của fixture + một số cột mở rộng). Lõi tính tiền không biết tên cột của BTC.

Nguyên tắc:
- Chỉ đổi tên, đổi mã trạng thái và tách cột. KHÔNG ghép chứng từ ở đây: ghép theo khóa nằm ở rules/context.py.
- Phân loại dòng sao kê dùng tín hiệu cấu trúc trước (end_to_end_id, đối tác là chính ngân hàng giữ tài khoản,
  đối tác là chủ tài khoản), chỉ dùng nội dung như docs/reconciliation-rules.md định nghĩa khi không có tín hiệu khác.
- PII (data-dictionary.md): tên/điện thoại khách, tên người trả, số tài khoản, email, địa chỉ merchant được token hóa
  ngay trong bộ nhớ, chữ tự do được quét trước khi ghi xuống SQLite. Không ghi CSV trung gian ra đĩa.
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

from .. import config, db
from ..ingest.loader import write_issues, write_table
from ..ingest.pii import Tokenizer, init_vault

# Trạng thái payment của BTC → trạng thái nội bộ.
PAYMENT_STATUS = {
    "success": "CAPTURED", "held": "HELD", "partial": "PARTIAL", "pending": "PENDING", "failed": "FAILED",
    "collected_by_carrier": "COD",
}
# Trạng thái thu tiền theo OMS → payment_status_reported nội bộ.
OMS_PAYMENT_STATUS = {"paid": "SUCCESS", "cod_collected": "COD_COLLECTED", "pending_transfer": "PENDING",
                      "partial": "PARTIAL", "unpaid": "UNPAID"}
ORDER_STATUS = {"delivered": "COMPLETED", "in_transit": "IN_DELIVERY", "returned": "RETURNED", "cancelled": "CANCELLED"}
CARD_RAILS = {"CARD_DOM": "domestic", "CARD_INT": "international"}
# Dòng payout là khoản phí/khấu trừ theo hợp đồng: fee_vnd = −amount để so với phí hợp đồng.
FEE_LINE_TYPES = {"PAYMENT_FEE", "COMMISSION", "WITHHOLDING"}
GL_ACCOUNTS = {"111": "CASH", "112": "BANK", "131": "AR", "138": "OTHER_RECEIVABLE", "3331": "VAT_OUTPUT",
               "3387": "UNEARNED", "511": "REVENUE", "641": "SHIPPING_EXPENSE", "642": "FEE_EXPENSE",
               "6422": "COMMISSION_EXPENSE", "811": "WITHHOLDING_EXPENSE"}
# Nội dung sao kê BTC định nghĩa (reconciliation-rules.md mục "Nối khóa"), chỉ dùng khi thiếu tín hiệu cấu trúc.
DOC_NON_SALES = {"TRA LAI TIEN GUI": "INTEREST", "PHI DICH VU TAI KHOAN": "ACCOUNT_FEE",
                 "BO SUNG VON LUU DONG": "OWNER_FUNDS"}
GENERIC_COUNTERPARTIES = {"CHUYEN KHOAN"}


def _read(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"missing_source_data: thiếu dữ liệu nguồn {path.name}")
    with open(path, encoding="utf-8-sig") as f:  # file BTC có BOM
        return list(csv.DictReader(f))


def _s(v) -> str:
    return (v or "").strip()


class OfficialDataSource:
    """DATA_SOURCE=official, DATA_DIR=<thư mục gói dữ liệu, chứa data/ và reference/>."""

    name = "official"
    transform = None

    def __init__(self, data_dir: Path):
        self.root = Path(data_dir)

    def ingest(self) -> dict[str, int]:
        config.VAR_DIR.mkdir(parents=True, exist_ok=True)
        conn = db.connect()
        vault = init_vault()
        vault.execute("DELETE FROM vault")
        try:
            return load_official(self.root, conn, vault, self.transform)
        finally:
            conn.close()
            vault.close()


def load_official(root: Path, conn: sqlite3.Connection, vault: sqlite3.Connection, transform=None) -> dict[str, int]:
    """`transform`: đổi bộ dòng nguồn trước khi nạp (partner-sim cho dữ liệu đi vòng qua API đối tác)."""
    root = Path(root)
    data = root / "data" if (root / "data").is_dir() else root
    ref = root / "reference" if (root / "reference").is_dir() else root
    src = {name: _read(data / f"{name}.csv") for name in (
        "merchants", "sales_orders", "payments", "refunds", "cod_shipments", "settlements", "settlement_lines",
        "bank_statement", "gl_journal", "ops_tickets", "ar_subledger", "cash_drawer_daily", "order_lines",
        "bank_accounts")}
    src |= {name: _read(ref / f"{name}.csv") for name in (
        "merchant_provider_contracts", "sla_policies", "root_causes", "chart_of_accounts")}
    if transform:
        src = transform(src)

    tok = Tokenizer(vault)
    issues: list[dict] = []
    tables = _translate(src, tok, issues)
    # Chữ tự do quét sau khi mọi giá trị PII cấu trúc đã vào Tokenizer.
    for table, cols in FREE_TEXT.items():
        for r in tables[table][1]:
            for c in cols:
                r[c] = tok.scrub(r.get(c) or "")
    report = {}
    for table, (cols, rows) in tables.items():
        report[table] = write_table(conn, table, cols, rows)
    write_issues(conn, issues)
    vault.commit()
    conn.commit()
    return report


FREE_TEXT = {
    "sales_orders": ("note",), "payments": ("description",), "bank_statement": ("description",),
    "settlement_lines": ("description",), "ops_tickets": ("note", "symptom"), "refunds": ("reason_text",),
    "cash_drawer_daily": ("note",), "gl_journal": ("memo",),
}


def _dedupe(table: str, rows: list[dict], key, issues: list[dict]) -> list[dict]:
    """Dòng trùng khóa: giữ dòng đầu, ghi duplicate_source_row (như loader của fixture)."""
    seen: dict[str, dict] = {}
    out = []
    for r in rows:
        rid = key(r)
        if rid and rid in seen:
            issues.append(dict(table=table, record_id=rid, merchant_id=r.get("merchant_id"), code="duplicate_source_row",
                               detail="dòng lặp y hệt, đã bỏ bản sao" if seen[rid] == r
                               else "trùng khóa nhưng khác nội dung, giữ dòng đầu, cần người xem"))
            continue
        if rid:
            seen[rid] = r
        out.append(r)
    return out


def _translate(src: dict[str, list[dict]], tok: Tokenizer, issues: list[dict]) -> dict[str, tuple[list[str], list[dict]]]:
    def dd(table, key):
        return _dedupe(table, src[table], key, issues)

    T: dict[str, tuple[list[str], list[dict]]] = {}
    acct = lambda v: tok.tokenize(_s(v), "account")  # noqa: E731  một loại token cho mọi số tài khoản

    # ---------------------------------------------------------------- merchants
    merchants = dd("merchants", lambda r: _s(r["merchant_id"]))
    own_names = {m["merchant_id"]: {_s(m["bank_account_name"]).upper()} for m in merchants}
    bank_names = {_s(m["bank_name"]).upper() for m in merchants} | {_s(b["bank_name"]).upper() for b in src["bank_statement"]}
    T["merchants"] = (
        ["merchant_id", "trade_name", "legal_name", "business_type", "industry_name", "city", "vat_registered",
         "size_band", "bank_name", "owner_account", "bank_account_name", "contact_email", "address", "onboarded_date",
         "channels"],
        [dict(merchant_id=m["merchant_id"], trade_name=m["trade_name"], legal_name=m["legal_name"],
              business_type=m["business_type"], industry_name=m["industry_name"], city=m["city"],
              vat_registered=m["vat_registered"], size_band=m["size_band"], bank_name=m["bank_name"],
              owner_account=acct(m["bank_account_no"]), bank_account_name=m["bank_account_name"],
              contact_email=tok.tokenize(_s(m["contact_email"]), "email"),
              address=tok.tokenize(_s(m["address"]), "address"), onboarded_date=m["onboarded_date"],
              channels=m["channels"]) for m in merchants])

    # ---------------------------------------------------------------- sales_orders
    orders = dd("sales_orders", lambda r: _s(r["order_id"]))
    order_merchant = {o["order_id"]: o["merchant_id"] for o in orders}
    T["sales_orders"] = (
        ["order_id", "merchant_id", "channel", "method", "provider", "fulfillment", "fulfillment_status", "order_time",
         "gmv_vnd", "discount_merchant_vnd", "platform_subsidy_vnd", "shipping_fee_customer_vnd",
         "shipping_fee_merchant_vnd", "seller_basis_vnd", "customer_payable_vnd", "order_status",
         "payment_status_reported", "oms_settlement_status", "oms_paid_amount_vnd", "channel_order_ref",
         "promise_deliver_by", "delivered_at", "cancelled_at", "vat_rate_bps", "vat_amount_vnd", "einvoice_status",
         "buyer_name", "buyer_phone", "ship_city", "note"],
        [dict(order_id=o["order_id"], merchant_id=o["merchant_id"], channel=o["channel_code"],
              method="", provider="",  # đơn BTC không ghi phương thức; rule lấy từ payment ghép theo mã cổng
              fulfillment="", fulfillment_status=o["fulfillment_status"], order_time=o["order_time"],
              gmv_vnd=o["gmv_vnd"], discount_merchant_vnd=o["discount_merchant_vnd"],
              platform_subsidy_vnd=o["discount_platform_vnd"], shipping_fee_customer_vnd=o["shipping_customer_vnd"],
              shipping_fee_merchant_vnd=o["shipping_merchant_vnd"], seller_basis_vnd=o["seller_basis_vnd"],
              customer_payable_vnd=o["customer_payable_vnd"],
              order_status=ORDER_STATUS.get(o["fulfillment_status"], o["fulfillment_status"].upper()),
              payment_status_reported=OMS_PAYMENT_STATUS.get(o["oms_payment_status"], o["oms_payment_status"].upper()),
              oms_settlement_status=o["oms_settlement_status"], oms_paid_amount_vnd=o["oms_paid_amount_vnd"],
              channel_order_ref=o["channel_order_ref"], promise_deliver_by=o["promise_deliver_by"],
              delivered_at=o["delivered_at"], cancelled_at=o["cancelled_at"], vat_rate_bps=o["vat_rate_bps"],
              vat_amount_vnd=o["vat_amount_vnd"], einvoice_status=o["einvoice_status"],
              buyer_name=tok.tokenize(_s(o["customer_name"]), "name"),
              buyer_phone=tok.tokenize(_s(o["customer_phone_masked"]), "phone"),
              ship_city=o["ship_city"], note=o["note"]) for o in orders])

    # ---------------------------------------------------------------- payments
    T["payments"] = (
        ["payment_id", "merchant_id", "order_id", "channel", "provider", "method", "provider_txn_id",
         "provider_order_ref", "status", "provider_status", "amount_vnd", "fee_vnd", "net_vnd", "initiated_at",
         "captured_at", "card_rail", "payer_name", "description", "failure_reason"],
        [dict(payment_id=p["payment_id"], merchant_id=p["merchant_id"], order_id=p["order_id"],
              channel=p["channel_code"], provider=p["provider_code"], method=p["method_code"],
              provider_txn_id=p["provider_txn_id"], provider_order_ref=p["provider_order_ref"],
              # COD không phải capture: trạng thái thu hộ lấy từ vận đơn (giống fixture).
              status="COD" if p["method_code"] == "COD" else PAYMENT_STATUS.get(p["status"], p["status"].upper()),
              provider_status=p["status"], amount_vnd=p["amount_vnd"], fee_vnd=p["fee_vnd"], net_vnd=p["net_vnd"],
              initiated_at=p["initiated_at"], captured_at=p["completed_at"],
              card_rail="",  # BTC không ghi rail: chọn theo phí đã thu (reconciliation-rules.md, mục Ngày payout)
              payer_name=tok.tokenize(_s(p["payer_name"]), "name"), description=p["description"],
              failure_reason=p["failure_reason"])
         for p in dd("payments", lambda r: _s(r["payment_id"]))])

    # ---------------------------------------------------------------- refunds, COD
    T["refunds"] = (
        ["refund_id", "merchant_id", "order_id", "payment_id", "provider_refund_id", "amount_vnd", "requested_at",
         "refunded_at", "status", "reason_code", "reason_text"],
        [dict(refund_id=r["refund_id"], merchant_id=r["merchant_id"], order_id=r["order_id"], payment_id=r["payment_id"],
              provider_refund_id=r["provider_refund_id"], amount_vnd=r["amount_vnd"], requested_at=r["requested_at"],
              refunded_at=r["completed_at"], status=r["status"].upper(), reason_code=r["reason_code"],
              reason_text=r["reason_text"]) for r in dd("refunds", lambda r: _s(r["refund_id"]))])
    T["cod_shipments"] = (
        ["shipment_id", "merchant_id", "order_id", "carrier", "tracking_no", "cod_amount_vnd", "carrier_fee_vnd",
         "picked_at", "delivered_at", "cod_collected", "remit_status", "expected_remit_date", "remitted_at"],
        [dict(shipment_id=x["shipment_id"], merchant_id=x["merchant_id"], order_id=x["order_id"], carrier=x["carrier"],
              tracking_no=x["tracking_no"], cod_amount_vnd=x["cod_amount_vnd"], carrier_fee_vnd=x["carrier_fee_vnd"],
              picked_at=x["picked_at"], delivered_at=x["delivered_at"],
              # Hãng đã giao = đã thu hộ tiền của khách (data-dictionary: delivered_at là lúc giao).
              cod_collected="Y" if _s(x["delivered_at"]) else "N",
              remit_status=x["remittance_status"].upper(), expected_remit_date=x["expected_remit_date"],
              remitted_at=x["remitted_at"]) for x in dd("cod_shipments", lambda r: _s(r["shipment_id"]))])

    # ---------------------------------------------------------------- contracts, SLA
    T["merchant_provider_contracts"] = (
        ["contract_id", "merchant_id", "provider", "method", "rail", "rail_code", "percent_bps", "fixed_fee_vnd",
         "commission_bps", "payment_fee_bps", "withholding_bps", "cutoff_hour", "sla_business_days", "effective_from",
         "effective_to", "notes"],
        [dict(contract_id=c["contract_id"], merchant_id=c["merchant_id"], provider=c["provider_code"],
              method=c["method_code"], rail=CARD_RAILS.get(c["rail_code"], ""), rail_code=c["rail_code"],
              percent_bps=c["percent_bps"], fixed_fee_vnd=c["fixed_fee_vnd"], commission_bps=c["commission_bps"],
              payment_fee_bps=c["payment_fee_bps"], withholding_bps=c["withholding_bps"], cutoff_hour=c["cutoff_hour"],
              sla_business_days=c["sla_business_days"], effective_from=c["effective_from"],
              effective_to=c["effective_to"], notes=c["notes"])
         for c in dd("merchant_provider_contracts", lambda r: _s(r["contract_id"]))])
    T["sla_policies"] = (
        ["policy_id", "scope", "anchor", "provider", "method", "sla_business_days", "cutoff_hour",
         "grace_business_days", "note"],
        [dict(policy_id=f"SLA-{x['provider_code']}-{x['method_code']}", scope=x["provider_code"],
              anchor="order_time" if x["method_code"] == "COD" else "capture_time", provider=x["provider_code"],
              method=x["method_code"], sla_business_days=x["sla_business_days"], cutoff_hour=x["cutoff_hour_local"],
              grace_business_days=x["grace_business_days"], note=x["rule_vi"]) for x in src["sla_policies"]])
    T["root_causes"] = (
        ["code", "category", "default_owner", "description", "is_exception", "difficulty", "name_vi",
         "default_action_vi"],
        [dict(code=x["root_cause_code"], category=x["loss_stage"], default_owner=x["default_owner"],
              description=x["definition_vi"], is_exception=x["is_exception"], difficulty=x["difficulty"],
              name_vi=x["name_vi"], default_action_vi=x["default_action_vi"]) for x in src["root_causes"]])
    T["chart_of_accounts"] = (["account_code", "account_name"], src["chart_of_accounts"])

    # ---------------------------------------------------------------- settlements
    T["settlements"] = (
        ["settlement_id", "merchant_id", "provider", "payout_date", "total_vnd", "gross_credit_vnd", "gross_debit_vnd",
         "bank_reference", "bank_account", "status", "paid_out_at"],
        [dict(settlement_id=x["settlement_id"], merchant_id=x["merchant_id"], provider=x["provider_code"],
              payout_date=x["settlement_date"], total_vnd=x["net_vnd"], gross_credit_vnd=x["gross_credit_vnd"],
              gross_debit_vnd=x["gross_debit_vnd"], bank_reference=x["bank_reference"],
              bank_account=acct(x["bank_account_no"]), status=x["status"].upper(), paid_out_at=x["paid_out_at"])
         for x in dd("settlements", lambda r: _s(r["settlement_id"]))])

    def line(x: dict) -> dict:
        amount = int(x["amount_vnd"])
        lt = x["line_type"].upper()
        return dict(line_id=x["line_id"], settlement_id=x["settlement_id"], merchant_id=x["merchant_id"],
                    provider=x["provider_code"], provider_txn_id=x["provider_txn_id"],
                    channel_order_ref=x["channel_order_ref"], line_type=lt,
                    gross_vnd=amount if amount > 0 else 0, fee_vnd=-amount if lt in FEE_LINE_TYPES else 0,
                    net_vnd=amount, line_status="PAID", description=x["description"])
    T["settlement_lines"] = (
        ["line_id", "settlement_id", "merchant_id", "provider", "provider_txn_id", "channel_order_ref", "line_type",
         "gross_vnd", "fee_vnd", "net_vnd", "line_status", "description"],
        [line(x) for x in dd("settlement_lines", lambda r: _s(r["line_id"]))])

    # ---------------------------------------------------------------- bank_statement
    providers = {_s(c["provider_code"]).upper() for c in src["merchant_provider_contracts"]} | \
                {_s(x["provider_code"]).upper() for x in src["sla_policies"]}

    def bank(b: dict) -> dict:
        amount = int(b["amount_vnd"])
        cp = _s(b["counterparty"])
        cpu = cp.upper()
        desc = _s(b["description"])
        doc_kind = next((k for prefix, k in DOC_NON_SALES.items() if desc.upper().startswith(prefix)), None)
        if _s(b["end_to_end_id"]):
            txn_type = "PAYOUT"  # khóa nối settlement.bank_reference
        elif cpu == _s(b["bank_name"]).upper():  # đối tác là chính ngân hàng giữ tài khoản
            txn_type = "INTEREST" if amount > 0 else "ACCOUNT_FEE"
        elif cpu in own_names.get(b["merchant_id"], set()):  # tiền từ chính chủ tài khoản: góp vốn
            txn_type = "OWNER_FUNDS"
        elif amount < 0 and cpu in providers:
            # Cổng thanh toán ghi nợ ngoài payout (không có end_to_end_id): tranh chấp / chargeback.
            # Rule nối về đơn bằng mã đơn kênh xuất hiện nguyên vẹn trong lệnh (so khớp khóa, không theo câu chữ).
            txn_type = "CHARGEBACK"
        elif doc_kind:
            txn_type = doc_kind
        else:
            txn_type = "CREDIT_TRANSFER" if amount > 0 else "DEBIT_OTHER"
        # Đối tác là người (tên người chuyển) là PII: token hóa cùng loại "name" với payments.payer_name
        # để vẫn so khớp được. Tổ chức (cổng, ngân hàng, chính merchant) giữ nguyên.
        institution = cpu in providers or cpu in bank_names or cpu in GENERIC_COUNTERPARTIES \
            or cpu in own_names.get(b["merchant_id"], set())
        return dict(bank_line_id=b["statement_line_id"], merchant_id=b["merchant_id"], bank_name=b["bank_name"],
                    account_no=acct(b["account_no"]), booking_date=b["booking_date"], value_date=b["value_date"],
                    amount_vnd=amount, balance_after_vnd=b["balance_after_vnd"],
                    counterparty=cp if institution else tok.tokenize(cp, "name"), counterparty_account="",
                    description=desc, bank_ref=b["bank_ref"], end_to_end_id=b["end_to_end_id"],
                    txn_type=txn_type)
    T["bank_statement"] = (
        ["bank_line_id", "merchant_id", "bank_name", "account_no", "booking_date", "value_date", "amount_vnd",
         "balance_after_vnd", "counterparty", "counterparty_account", "description", "bank_ref", "end_to_end_id",
         "txn_type"],
        [bank(b) for b in dd("bank_statement", lambda r: _s(r["statement_line_id"]))])
    T["bank_accounts"] = (
        list(db.OPTIONAL_COLUMNS["bank_accounts"]),
        [x | dict(account_no=acct(x["account_no"])) for x in src["bank_accounts"]])

    # ---------------------------------------------------------------- sổ sách
    gl = dd("gl_journal", lambda r: f"{_s(r['journal_id'])}-{_s(r['line_no'])}")
    T["gl_journal"] = (
        ["journal_id", "line_no", "gl_line_id", "merchant_id", "order_id", "posted_at", "account_code", "account",
         "side", "debit_vnd", "credit_vnd", "amount_vnd", "memo"],
        [dict(journal_id=g["journal_id"], line_no=g["line_no"], gl_line_id=f"{g['journal_id']}-{g['line_no']}",
              merchant_id=g["merchant_id"], order_id=g["order_id"], posted_at=g["posted_at"],
              account_code=g["account_code"], account=GL_ACCOUNTS.get(g["account_code"], g["account_code"]),
              side="D" if int(g["debit_vnd"] or 0) else "C", debit_vnd=g["debit_vnd"], credit_vnd=g["credit_vnd"],
              amount_vnd=int(g["debit_vnd"] or 0) or int(g["credit_vnd"] or 0), memo=g["memo"]) for g in gl])
    T["ar_subledger"] = (list(db.OPTIONAL_COLUMNS["ar_subledger"]),
                         dd("ar_subledger", lambda r: _s(r["order_id"])))
    T["cash_drawer_daily"] = (list(db.OPTIONAL_COLUMNS["cash_drawer_daily"]),
                              dd("cash_drawer_daily", lambda r: f"{_s(r['merchant_id'])}|{_s(r['business_date'])}"))
    T["order_lines"] = (
        list(db.OPTIONAL_COLUMNS["order_lines"]),
        # order_lines của BTC không có merchant_id: gắn theo đơn để MerchantScope cô lập được.
        [x | dict(merchant_id=order_merchant.get(x["order_id"], "")) for x in dd("order_lines", lambda r: _s(r["line_id"]))])
    T["ops_tickets"] = (
        ["ticket_id", "merchant_id", "order_id", "created_at", "updated_at", "status", "priority", "assigned_team",
         "symptom", "amount_claimed_vnd", "note"],
        [dict(ticket_id=t["ticket_id"], merchant_id=t["merchant_id"], order_id=t["order_id"], created_at=t["opened_at"],
              updated_at=t["updated_at"], status=t["status"], priority=t["priority"], assigned_team=t["assigned_team"],
              symptom=t["symptom"], amount_claimed_vnd=t["amount_claimed_vnd"], note=t["latest_note"])
         for t in dd("ops_tickets", lambda r: _s(r["ticket_id"]))])
    return T
