"""Kho trạng thái trên Postgres (Supabase), bật bằng DATABASE_URL.

Chỉ giữ những gì mất đi là không dựng lại được: đề xuất, lượt duyệt, consent, lượt chạy AI, hỏi đáp, khóa chống gửi trùng,
tin đối tác, nhật ký. Dữ liệu nguồn và kết quả đối soát vẫn ở SQLite cạnh server, dựng lại khi khởi động, nên đọc nhanh.
Kho PII gốc (vault.db) không bao giờ lên đây.

Code nghiệp vụ không biết có hai kho: SplitStore nhìn tên bảng trong câu SQL để chọn nơi chạy.
"""
from __future__ import annotations

import re
import threading
import time
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

import psycopg

from .. import repository as repo
from ..audit import log as audit

SCHEMA = "fms"  # không dùng public: API tự động của Supabase mặc định chỉ mở schema public
WRITE_LOCK = 20261220  # mọi giao dịch ghi xếp hàng qua một khóa, giống BEGIN IMMEDIATE của SQLite
PING_AFTER = 20  # giây không dùng thì thử lại kết nối: Vercel đóng băng máy chủ, pooler đóng kết nối rảnh
BATCH = 500

_AUDIT_TABLE = audit.SCHEMA[:audit.SCHEMA.index("CREATE TRIGGER")]
DDL = repo.STATE_SCHEMA + _AUDIT_TABLE
TABLES = tuple(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", DDL))
_TABLE = re.compile(r"\b(FROM|INTO|UPDATE|JOIN|ON|TABLE IF NOT EXISTS)(\s+)(" + "|".join(TABLES) + r")\b")


@lru_cache(maxsize=512)
def _pg(sql: str) -> str:
    """SQL viết cho SQLite → Postgres: gắn schema vào tên bảng, đổi dấu ? thành %s."""
    return _TABLE.sub(rf"\1\2{SCHEMA}.\3", sql).replace("%", "%%").replace("?", "%s")


def _ddl() -> str:
    """Cùng một định nghĩa bảng với SQLite, đổi kiểu cho Postgres. Chạy lại bao nhiêu lần cũng được."""
    body = _TABLE.sub(rf"\1\2{SCHEMA}.\3", DDL).replace("INTEGER PRIMARY KEY AUTOINCREMENT",
                                                        "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY").replace(" INTEGER", " BIGINT")
    rls = "\n".join(f"ALTER TABLE {SCHEMA}.{t} ENABLE ROW LEVEL SECURITY;" for t in TABLES)
    return f"""
CREATE SCHEMA IF NOT EXISTS {SCHEMA};
{body}
{rls}
CREATE UNIQUE INDEX IF NOT EXISTS ux_audit_prev ON {SCHEMA}.audit_log (prev_hash);
CREATE OR REPLACE FUNCTION {SCHEMA}.audit_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'audit_log chỉ cho ghi thêm'; END $$;
CREATE OR REPLACE TRIGGER audit_no_change BEFORE UPDATE OR DELETE ON {SCHEMA}.audit_log
  FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.audit_append_only();
CREATE OR REPLACE TRIGGER audit_no_truncate BEFORE TRUNCATE ON {SCHEMA}.audit_log
  FOR EACH STATEMENT EXECUTE FUNCTION {SCHEMA}.audit_append_only();
"""


class Result(list):
    """Kết quả một câu lệnh. Chỉ có phần của sqlite3.Cursor mà ứng dụng dùng tới."""

    def __init__(self, rows: list[tuple], rowcount: int):
        super().__init__(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self[0] if self else None

    def fetchall(self):
        return list(self)


def _row_factory(cursor):
    names = [c.name for c in cursor.description or ()]
    index = {n: i for i, n in enumerate(names)}

    class Row(tuple):  # như sqlite3.Row: lấy theo số, theo tên, và dict(row)
        def keys(self):
            return names

        def __getitem__(self, k):
            return tuple.__getitem__(self, index[k] if isinstance(k, str) else k)
    return Row


class PgState:
    """Một kết nối Postgres dùng chung cho các luồng. Ngoài giao dịch thì mỗi câu lệnh tự lưu ngay."""

    def __init__(self, url: str):
        self.url = url
        self._lock = threading.RLock()
        self._depth = 0
        self._used = 0.0
        self._conn: psycopg.Connection | None = None
        with self.transaction() as tx:
            if tx._run("SELECT to_regclass(%s)", (f"{SCHEMA}.once_marks",)).fetchone()[0] is None:
                tx._conn.execute(_ddl())

    def _connect(self) -> psycopg.Connection:
        # Pooler của Supabase ở chế độ transaction không hỗ trợ prepared statement.
        given = psycopg.conninfo.conninfo_to_dict(self.url)
        ssl = {} if given.get("sslmode") or given.get("host") in ("127.0.0.1", "localhost") else {"sslmode": "require"}
        return psycopg.connect(self.url, autocommit=True, prepare_threshold=None, connect_timeout=10,
                               row_factory=_row_factory, **ssl)

    def _ready(self) -> None:
        """Bảo đảm kết nối còn sống TRƯỚC khi chạy. Không tự chạy lại câu lệnh đã gửi: có thể nó đã có tác dụng rồi."""
        if self._depth:
            return
        c = self._conn
        if c is not None and not c.closed and time.monotonic() - self._used > PING_AFTER:
            try:
                c.execute("SELECT 1")
            except psycopg.Error:
                c.close()
        if c is None or c.closed:
            self._conn = self._connect()

    def _run(self, sql: str, params=()) -> Result:
        with self._lock:  # luồng khác đang giữa giao dịch thì chờ, không đọc phải số liệu chưa chốt
            self._ready()
            cur = self._conn.execute(sql, params)
            self._used = time.monotonic()
            return Result(cur.fetchall() if cur.description else [], cur.rowcount)

    def execute(self, sql: str, params=()) -> Result:
        return self._run(_pg(sql), tuple(params))

    def executemany(self, sql: str, seq) -> None:
        """Gộp nhiều dòng vào một câu INSERT: một lượt đi về mạng cho mỗi lô, và giữ đúng thứ tự dòng."""
        rows, head, tail = [tuple(r) for r in seq], *_pg(sql).rsplit("VALUES", 1)
        for i in range(0, len(rows), BATCH):
            part = rows[i:i + BATCH]
            self._run(f"{head}VALUES {', '.join([tail.strip()] * len(part))}", [v for r in part for v in r])

    @contextmanager
    def transaction(self) -> Iterator["PgState"]:
        with self._lock:
            if self._depth == 0:
                self._ready()
                # Đặt giới hạn trong giao dịch (pooler không giữ cài đặt giữa các giao dịch): máy chủ bị đóng băng
                # khi đang giữ khóa thì Postgres tự hủy giao dịch đó, không chặn các máy chủ khác.
                self._conn.execute(f"BEGIN; SET LOCAL idle_in_transaction_session_timeout = '15s'; "
                                   f"SET LOCAL lock_timeout = '20s'; SELECT pg_advisory_xact_lock({WRITE_LOCK})")
            self._depth += 1
            try:
                yield self
                if self._depth == 1:
                    self._conn.execute("COMMIT")
            except BaseException:
                if self._depth == 1:
                    try:
                        self._conn.execute("ROLLBACK")
                    except psycopg.Error:
                        self._conn.close()
                raise
            finally:
                self._depth -= 1
                self._used = time.monotonic()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()


class SplitStore:
    """Kho chia đôi: bảng trạng thái ở Postgres, còn lại ở SQLite. Không câu SQL nào được dùng bảng của cả hai bên."""

    def __init__(self, local, state: PgState):
        self.local, self.state = local, state

    def _side(self, sql: str):
        return self.state if _TABLE.search(sql) else self.local

    def execute(self, sql: str, params=()):
        return self._side(sql).execute(sql, params)

    def executemany(self, sql: str, seq):
        return self._side(sql).executemany(sql, seq)

    def executescript(self, sql: str):
        return self.local.executescript(sql)

    def commit(self) -> None:
        self.local.commit()  # phía Postgres đã tự lưu từng câu

    @contextmanager
    def transaction(self) -> Iterator["SplitStore"]:
        # Trong một request, chỉ phía Postgres có ghi. Phía SQLite chỉ ghi lúc khởi động (tính lại được nếu lệch).
        with self.state.transaction(), self.local.transaction():
            yield self

    def close(self) -> None:
        self.state.close()
        self.local.close()
