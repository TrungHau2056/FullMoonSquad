"""Audit log chỉ ghi thêm, có chuỗi băm.

- Trigger SQLite chặn UPDATE/DELETE.
- Mỗi dòng chứa hash của dòng trước; sửa một dòng (kể cả khi vượt trigger) là verify() phát hiện.
- Không ghi PII: payload chỉ chứa mã bản ghi, số tiền, tên trường.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone, timedelta

VN_TZ = timezone(timedelta(hours=7))
GENESIS = "0" * 64
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  event_type TEXT NOT NULL,
  actor TEXT NOT NULL,
  merchant_id TEXT,
  subject_id TEXT,
  payload TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log chỉ cho ghi thêm'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log chỉ cho ghi thêm'); END;
"""


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def _digest(prev: str, ts: str, event_type: str, actor: str, merchant_id, subject_id, payload: str) -> str:
    body = json.dumps([prev, ts, event_type, actor, merchant_id, subject_id, payload], ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()


def append(conn: sqlite3.Connection, event_type: str, actor: str, merchant_id: str | None,
           subject_id: str | None, payload: dict) -> dict:
    with _lock:
        row = conn.execute("SELECT hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row[0] if row else GENESIS
        ts = datetime.now(VN_TZ).isoformat(timespec="seconds")
        p = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        h = _digest(prev, ts, event_type, actor, merchant_id, subject_id, p)
        cur = conn.execute(
            "INSERT INTO audit_log (ts, event_type, actor, merchant_id, subject_id, payload, prev_hash, hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (ts, event_type, actor, merchant_id, subject_id, p, prev, h))
        conn.commit()
        return dict(seq=cur.lastrowid, ts=ts, hash=h)


def verify(conn: sqlite3.Connection) -> dict:
    prev = GENESIS
    n = 0
    for r in conn.execute("SELECT seq, ts, event_type, actor, merchant_id, subject_id, payload, prev_hash, hash "
                          "FROM audit_log ORDER BY seq"):
        seq, ts, et, actor, mid, sid, payload, prev_hash, h = r
        if prev_hash != prev or _digest(prev, ts, et, actor, mid, sid, payload) != h:
            return dict(ok=False, checked=n, broken_at=seq)
        prev = h
        n += 1
    return dict(ok=True, checked=n, broken_at=None)


def events(conn: sqlite3.Connection, merchant_id: str | None, subject_id: str | None = None,
           limit: int = 200) -> list[dict]:
    sql = "SELECT seq, ts, event_type, actor, merchant_id, subject_id, payload, hash FROM audit_log WHERE 1=1"
    params: list = []
    if merchant_id is not None:
        sql += " AND merchant_id = ?"
        params.append(merchant_id)
    if subject_id:
        sql += " AND (subject_id = ? OR subject_id LIKE ?)"
        params += [subject_id, f"%{subject_id}%"]
    sql += " ORDER BY seq DESC LIMIT ?"
    params.append(limit)
    out = []
    for r in conn.execute(sql, params):
        d = dict(zip(("seq", "ts", "event_type", "actor", "merchant_id", "subject_id", "payload", "hash"), r))
        d["payload"] = json.loads(d["payload"])
        out.append(d)
    return out


def tamper_for_demo(conn: sqlite3.Connection, seq: int) -> None:
    """CHỈ DÙNG KHI DEMO_MODE: giả lập kẻ có quyền DB vượt trigger để sửa 1 dòng."""
    conn.execute("DROP TRIGGER IF EXISTS audit_no_update")
    conn.execute("UPDATE audit_log SET payload = json_set(payload, '$.tampered', 1) WHERE seq = ?", (seq,))
    conn.executescript(SCHEMA)
    conn.commit()
