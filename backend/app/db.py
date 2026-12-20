"""Kho dữ liệu merchant (SQLite).

Mọi truy vấn dữ liệu nghiệp vụ đi qua MerchantScope: merchant_id được gắn sẵn từ phiên
đăng nhập, code nghiệp vụ không tự chọn merchant.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

from . import config

REQUIRED_SOURCE_TABLES = (
    "merchants", "sales_orders", "payments", "refunds", "cod_shipments",
    "merchant_provider_contracts", "settlements", "settlement_lines", "bank_statement",
    "gl_journal", "ops_tickets",
)
# Bảng chỉ có ở dataset của BTC. Nguồn không có (fixture) thì tạo bảng rỗng, rule tự bỏ qua phần kiểm tương ứng.
OPTIONAL_SOURCE_TABLES = ("ar_subledger", "cash_drawer_daily", "order_lines", "bank_accounts")
SOURCE_TABLES = REQUIRED_SOURCE_TABLES + OPTIONAL_SOURCE_TABLES
REFERENCE_TABLES = ("root_causes", "sla_policies")
OPTIONAL_REFERENCE_TABLES = ("chart_of_accounts",)
# Cột tối thiểu để tạo bảng rỗng khi nguồn không có file.
OPTIONAL_COLUMNS: dict[str, tuple[str, ...]] = {
    "ar_subledger": ("merchant_id", "order_id", "invoice_ar_vnd", "vat_amount_vnd", "revenue_511_vnd", "fee_booked_vnd",
                     "commission_booked_vnd", "withholding_booked_vnd", "shipping_expense_booked_vnd",
                     "bank_booked_vnd", "cash_booked_vnd", "open_ar_vnd", "liability_3387_vnd", "updated_at"),
    "cash_drawer_daily": ("merchant_id", "business_date", "expected_cash_vnd", "counted_cash_vnd", "variance_vnd", "note"),
    "order_lines": ("line_id", "order_id", "merchant_id", "sku", "product_name", "qty", "unit_price_vnd",
                    "line_amount_vnd"),
    "bank_accounts": ("merchant_id", "bank_name", "account_no", "account_name", "currency", "opening_date",
                      "opening_balance_vnd"),
    "chart_of_accounts": ("account_code", "account_name"),
}


class Store(sqlite3.Connection):
    """Kết nối SQLite có giao dịch lồng nhau: bên trong `transaction()`, mọi commit() lẻ được hoãn tới khối ngoài cùng."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._depth = 0
        self._tx_lock = threading.RLock()

    def commit(self) -> None:
        if self._depth == 0:
            super().commit()

    @contextmanager
    def transaction(self) -> Iterator["Store"]:
        with self._tx_lock:
            if self._depth == 0 and not self.in_transaction:
                # Giữ quyền ghi ngay từ đầu: đọc dòng nhật ký cuối rồi ghi dòng kế tiếp không bị kết nối khác chen giữa.
                self.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield self
            except BaseException:
                self._depth -= 1
                if self._depth == 0:
                    self.rollback()
                raise
            self._depth -= 1
            if self._depth == 0:
                super().commit()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Ghi nhiều thứ cùng lúc: xong cả hoặc không có gì. Dùng cho "đổi trạng thái + ghi nhật ký".

    Không bọc lời gọi AI (giữ quyền ghi quá lâu) và không bọc đoạn ghi ACCESS_DENIED rồi ném lỗi (sẽ mất dòng nhật ký).
    """
    if hasattr(conn, "transaction"):
        with conn.transaction():
            yield conn
        return
    yield conn  # kết nối sqlite3 thường (test đơn vị): commit như trước
    conn.commit()


def connect(path=None) -> Store:
    conn = sqlite3.connect(path or config.STORE_DB, check_same_thread=False, timeout=10, factory=Store)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")  # đọc không phải chờ ghi
    return conn


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def rows(conn: sqlite3.Connection, sql: str, params=()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


class MerchantScope:
    """Truy cập dữ liệu của đúng 1 merchant."""

    def __init__(self, conn: sqlite3.Connection, merchant_id: str):
        if not merchant_id:
            raise ValueError("merchant_id bắt buộc")
        self.conn = conn
        self.merchant_id = merchant_id

    def table(self, name: str, **where) -> list[dict]:
        if name not in SOURCE_TABLES and name not in ("findings", "actions"):
            raise ValueError(f"bảng không được phép: {name}")
        sql = f"SELECT * FROM {name} WHERE merchant_id = ?"
        params: list = [self.merchant_id]
        for k, v in where.items():
            if not k.isidentifier():
                raise ValueError(k)
            sql += f" AND {k} = ?"
            params.append(v)
        return rows(self.conn, sql, params)

    def load_all(self) -> dict[str, list[dict]]:
        return {t: self.table(t) for t in SOURCE_TABLES}

    def record_exists(self, record_id: str) -> bool:
        return owner_of_record(self.conn, record_id) == self.merchant_id


# Bảng → cột khóa, dùng để tra một record ID thuộc merchant nào (validator dùng).
ID_COLUMNS = {
    "sales_orders": "order_id", "payments": "payment_id", "cod_shipments": "shipment_id",
    "settlements": "settlement_id", "settlement_lines": "line_id", "bank_statement": "bank_line_id",
    "gl_journal": "journal_id", "ops_tickets": "ticket_id", "merchant_provider_contracts": "contract_id",
    "refunds": "refund_id",
}


def owner_of_record(conn: sqlite3.Connection, record_id: str) -> str | None:
    for table, col in ID_COLUMNS.items():
        r = conn.execute(f"SELECT merchant_id FROM {table} WHERE {col} = ? LIMIT 1", (record_id,)).fetchone()
        if r:
            return r[0]
    r = conn.execute("SELECT merchant_id FROM payments WHERE provider_txn_id = ? LIMIT 1", (record_id,)).fetchone()
    if r:
        return r[0]
    if record_id.startswith("IMP-"):  # dòng sao kê shop tự nhập: IMP-<lần nhập>-<số dòng>
        r = conn.execute("SELECT merchant_id FROM import_batches WHERE import_id = ?", (record_id.rpartition("-")[0],)).fetchone()
        return r[0] if r else None
    # Mã nội bộ của ứng dụng (finding, hành động) mà AI có thể trích lại từ RULE_OUTPUT/ACTION.
    for table, col in (("findings", "finding_id"), ("actions", "action_id")):
        try:
            r = conn.execute(f"SELECT merchant_id FROM {table} WHERE {col} = ? LIMIT 1", (record_id,)).fetchone()
        except sqlite3.OperationalError:  # bảng chưa tạo (chỉ nạp dữ liệu nguồn)
            continue
        if r:
            return r[0]
    return None


def reference(conn: sqlite3.Connection, name: str) -> list[dict]:
    if name not in REFERENCE_TABLES + OPTIONAL_REFERENCE_TABLES:
        raise ValueError(name)
    return rows(conn, f"SELECT * FROM {name}")
