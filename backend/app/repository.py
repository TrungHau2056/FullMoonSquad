"""Kho trạng thái ứng dụng (finding, action, consent, lượt chạy AI). Adapter SQLite.

Mọi hàm đọc theo merchant đều nhận merchant_id bắt buộc.
"""
from __future__ import annotations

import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS findings (finding_id TEXT PRIMARY KEY, merchant_id TEXT NOT NULL, order_id TEXT,
  priority TEXT, root_cause_code TEXT, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS actions (action_id TEXT PRIMARY KEY, merchant_id TEXT NOT NULL, order_id TEXT,
  status TEXT, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS consents (consent_id TEXT PRIMARY KEY, merchant_id TEXT NOT NULL, purpose TEXT,
  scope TEXT, granted_by TEXT, granted_at TEXT, expires_at TEXT, revoked_at TEXT);
CREATE TABLE IF NOT EXISTS ai_runs (run_id TEXT PRIMARY KEY, merchant_id TEXT NOT NULL, order_id TEXT,
  agent TEXT, kind TEXT, status TEXT, created_at TEXT, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS analysis (merchant_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS demo_receipts (seq INTEGER PRIMARY KEY AUTOINCREMENT, merchant_id TEXT NOT NULL,
  order_id TEXT NOT NULL, kind TEXT NOT NULL, amount_vnd INTEGER NOT NULL, created_at TEXT, created_by TEXT);
CREATE TABLE IF NOT EXISTS idempotency (user_id TEXT NOT NULL, idem_key TEXT NOT NULL, method TEXT, path TEXT,
  body_hash TEXT, status INTEGER, response TEXT, created_at TEXT, PRIMARY KEY (user_id, idem_key));
CREATE TABLE IF NOT EXISTS partner_events (partner TEXT NOT NULL, event_key TEXT NOT NULL, kind TEXT, merchant_id TEXT,
  order_id TEXT, amount_vnd INTEGER, outcome TEXT, received_at TEXT, PRIMARY KEY (partner, event_key));
CREATE TABLE IF NOT EXISTS chat_turns (turn_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, user_id TEXT NOT NULL,
  merchant_id TEXT NOT NULL, status TEXT, created_at TEXT, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_chat_turns_user ON chat_turns(user_id, created_at);
CREATE INDEX IF NOT EXISTS ix_findings_merchant ON findings(merchant_id, order_id);
CREATE INDEX IF NOT EXISTS ix_findings_order ON findings(order_id);
CREATE INDEX IF NOT EXISTS ix_actions_merchant ON actions(merchant_id, order_id);
CREATE INDEX IF NOT EXISTS ix_ai_runs_order ON ai_runs(merchant_id, order_id);
CREATE INDEX IF NOT EXISTS ix_consents_merchant ON consents(merchant_id);
CREATE INDEX IF NOT EXISTS ix_demo_receipts_order ON demo_receipts(merchant_id, order_id);
"""


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def _load(rows) -> list[dict]:
    return [json.loads(r[0]) for r in rows]


# ---------------------------------------------------------------- findings
def save_findings(conn, findings: list[dict]) -> None:
    conn.executemany("INSERT OR REPLACE INTO findings VALUES (?, ?, ?, ?, ?, ?)",
                     [(f["finding_id"], f["merchant_id"], f["order_id"], f["priority"], f["root_cause_code"],
                       json.dumps(f, ensure_ascii=False)) for f in findings])


def findings(conn, merchant_id: str) -> list[dict]:
    return _load(conn.execute("SELECT data FROM findings WHERE merchant_id = ? ORDER BY order_id", (merchant_id,)))


def finding(conn, merchant_id: str, finding_or_order_id: str) -> dict | None:
    r = conn.execute("SELECT data FROM findings WHERE merchant_id = ? AND (finding_id = ? OR order_id = ?)",
                     (merchant_id, finding_or_order_id, finding_or_order_id)).fetchone()
    return json.loads(r[0]) if r else None


def finding_owner(conn, finding_or_order_id: str) -> str | None:
    r = conn.execute("SELECT merchant_id FROM findings WHERE finding_id = ? OR order_id = ?",
                     (finding_or_order_id, finding_or_order_id)).fetchone()
    return r[0] if r else None


# ---------------------------------------------------------------- actions
def save_action(conn, a: dict) -> None:
    conn.execute("INSERT OR REPLACE INTO actions VALUES (?, ?, ?, ?, ?)",
                 (a["action_id"], a["merchant_id"], a["order_id"], a["status"], json.dumps(a, ensure_ascii=False)))


def actions(conn, merchant_id: str, order_id: str | None = None) -> list[dict]:
    if order_id:
        rows = conn.execute("SELECT data FROM actions WHERE merchant_id = ? AND order_id = ? ORDER BY action_id",
                            (merchant_id, order_id))
    else:
        rows = conn.execute("SELECT data FROM actions WHERE merchant_id = ? ORDER BY action_id", (merchant_id,))
    return _load(rows)


def action(conn, merchant_id: str, action_id: str) -> dict | None:
    r = conn.execute("SELECT data FROM actions WHERE merchant_id = ? AND action_id = ?",
                     (merchant_id, action_id)).fetchone()
    return json.loads(r[0]) if r else None


def action_owner(conn, action_id: str) -> str | None:
    r = conn.execute("SELECT merchant_id FROM actions WHERE action_id = ?", (action_id,)).fetchone()
    return r[0] if r else None


# ---------------------------------------------------------------- analysis
def save_analysis(conn, merchant_id: str, data: dict) -> None:
    conn.execute("INSERT OR REPLACE INTO analysis VALUES (?, ?)", (merchant_id, json.dumps(data, ensure_ascii=False)))


def analysis(conn, merchant_id: str) -> dict | None:
    r = conn.execute("SELECT data FROM analysis WHERE merchant_id = ?", (merchant_id,)).fetchone()
    return json.loads(r[0]) if r else None


# ---------------------------------------------------------------- consent
def save_consent(conn, c: dict) -> None:
    conn.execute("INSERT OR REPLACE INTO consents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (c["consent_id"], c["merchant_id"], c["purpose"], c["scope"], c["granted_by"], c["granted_at"],
                  c["expires_at"], c.get("revoked_at")))


def consents(conn, merchant_id: str | None = None) -> list[dict]:
    cols = ("consent_id", "merchant_id", "purpose", "scope", "granted_by", "granted_at", "expires_at", "revoked_at")
    sql = "SELECT * FROM consents" + (" WHERE merchant_id = ?" if merchant_id else "") + " ORDER BY granted_at DESC"
    return [dict(zip(cols, r)) for r in conn.execute(sql, (merchant_id,) if merchant_id else ())]


# ---------------------------------------------------------------- ai runs
def save_ai_run(conn, run: dict) -> None:
    conn.execute("INSERT OR REPLACE INTO ai_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (run["run_id"], run["merchant_id"], run["order_id"], run["agent"], run["kind"], run["status"],
                  run["created_at"], json.dumps(run, ensure_ascii=False)))


def ai_runs(conn, merchant_id: str, order_id: str) -> list[dict]:
    return _load(conn.execute("SELECT data FROM ai_runs WHERE merchant_id = ? AND order_id = ? ORDER BY created_at DESC",
                              (merchant_id, order_id)))


# ---------------------------------------------------------------- hỏi đáp
def save_chat_turn(conn, t: dict) -> None:
    conn.execute("INSERT INTO chat_turns VALUES (?, ?, ?, ?, ?, ?, ?) "
                 "ON CONFLICT(turn_id) DO UPDATE SET status = excluded.status, data = excluded.data",
                 (t["turn_id"], t["conversation_id"], t["user_id"], t["merchant_id"], t["status"], t["created_at"],
                  json.dumps(t, ensure_ascii=False)))


def chat_used(conn, user_id: str, day: str) -> int:
    """Số lượt đã dùng trong ngày (giờ Việt Nam). Lượt mà AI không trả lời được thì không tính."""
    return conn.execute("SELECT COUNT(*) FROM chat_turns WHERE user_id = ? AND substr(created_at, 1, 10) = ? "
                        "AND status != 'UNAVAILABLE'", (user_id, day)).fetchone()[0]


def chat_history(conn, user_id: str, merchant_id: str, conversation_id: str, limit: int) -> list[dict]:
    """Các lượt đã trả lời của đúng người này trong cuộc trò chuyện, cũ trước."""
    return _load(conn.execute("SELECT data FROM chat_turns WHERE conversation_id = ? AND user_id = ? AND merchant_id = ? "
                              "AND status = 'ANSWERED' ORDER BY rowid DESC LIMIT ?",
                              (conversation_id, user_id, merchant_id, limit)))[::-1]


# ---------------------------------------------------------------- bằng chứng giả lập cho demo (báo có, hoàn, bút toán)
def save_demo_receipt(conn, r: dict) -> None:
    conn.execute("INSERT INTO demo_receipts (merchant_id, order_id, kind, amount_vnd, created_at, created_by) "
                 "VALUES (?, ?, ?, ?, ?, ?)",
                 (r["merchant_id"], r["order_id"], r["kind"], r["amount_vnd"], r["created_at"], r["by"]))


def demo_receipts(conn, merchant_id: str, order_id: str) -> list[dict]:
    cols = ("seq", "merchant_id", "order_id", "kind", "amount_vnd", "created_at", "created_by")
    return [dict(zip(cols, r)) for r in conn.execute(
        "SELECT seq, merchant_id, order_id, kind, amount_vnd, created_at, created_by FROM demo_receipts "
        "WHERE merchant_id = ? AND order_id = ? ORDER BY seq", (merchant_id, order_id))]


# ---------------------------------------------------------------- Idempotency-Key (IETF draft-ietf-httpapi-idempotency-key-header)
def idem_get(conn, user_id: str, key: str) -> dict | None:
    r = conn.execute("SELECT method, path, body_hash, status, response FROM idempotency WHERE user_id = ? AND idem_key = ?",
                     (user_id, key)).fetchone()
    return dict(method=r[0], path=r[1], body_hash=r[2], status=r[3], response=json.loads(r[4])) if r else None


def idem_put(conn, user_id: str, key: str, method: str, path: str, body_hash: str, status: int, response,
             created_at: str) -> None:
    conn.execute("INSERT OR REPLACE INTO idempotency VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (user_id, key, method, path, body_hash, status, json.dumps(response, ensure_ascii=False), created_at))
