import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("VAR_DIR", tempfile.mkdtemp(prefix="fms-test-"))
os.environ.setdefault("DEMO_MODE", "1")
os.environ["PARTNER_SIM"] = "1"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")  # không bao giờ đụng kho thật khai trong .env
os.environ["LLM_PROVIDER"] = "mock"  # test không bao giờ gọi AI thật, kể cả khi .env đặt khác
os.environ["ONLINE_ONLY"] = "0"  # đáp án của đề gồm cả đơn tại quầy và tiền mặt; phạm vi bán online có test riêng
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

if PG := os.environ["DATABASE_URL"]:
    # Chạy bộ kiểm thử trên Postgres: chỉ nhận máy cục bộ, vì kho sẽ bị xóa sạch trước khi chạy.
    import psycopg
    if psycopg.conninfo.conninfo_to_dict(PG).get("host") not in ("127.0.0.1", "localhost"):
        raise SystemExit("TEST_DATABASE_URL phải là Postgres trên máy này")


@pytest.fixture(scope="session", autouse=True)
def _clean_postgres():
    if PG:
        with psycopg.connect(PG, autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS fms CASCADE")
            c.execute("DROP DATABASE IF EXISTS fms_race")  # kho riêng cho test_concurrency, được xóa giữa các test
            c.execute("CREATE DATABASE fms_race")
        for url in (PG, psycopg.conninfo.make_conninfo(PG, dbname="fms_race")):
            _relaxed_schema(url)


def _relaxed_schema(url):
    """Fixture tự dựng thiếu nhiều cột mà dataset BTC có. Bỏ NOT NULL ở các bảng nguồn; bảng trạng thái giữ nguyên mọi ràng buộc.
    Dataset BTC được thử trên schema nguyên bản ở test_postgres.py."""
    from app.adapters.postgres import TABLES, PgState
    PgState(url).close()
    with psycopg.connect(url, autocommit=True) as c:
        for t, col in c.execute("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'fms' "
                                "AND is_nullable = 'NO'").fetchall():
            if t not in TABLES:
                try:
                    c.execute(f"ALTER TABLE fms.{t} ALTER COLUMN {col} DROP NOT NULL")
                except psycopg.Error:
                    pass  # cột khóa chính


from app.api.main import app  # noqa: E402


def _auto_idempotency_key(request):
    """POST đổi trạng thái cần Idempotency-Key: test nào không tự đặt thì mỗi request được một khóa mới."""
    if request.headers.pop("x-test-no-idempotency-key", None):
        return
    if request.method == "POST" and "idempotency-key" not in request.headers:
        request.headers["Idempotency-Key"] = uuid.uuid4().hex


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        c.event_hooks = {"request": [_auto_idempotency_key], "response": []}
        yield c


def _login(client, user_id):
    r = client.post("/api/v1/auth/login", json={"user_id": user_id})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def login(client):
    cache = {}

    def get(user_id):
        if user_id not in cache:
            cache[user_id] = _login(client, user_id)
        return cache[user_id]
    return get
