"""Nạp CSV → SQLite: kiểm cột, chuẩn hóa mã tham chiếu, token hóa PII, gắn merchant_id.

Dòng không khớp được giữ lại (không xóa) để người xem.
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

from .. import config, db
from .pii import FREE_TEXT_COLUMNS, PII_COLUMNS, Tokenizer, init_vault

INT_SUFFIXES = ("_vnd", "_bps", "_hour", "_days")
REF_COLUMNS = {"provider_order_ref", "channel_order_ref", "provider_txn_id", "end_to_end_id", "bank_reference"}

REQUIRED_COLUMNS = {
    "sales_orders": {"order_id", "merchant_id", "channel", "method", "provider", "order_time", "gmv_vnd"},
    "payments": {"payment_id", "merchant_id", "order_id", "provider_txn_id", "provider_order_ref", "status"},
    "settlements": {"settlement_id", "merchant_id", "bank_reference", "total_vnd"},
    "settlement_lines": {"line_id", "settlement_id", "merchant_id", "provider_txn_id", "channel_order_ref", "net_vnd"},
    "bank_statement": {"bank_line_id", "merchant_id", "amount_vnd", "end_to_end_id"},
}


def _coerce(col: str, v: str):
    if v is None:
        return None
    if isinstance(v, int):  # adapter đã đổi sang số
        return v
    if col in REF_COLUMNS:
        v = v.strip()  # chuẩn hóa: strip khoảng trắng trước khi ghép
    if col.endswith(INT_SUFFIXES):
        return int(v) if v.strip() != "" else None
    return v


def write_table(conn: sqlite3.Connection, table: str, cols: list[str], records: list[dict]) -> int:
    """Tạo lại bảng và ghi các dòng đã chuẩn hóa. Dùng chung cho mọi adapter nguồn."""
    coldefs = ", ".join(f'"{c}" {"INTEGER" if c.endswith(INT_SUFFIXES) else "TEXT"}' for c in cols)
    conn.execute(f'DROP TABLE IF EXISTS "{table}"')
    conn.execute(f'CREATE TABLE "{table}" ({coldefs})')
    if "merchant_id" in cols:
        conn.execute(f'CREATE INDEX "ix_{table}_m" ON "{table}"(merchant_id)')
    # Tra một mã bản ghi thuộc shop nào (validator gọi cho từng mã AI nhắc tới) không phải quét cả bảng.
    for c in {db.ID_COLUMNS.get(table), "provider_txn_id" if table == "payments" else None} & set(cols):
        conn.execute(f'CREATE INDEX "ix_{table}_{c}" ON "{table}"("{c}")')
    if records:
        placeholders = ", ".join("?" for _ in cols)
        conn.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})',
                         [[_coerce(c, r.get(c)) for c in cols] for r in records])
    return len(records)


def write_issues(conn: sqlite3.Connection, issues: list[dict]) -> None:
    conn.execute("DROP TABLE IF EXISTS ingest_issues")
    conn.execute("CREATE TABLE ingest_issues (source_table TEXT, record_id TEXT, merchant_id TEXT, code TEXT, detail TEXT)")
    conn.executemany("INSERT INTO ingest_issues VALUES (?, ?, ?, ?, ?)",
                     [(i["table"], i["record_id"], i["merchant_id"], i["code"], i["detail"]) for i in issues])


def load_csv_dir(data_dir: Path, conn: sqlite3.Connection, vault: sqlite3.Connection) -> dict:
    tok = Tokenizer(vault)
    report: dict[str, int] = {}
    issues: list[dict] = []
    optional = (*db.OPTIONAL_SOURCE_TABLES, *db.OPTIONAL_REFERENCE_TABLES)
    for table in (*db.REQUIRED_SOURCE_TABLES, *db.REFERENCE_TABLES, *optional):
        path = Path(data_dir) / f"{table}.csv"
        if not path.exists():
            if table in optional:  # nguồn không có bảng này: tạo bảng rỗng, rule bỏ qua phần kiểm tương ứng
                report[table] = write_table(conn, table, list(db.OPTIONAL_COLUMNS[table]), [])
                continue
            raise FileNotFoundError(f"missing_source_data: thiếu dữ liệu nguồn {path.name}")
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            cols = list(reader.fieldnames or [])
            missing = REQUIRED_COLUMNS.get(table, set()) - set(cols)
            if missing:
                raise ValueError(f"missing_source_data: {table}.csv thiếu cột {sorted(missing)}")
            records = _dedupe(table, list(reader), issues)
        # PII cấu trúc trước để biết giá trị cần quét trong chữ tự do.
        for r in records:
            for c in PII_COLUMNS.get(table, ()):
                r[c] = tok.tokenize(r.get(c, ""), c.replace("buyer_", ""))
        report[table] = write_table(conn, table, cols, records)
    # Chữ tự do quét sau cùng, khi đã biết mọi giá trị PII cấu trúc.
    for table, cols in FREE_TEXT_COLUMNS.items():
        present = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}
        for col in cols:
            if col not in present:
                continue
            key = db.ID_COLUMNS[table]
            for rid, text in conn.execute(f'SELECT "{key}", "{col}" FROM "{table}"').fetchall():
                clean = tok.scrub(text or "")
                if clean != text:
                    conn.execute(f'UPDATE "{table}" SET "{col}" = ? WHERE "{key}" = ?', (clean, rid))
    write_issues(conn, issues)
    vault.commit()
    conn.commit()
    return report


def _dedupe(table: str, records: list[dict], issues: list[dict]) -> list[dict]:
    """Dòng nguồn trùng khóa (BRD 14 "dòng nguồn trùng"): giữ dòng đầu, ghi lỗi duplicate_source_row.

    Không để dòng trùng lọt vào ghép chứng từ: một payment bị lặp sẽ thành "thu trùng" giả.
    Chỉ ghi mã bản ghi và merchant, không ghi nội dung dòng (có thể chứa PII).
    """
    key = db.ID_COLUMNS.get(table)
    if not key:
        return records
    seen: dict[str, dict] = {}
    out = []
    for r in records:
        rid = (r.get(key) or "").strip()
        if rid and rid in seen:
            same = seen[rid] == r
            issues.append(dict(table=table, record_id=rid, merchant_id=r.get("merchant_id"), code="duplicate_source_row",
                               detail="dòng lặp y hệt, đã bỏ bản sao" if same
                               else "trùng khóa nhưng khác nội dung, giữ dòng đầu, cần người xem"))
            continue
        if rid:
            seen[rid] = r
        out.append(r)
    return out


def ingest(data_dir: Path | None = None) -> dict:
    config.VAR_DIR.mkdir(parents=True, exist_ok=True)
    conn = db.connect()
    vault = init_vault()
    vault.execute("DELETE FROM vault")
    try:
        return load_csv_dir(data_dir or config.DATA_DIR, conn, vault)
    finally:
        conn.close()
        vault.close()
