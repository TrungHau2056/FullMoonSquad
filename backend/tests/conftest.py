import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("VAR_DIR", tempfile.mkdtemp(prefix="fms-test-"))
os.environ.setdefault("DEMO_MODE", "1")
os.environ["PARTNER_SIM"] = "1"
os.environ["LLM_PROVIDER"] = "mock"  # test không bao giờ gọi AI thật, kể cả khi .env đặt khác
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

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
