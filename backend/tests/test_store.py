"""Kho SQLite: giao dịch lồng nhau, nhật ký ghi theo lô, đổi trạng thái đi cùng nhật ký, phân trang /audit."""
import sqlite3
import threading

import pytest

from app import db
from app import events as ev
from app import repository as repo
from app.approvals import consent
from app.approvals.fsm import Actor
from app.audit import log as audit

OWNER = Actor(user_id="u-1", role="owner", name="Chủ shop")


def _open(path):
    conn = db.connect(path)
    repo.init(conn)
    audit.init(conn)
    return conn


@pytest.fixture()
def store(tmp_path):
    conn = _open(tmp_path / "store.db")
    yield conn
    conn.close()


def _event(i):
    return ("X", "u", "MCH-001", f"S{i}", {"i": i})


def _subjects(conn):
    return [r[0] for r in conn.execute("SELECT subject_id FROM audit_log ORDER BY seq")]


def test_batch_keeps_order_and_continues_the_chain(store):
    audit.append(store, *_event(0))
    last = audit.append_many(store, [_event(i) for i in range(1, 6)])
    assert last["seq"] == 6
    audit.append(store, *_event(6))
    assert _subjects(store) == [f"S{i}" for i in range(7)]
    assert audit.verify(store) == dict(ok=True, checked=7, broken_at=None)
    assert audit.append_many(store, []) is None


def test_failure_inside_nested_transaction_leaves_nothing(store):
    with pytest.raises(RuntimeError):
        with db.transaction(store):
            audit.append(store, *_event(1))  # tự commit khi đứng một mình, ở đây phải bị hoãn
            store.commit()
            raise RuntimeError("sập giữa chừng")
    assert _subjects(store) == []
    audit.append(store, *_event(2))  # sau khi hoàn tác vẫn ghi tiếp được
    assert audit.verify(store)["checked"] == 1


def test_state_is_not_saved_when_audit_fails(store):
    bus = ev.EventBus()

    def broken(*_):
        raise sqlite3.OperationalError("nhật ký hỏng")
    bus.subscribe("*", broken)
    with pytest.raises(sqlite3.OperationalError):
        consent.grant(store, bus, "MCH-001", "RM_VIEW", "thử", OWNER)
    assert repo.consents(store) == []


def test_two_connections_do_not_fork_the_chain(tmp_path):
    path = tmp_path / "store.db"
    _open(path).close()
    errors = []

    def work(name):
        conn = db.connect(path)
        try:
            for i in range(25):
                audit.append(conn, "X", name, "MCH-001", f"{name}{i}", {})
        except Exception as e:  # noqa: BLE001 - gom lỗi của luồng để test báo
            errors.append(e)
        finally:
            conn.close()
    threads = [threading.Thread(target=work, args=(n,)) for n in "ab"]
    [t.start() for t in threads]
    [t.join() for t in threads]
    conn = db.connect(path)
    assert not errors and audit.verify(conn) == dict(ok=True, checked=50, broken_at=None)
    conn.close()


def test_publish_many_falls_back_to_single_handlers():
    bus, seen, batches = ev.EventBus(), [], []
    bus.subscribe("X", lambda *e: seen.append(e))
    bus.subscribe("*", lambda *e: pytest.fail("đã có batch thì không gọi từng cái"), batch=batches.append)
    events = [_event(i) for i in range(3)]
    bus.publish_many(events)
    assert seen == events and batches == [events]


def test_audit_pages_cover_every_event_once(client, login):
    h = login("u-018-acct")
    full = client.get("/api/v1/audit", headers=h, params={"limit": 200}).json()["data"]
    seen, cursor = [], None
    while len(seen) < len(full):
        q = {"limit": 7} | ({"cursor": cursor} if cursor else {})
        page = client.get("/api/v1/audit", headers=h, params=q).json()
        seen += [e["seq"] for e in page["data"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen[:len(full)] == [e["seq"] for e in full] and len(set(seen)) == len(seen)
    assert client.get("/api/v1/audit", headers=h, params={"cursor": "WyJhIl0"}).status_code == 400
