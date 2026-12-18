"""Kho dữ liệu merchant (SQLite).

Mọi truy vấn dữ liệu nghiệp vụ đi qua MerchantScope: merchant_id được gắn sẵn từ phiên
đăng nhập, code nghiệp vụ không tự chọn merchant.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from . import config

SOURCE_TABLES = (
    "merchants", "sales_orders", "payments", "refunds", "cod_shipments",
    "merchant_provider_contracts", "settlements", "settlement_lines", "bank_statement",
    "gl_journal", "ops_tickets",
)
REFERENCE_TABLES = ("root_causes", "sla_policies")


def connect(path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or config.STORE_DB, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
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
    if name not in REFERENCE_TABLES:
        raise ValueError(name)
    return rows(conn, f"SELECT * FROM {name}")
