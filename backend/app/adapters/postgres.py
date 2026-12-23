"""Kho Postgres (Supabase), bật bằng DATABASE_URL. Bảng định nghĩa ở schema.sql và schema_v2.sql tới schema_v5.sql (48 bảng, có khóa ngoại).

- Trạng thái (đề xuất, lượt duyệt, consent, lượt chạy AI, hỏi đáp, khóa chống gửi trùng, tin đối tác, nhật ký): đọc và
  ghi thẳng ở Postgres.
- Dữ liệu nguồn và kết quả đối soát: mirror() chép lên Postgres khi có thay đổi, làm đích cho khóa ngoại và để truy vấn.
  Ứng dụng đọc bản SQLite cạnh server cho nhanh; bản đó dựng lại từ file nguồn mỗi lần khởi động.
- Kho PII gốc (vault.db) không bao giờ lên đây: mọi cột tên, số điện thoại, số tài khoản chỉ có mã thay thế.

Code nghiệp vụ không biết có hai kho: SplitStore nhìn tên bảng trong câu SQL để chọn nơi chạy.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg.types.string import TextLoader

from .. import config
from .. import repository as repo
from ..audit.log import VN_TZ
from ..rules.channels import PROVIDER_NAMES

SCHEMA = "fms"  # không dùng public: API tự động của Supabase mặc định chỉ mở schema public
WRITE_LOCK = 20261220  # mọi giao dịch ghi xếp hàng qua một khóa, giống BEGIN IMMEDIATE của SQLite
COPY_LOCK = WRITE_LOCK + 1  # việc chép dữ liệu nguồn có khóa riêng, không chặn người đang duyệt
PING_AFTER = 20  # giây không dùng thì thử lại kết nối: Vercel đóng băng máy chủ, pooler đóng kết nối rảnh
BATCH = 500

TABLES = repo.STATE_TABLES + ("audit_log",)  # bảng mà ứng dụng đọc và ghi ở Postgres
_TABLE = re.compile(r"\b(FROM|INTO|UPDATE|JOIN)(\s+)(" + "|".join(TABLES) + r")\b")
PROVIDER_KIND = {"CASH": "cash", "BANK_TRANSFER": "bank", "VIETQR": "bank", "GHN": "carrier", "GHTK": "carrier", "JNT": "carrier",
                 "SHOPEE": "marketplace", "LAZADA": "marketplace", "TIKTOK": "marketplace", "GRABFOOD": "marketplace",
                 "SHOPEEFOOD": "marketplace"}


@lru_cache(maxsize=512)
def _pg(sql: str) -> str:
    """SQL viết cho SQLite → Postgres: gắn schema vào tên bảng, đổi dấu ? thành %s."""
    return _TABLE.sub(rf"\1\2{SCHEMA}.\3", sql).replace("%", "%%").replace("?", "%s")


class _Time(TextLoader):
    """Thời điểm đọc ra dạng chữ ISO 8601 giờ Việt Nam, như khi ở SQLite."""

    def load(self, data):
        return datetime.fromisoformat(super().load(data)).astimezone(VN_TZ).isoformat()


Unreachable = psycopg.OperationalError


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
        mark = "schema:" + hashlib.sha256(repo.SCHEMA_SQL.encode()).hexdigest()[:16]
        with self.transaction() as tx:
            if tx._run("SELECT to_regclass(%s)", (f"{SCHEMA}.once_marks",)).fetchone()[0] is None:
                tx._conn.execute((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
                repo.first_time(self, mark, datetime.now(VN_TZ).isoformat(timespec="seconds"))
            elif not self.execute("SELECT 1 FROM once_marks WHERE mark = ?", (mark,)):
                raise RuntimeError("schema.sql đã đổi nhưng database còn bảng cũ: cần nâng cấp bảng trước khi chạy")
            self._upgrade()

    def _upgrade(self) -> None:
        """Thêm các bảng của schema_v2.sql tới schema_v5.sql, mỗi file đúng một lần. Nằm trong giao dịch và khóa của __init__ nên
        hỏng giữa chừng thì hủy hết.

        Database ở xa chỉ được nâng cấp bởi bản đang chạy trên web: mở thử ở máy cá nhân không được đổi bảng thật."""
        for name, prefix, sql, first in (("schema_v2.sql", "schema2:", repo.SCHEMA_V2_SQL, "fee_versions"),
                                         ("schema_v3.sql", "schema3:", repo.SCHEMA_V3_SQL, "own_tasks"),
                                         ("schema_v4.sql", "schema4:", repo.SCHEMA_V4_SQL, "bank_leads"),
                                         ("schema_v5.sql", "schema5:", repo.SCHEMA_V5_SQL, "service_offers")):
            mark = prefix + hashlib.sha256(sql.encode()).hexdigest()[:16]
            if self.execute("SELECT 1 FROM once_marks WHERE mark = ?", (mark,)):
                continue
            if self._run("SELECT to_regclass(%s)", (f"{SCHEMA}.{first}",)).fetchone()[0] is not None:
                raise RuntimeError(f"{name} đã đổi nhưng database còn bảng cũ: cần nâng cấp bảng trước khi chạy")
            if not (config.MULTI_SERVER or self._is_local()):
                raise RuntimeError("Database ở xa chưa có bảng mới. Chạy ở máy thì để trống DATABASE_URL")
            self._conn.execute((Path(__file__).parent / name).read_text(encoding="utf-8"))
            repo.first_time(self, mark, datetime.now(VN_TZ).isoformat(timespec="seconds"))

    def _is_local(self) -> bool:
        return psycopg.conninfo.conninfo_to_dict(self.url).get("host") in ("127.0.0.1", "localhost")

    def _connect(self) -> psycopg.Connection:
        # Pooler của Supabase ở chế độ transaction không hỗ trợ prepared statement.
        given = psycopg.conninfo.conninfo_to_dict(self.url)
        ssl = {} if given.get("sslmode") or self._is_local() else {"sslmode": "require"}
        conn = psycopg.connect(self.url, autocommit=True, prepare_threshold=None, connect_timeout=10,
                               row_factory=_row_factory, **ssl)
        conn.adapters.register_loader("timestamptz", _Time)
        conn.adapters.register_loader("jsonb", TextLoader)  # giữ dạng chữ: repository tự đọc JSON
        return conn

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
        rows, (head, tail) = [tuple(r) for r in seq], _pg(sql).rsplit("VALUES", 1)
        values, _, rest = tail.partition(")")
        for i in range(0, len(rows), BATCH):
            part = rows[i:i + BATCH]
            self._run(f"{head}VALUES {', '.join([values.strip() + ')'] * len(part))}{rest}", [v for r in part for v in r])

    def load(self, tables: dict[str, list[dict]]) -> dict[str, int]:
        """Chép các bảng (đã xếp theo thứ tự khóa ngoại). Dòng đã có thì cập nhật, nên chạy lại không sinh bản trùng."""
        done = {}
        for name, rows in tables.items():
            key = [r[0] for r in self._run("SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid "
                                           "AND a.attnum = ANY(i.indkey) WHERE i.indisprimary AND i.indrelid = %s::regclass",
                                           (f"{SCHEMA}.{name}",))]
            types = repo.COLUMNS[name]
            cols = [k for k in types if rows and k in rows[0]]
            if not rows or not set(key) <= set(cols):
                continue
            update = ", ".join(f"{k} = excluded.{k}" for k in cols if k not in key)
            self.executemany(f"INSERT INTO {SCHEMA}.{name} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)}) "
                             f"ON CONFLICT ({', '.join(key)}) DO " + (f"UPDATE SET {update}" if update else "NOTHING"),
                             [[_value(r[k], types[k]) for k in cols] for r in rows])
            done[name] = len(rows)
        return done

    @contextmanager
    def transaction(self, lock: int = WRITE_LOCK, wait: int = 20) -> Iterator["PgState"]:
        with self._lock:
            if self._depth == 0:
                self._ready()
                # Đặt giới hạn trong giao dịch (pooler không giữ cài đặt giữa các giao dịch): máy chủ bị đóng băng
                # khi đang giữ khóa thì Postgres tự hủy giao dịch đó, không chặn các máy chủ khác.
                self._conn.execute(f"BEGIN; SET LOCAL idle_in_transaction_session_timeout = '15s'; "
                                   f"SET LOCAL lock_timeout = '{wait}s'; SELECT pg_advisory_xact_lock({lock})")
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


def _value(v, kind: str):
    """Ô trống trong file nguồn là NULL; cờ 0/1 hoặc Y/N là BOOLEAN."""
    if v is None or v == "":
        return None
    return v in (1, "1", "Y", True) if kind == "BOOLEAN" else v


class SplitStore:
    """Kho chia đôi: bảng trạng thái ở Postgres, bản đọc của dữ liệu nguồn ở SQLite.

    Không câu SQL nào được dùng bảng của cả hai bên."""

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

    def mirror(self, users: dict[str, dict]) -> dict[str, int]:
        """Chép dữ liệu nguồn và kết quả đối soát lên Postgres. Không đổi gì so với lần trước thì bỏ qua."""
        def read(table: str) -> list[dict]:
            return [dict(r) for r in self.local.execute(f"SELECT * FROM {table}")]
        local = {r[0] for r in self.local.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        tables = {t: read(t) if t in local else [] for t in repo.COLUMNS if t not in TABLES}
        tables |= self._results(tables["findings"], tables["analysis"])
        used = {r[k] for t, k in (("sla_policies", "provider"), ("merchant_provider_contracts", "provider"),
                                  ("payments", "provider"), ("settlements", "provider"), ("cod_shipments", "carrier"))
                for r in tables[t] if r.get(k)}
        tables["providers"] = [dict(provider=p, name_vi=PROVIDER_NAMES.get(p, p), kind=PROVIDER_KIND.get(p, "gateway"))
                               for p in sorted(used)]
        shops = {m["merchant_id"] for m in tables["merchants"]}
        tables["users"] = [dict(user_id=k) | u for k, u in users.items() if u["merchant_id"] in shops | {None}]
        digest = hashlib.sha256(json.dumps(tables, ensure_ascii=False).encode()).hexdigest()
        with self.state.transaction(COPY_LOCK, 90):
            if not repo.first_time(self, f"mirror:{digest}", datetime.now(VN_TZ).isoformat(timespec="seconds")):
                return {}
            return self.state.load(tables)

    @staticmethod
    def _results(findings: list[dict], analysis: list[dict]) -> dict[str, list[dict]]:
        return dict(findings=[json.loads(r["data"]) | dict(details=r["data"]) for r in findings],
                    analysis=[dict(merchant_id=r["merchant_id"], details=r["data"]) for r in analysis])

    def mirror_results(self, merchant_id: str) -> None:
        """Chép lại kết quả đối soát của một shop lên Postgres sau khi tính lại."""
        self.state.load(self._results(*([dict(r) for r in self.local.execute(
            f"SELECT * FROM {t} WHERE merchant_id = ?", (merchant_id,))] for t in ("findings", "analysis"))))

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
