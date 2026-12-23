"""Kho trạng thái ứng dụng (finding, action, consent, lượt chạy AI). Adapter SQLite.

Mọi hàm đọc theo merchant đều nhận merchant_id bắt buộc.

RESULT_SCHEMA: kết quả đối soát, tính lại được từ dữ liệu nguồn mỗi lần khởi động.
Trạng thái (STATE_TABLES): việc người dùng đã làm, mất là không dựng lại được. Đặt DATABASE_URL thì nhóm này nằm ở Postgres
(adapters/postgres.py). Cả hai nơi dùng chung định nghĩa bảng: adapters/schema.sql và schema_v2.sql. Cột `details` giữ nguyên bản ghi
đầy đủ để đọc lại; các cột còn lại được ghi cùng lúc để database tự kiểm và để truy vấn.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from . import config

RESULT_SCHEMA = """
CREATE TABLE IF NOT EXISTS findings (finding_id TEXT PRIMARY KEY, merchant_id TEXT NOT NULL, order_id TEXT,
  priority TEXT, root_cause_code TEXT, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS analysis (merchant_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_findings_merchant ON findings(merchant_id, order_id);
CREATE INDEX IF NOT EXISTS ix_findings_order ON findings(order_id);
"""
STATE_TABLES = ("ai_runs", "actions", "action_approvals", "consents", "chat_turns", "partner_events", "idempotency",
                "demo_receipts", "once_marks", "feedback",
                "fee_versions", "reconciliation_runs", "reconciliation_run_items", "approval_settings", "merchant_channels",
                "staff_invitations", "source_connections", "shop_setup", "import_batches", "import_rows", "ai_reviews",
                "own_tasks", "bank_leads", "service_offers")
SHOP_TABLES = ("reconciliation_runs", "fee_versions", "approval_settings", "merchant_channels", "staff_invitations",
               "source_connections", "shop_setup", "import_rows", "import_batches", "ai_reviews", "own_tasks",
               "bank_leads", "service_offers")  # cài đặt của shop, theo thứ tự xóa được


def _sql(name: str) -> str:
    return re.sub(r"--[^\n]*", "", (Path(__file__).parent / "adapters" / name).read_text(encoding="utf-8"))


SCHEMA_SQL, SCHEMA_V2_SQL, SCHEMA_V3_SQL, SCHEMA_V4_SQL, SCHEMA_V5_SQL = (
    _sql(f"schema{v}.sql") for v in ("", "_v2", "_v3", "_v4", "_v5"))
_ALL_SQL = "\n".join((SCHEMA_SQL, SCHEMA_V2_SQL, SCHEMA_V3_SQL, SCHEMA_V4_SQL, SCHEMA_V5_SQL))
# Bảng → {cột: kiểu}, theo đúng thứ tự trong file (bảng được trỏ tới đứng trước).
COLUMNS: dict[str, dict[str, str]] = {
    m[1]: dict(re.findall(r"^  (\w+)\s+(TEXT|BIGINT|INTEGER|DATE|TIMESTAMPTZ|BOOLEAN|JSONB)\b", m[2], re.M))
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", _ALL_SQL, re.S)}


def _state_ddl() -> str:
    """Bảng trạng thái cho SQLite, lấy từ schema.sql. Bỏ khóa ngoại vì bảng nguồn ở SQLite được nạp dạng thô, không có khóa."""
    out = []
    for stmt in _ALL_SQL.split(";\n"):
        m = re.match(r"\s*CREATE (?:TABLE (\w+)|(?:UNIQUE )?INDEX \w+ ON (\w+))", stmt)
        if not m or (m[1] or m[2]) not in STATE_TABLES:
            continue
        stmt = re.sub(r"\n\s*FOREIGN KEY[^\n]*|\s+REFERENCES \w+ \([^)]*\)", "", stmt)
        stmt = re.sub(r",(\s*\))$", r"\1", stmt.rstrip())
        stmt = stmt.replace("BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
        out.append(re.sub(r"CREATE (TABLE|INDEX|UNIQUE INDEX) ", r"CREATE \1 IF NOT EXISTS ", stmt))
    return ";\n".join(out) + ";"


def init(conn) -> None:
    conn.executescript(RESULT_SCHEMA)
    if not hasattr(conn, "state"):  # kho chia đôi: phần trạng thái do adapter Postgres tự tạo
        conn.executescript(_state_ddl())


def _put(conn, table: str, key: str, record: dict) -> None:
    """Thêm hoặc cập nhật một bản ghi: cột nào có trong bảng thì ghi riêng, cả bản ghi nằm ở `details`."""
    row = record | dict(details=json.dumps(record, ensure_ascii=False))
    cols = [c for c in COLUMNS[table] if c in row]
    conn.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)}) ON CONFLICT ({key}) "
                 f"DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in cols if c != key)}",
                 [json.dumps(row[c]) if isinstance(row[c], list) else row[c] for c in cols])


def first_time(conn, mark: str, created_at: str) -> bool:
    """True đúng một lần cho mỗi dấu, kể cả khi nhiều máy chủ khởi động cùng lúc."""
    return conn.execute("INSERT INTO once_marks VALUES (?, ?) ON CONFLICT (mark) DO NOTHING",
                        (mark, created_at)).rowcount == 1


def _load(rows) -> list[dict]:
    return [json.loads(r[0]) for r in rows]


# ---------------------------------------------------------------- findings
def save_findings(conn, findings: list[dict]) -> None:
    conn.executemany("INSERT OR REPLACE INTO findings VALUES (?, ?, ?, ?, ?, ?)",
                     [(f["finding_id"], f["merchant_id"], f["order_id"], f["priority"], f["root_cause_code"],
                       json.dumps(f, ensure_ascii=False)) for f in findings])


def findings(conn, merchant_id: str) -> list[dict]:
    """Các đơn thuộc phạm vi sản phẩm (xem config.in_scope). Kho vẫn giữ kết quả của mọi đơn."""
    rows = _load(conn.execute("SELECT data FROM findings WHERE merchant_id = ? ORDER BY order_id", (merchant_id,)))
    return [f for f in rows if config.in_scope(f)]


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
    maker = a["maker"]  # người, hoặc agent:advisor / system:rule-engine
    _put(conn, "actions", "action_id", a | dict(requested_by=maker if ":" not in maker else
                                                (a.get("maker_info") or {}).get("requested_by")))


def save_decision(conn, action_id: str, stamp: dict) -> None:
    """Ghi một lượt quyết định. Database tự chặn hai chữ ký cùng lượt và một người ký hai lượt."""
    if stamp["decision"] == "request_info":  # trả về người lập: các chữ ký đã có hết hiệu lực
        void_approvals(conn, action_id, stamp["at"])
    conn.execute("INSERT INTO action_approvals (action_id, level, decision, decided_by, decided_at, comment) "
                 "VALUES (?, ?, ?, ?, ?, ?)",
                 (action_id, stamp["level"], stamp["decision"], stamp["user_id"], stamp["at"], stamp["comment"] or None))


def actions(conn, merchant_id: str, order_id: str | None = None) -> list[dict]:
    if order_id:
        rows = conn.execute("SELECT details FROM actions WHERE merchant_id = ? AND order_id = ? ORDER BY action_id",
                            (merchant_id, order_id))
    else:
        rows = conn.execute("SELECT details FROM actions WHERE merchant_id = ? ORDER BY action_id", (merchant_id,))
    return _load(rows)


def action(conn, merchant_id: str, action_id: str) -> dict | None:
    r = conn.execute("SELECT details FROM actions WHERE merchant_id = ? AND action_id = ?",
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
    conn.execute("INSERT INTO consents VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                 "ON CONFLICT (consent_id) DO UPDATE SET revoked_at = excluded.revoked_at",
                 (c["consent_id"], c["merchant_id"], c["purpose"], c["scope"], c["granted_by"], c["granted_at"],
                  c["expires_at"], c.get("revoked_at")))


def consents(conn, merchant_id: str | None = None) -> list[dict]:
    cols = ("consent_id", "merchant_id", "purpose", "scope", "granted_by", "granted_at", "expires_at", "revoked_at")
    sql = "SELECT * FROM consents" + (" WHERE merchant_id = ?" if merchant_id else "") + " ORDER BY granted_at DESC"
    return [dict(zip(cols, r)) for r in conn.execute(sql, (merchant_id,) if merchant_id else ())]


# ---------------------------------------------------------------- ai runs
def save_ai_run(conn, run: dict) -> None:
    _put(conn, "ai_runs", "run_id", run)


def ai_runs(conn, merchant_id: str, order_id: str) -> list[dict]:
    return _load(conn.execute("SELECT details FROM ai_runs WHERE merchant_id = ? AND order_id = ? ORDER BY created_at DESC",
                              (merchant_id, order_id)))


# ---------------------------------------------------------------- hỏi đáp
def save_chat_turn(conn, t: dict) -> None:
    _put(conn, "chat_turns", "turn_id", t)


def chat_turn(conn, merchant_id: str, turn_id: str) -> dict | None:
    r = conn.execute("SELECT details FROM chat_turns WHERE merchant_id = ? AND turn_id = ?", (merchant_id, turn_id)).fetchone()
    return json.loads(r[0]) if r else None


def chat_used(conn, user_id: str, day: str) -> int:
    """Số lượt đã dùng trong ngày (giờ Việt Nam). Lượt mà AI không trả lời được thì không tính."""
    next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    return conn.execute("SELECT COUNT(*) FROM chat_turns WHERE user_id = ? AND created_at >= ? AND created_at < ? "
                        "AND status != 'UNAVAILABLE'",
                        (user_id, f"{day}T00:00:00+07:00", f"{next_day}T00:00:00+07:00")).fetchone()[0]


def chat_history(conn, user_id: str, merchant_id: str, conversation_id: str, limit: int) -> list[dict]:
    """Các lượt đã trả lời của đúng người này trong cuộc trò chuyện, cũ trước."""
    return _load(conn.execute("SELECT details FROM chat_turns WHERE conversation_id = ? AND user_id = ? AND merchant_id = ? "
                              "AND status = 'ANSWERED' ORDER BY created_at DESC LIMIT ?",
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


# ---------------------------------------------------------------- cài đặt của shop: biểu phí, lần đối soát lại, duyệt, kênh, nhân viên
SHOP_KEYS = {"fee_versions": "fee_version_id", "reconciliation_runs": "run_id", "reconciliation_run_items": "run_id, order_id",
             "approval_settings": "merchant_id", "merchant_channels": "merchant_id, channel", "staff_invitations": "invitation_id",
             "source_connections": "merchant_id, source_type", "shop_setup": "merchant_id", "import_batches": "import_id",
             "import_rows": "merchant_id, source_type, row_key", "ai_reviews": "subject_id, reviewed_by",
             "own_tasks": "task_id", "bank_leads": "merchant_id, product",
             "service_offers": "offer_id"}


def save_shop(conn, table: str, record: dict) -> None:
    _put(conn, table, SHOP_KEYS[table], record)


def shop_rows(conn, table: str, merchant_id: str) -> list[dict]:
    assert table in SHOP_TABLES
    return _load(conn.execute(f"SELECT details FROM {table} WHERE merchant_id = ?", (merchant_id,)))


def bank_leads(conn, merchant_id: str | None = None) -> list[dict]:
    """Tiến độ tư vấn của cán bộ VPBank. Không truyền shop thì đọc mọi shop bằng một câu lệnh."""
    return shop_rows(conn, "bank_leads", merchant_id) if merchant_id else _load(conn.execute("SELECT details FROM bank_leads"))


def service_offers(conn) -> list[dict]:
    """Đề xuất dịch vụ của mọi shop, cũ trước."""
    return _load(conn.execute("SELECT details FROM service_offers ORDER BY sent_at, offer_id"))


def add_import_rows(conn, rows: list[dict]) -> None:
    cols = list(COLUMNS["import_rows"])
    conn.executemany(f"INSERT INTO import_rows ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                     [[json.dumps(r, ensure_ascii=False) if c == "details" else r[c] for c in cols] for r in rows])


def imported_bank_rows(conn, merchant_id: str) -> list[dict]:
    return _load(conn.execute("SELECT details FROM import_rows WHERE merchant_id = ? AND source_type = 'bank' ORDER BY record_date, row_key",
                              (merchant_id,)))


def shop_row(conn, table: str, merchant_id: str) -> dict:
    """Bảng có đúng một dòng cho mỗi shop. Chưa có thì trả dict rỗng."""
    return next(iter(shop_rows(conn, table, merchant_id)), {})


def latest_run_id(conn, merchant_id: str) -> str | None:
    r = conn.execute("SELECT run_id FROM reconciliation_runs WHERE merchant_id = ? ORDER BY run_no DESC LIMIT 1",
                     (merchant_id,)).fetchone()
    return r[0] if r else None


def merchants_with_runs(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT DISTINCT merchant_id FROM reconciliation_runs")]


def run_items(conn, run_id: str) -> list[dict]:
    return _load(conn.execute("SELECT details FROM reconciliation_run_items WHERE run_id = ? ORDER BY order_id", (run_id,)))


def approval_limit(conn, merchant_id: str) -> int:
    r = conn.execute("SELECT single_approver_limit_vnd FROM approval_settings WHERE merchant_id = ?", (merchant_id,)).fetchone()
    return r[0] if r else config.TWO_APPROVER_THRESHOLD_VND


def approval_order(conn, merchant_id: str) -> str:
    """Ai được duyệt trước: "any" (mặc định) hoặc "accountant_first". Shop lưu cài đặt trước khi có lựa chọn này thì theo mặc định."""
    return shop_row(conn, "approval_settings", merchant_id).get("approval_order") or "any"


def void_approvals(conn, action_id: str, at: str) -> None:
    conn.execute("UPDATE action_approvals SET voided_at = ? WHERE action_id = ? AND voided_at IS NULL", (at, action_id))


def clear_shop(conn, merchant_id: str) -> None:
    conn.execute("DELETE FROM reconciliation_run_items WHERE run_id IN (SELECT run_id FROM reconciliation_runs WHERE merchant_id = ?)",
                 (merchant_id,))
    for table in SHOP_TABLES:
        conn.execute(f"DELETE FROM {table} WHERE merchant_id = ?", (merchant_id,))


def clear_demo(conn, merchant_id: str) -> int:
    conn.execute("DELETE FROM action_approvals WHERE action_id IN (SELECT action_id FROM actions WHERE merchant_id = ?)",
                 (merchant_id,))
    n = conn.execute("SELECT COUNT(*) FROM actions WHERE merchant_id = ?", (merchant_id,)).fetchone()[0]
    for table in ("actions", "demo_receipts", "consents"):
        conn.execute(f"DELETE FROM {table} WHERE merchant_id = ?", (merchant_id,))
    return n


# ---------------------------------------------------------------- góp ý của người dùng thử
def save_feedback(conn, f: dict) -> None:
    conn.execute("INSERT INTO feedback (feedback_id, created_at, screen, shop, role, order_id, name, message) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", tuple(f[k] for k in (
                     "feedback_id", "created_at", "screen", "shop", "role", "order_id", "name", "message")))


def feedback_since(conn, at: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM feedback WHERE created_at >= ?", (at,)).fetchone()[0]


# ---------------------------------------------------------------- Idempotency-Key (IETF draft-ietf-httpapi-idempotency-key-header)
def idem_get(conn, user_id: str, key: str) -> dict | None:
    r = conn.execute("SELECT method, path, body_hash, status, response, created_at FROM idempotency WHERE user_id = ? AND idem_key = ?",
                     (user_id, key)).fetchone()
    return dict(method=r[0], path=r[1], body_hash=r[2], status=r[3], response=json.loads(r[4]), created_at=r[5]) \
        if r else None


def idem_reserve(conn, user_id: str, key: str, method: str, path: str, body_hash: str, created_at: str) -> bool:
    """Giữ khóa TRƯỚC khi chạy thao tác (status 0 = đang chạy). Trả False nếu khóa đã có người giữ."""
    return conn.execute("INSERT INTO idempotency VALUES (?, ?, ?, ?, ?, 0, 'null', ?) ON CONFLICT (user_id, idem_key) DO NOTHING",
                        (user_id, key, method, path, body_hash, created_at)).rowcount == 1


def idem_finish(conn, user_id: str, key: str, status: int, response) -> None:
    conn.execute("UPDATE idempotency SET status = ?, response = ? WHERE user_id = ? AND idem_key = ?",
                 (status, json.dumps(response, ensure_ascii=False), user_id, key))


def idem_release(conn, user_id: str, key: str, created_at: str) -> None:
    """Bỏ chỗ giữ đúng của lượt này (thao tác lỗi, hoặc lượt trước chết giữa chừng), để gửi lại được."""
    conn.execute("DELETE FROM idempotency WHERE user_id = ? AND idem_key = ? AND status = 0 AND created_at = ?",
                 (user_id, key, created_at))
