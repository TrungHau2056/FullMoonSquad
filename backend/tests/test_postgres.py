"""Kho trạng thái trên Postgres. Cần TEST_DATABASE_URL trỏ tới một Postgres cục bộ, ví dụ:
docker run -d --rm -e POSTGRES_PASSWORD=x -p 127.0.0.1:55432:5432 postgres:17-alpine
"""
import os
import threading

import pytest

from app import config, container, db
from app import repository as repo
from app.adapters import postgres as pg
from app.approvals.fsm import Actor
from app.audit import log as audit

URL = os.environ["DATABASE_URL"]
needs_pg = pytest.mark.skipif(not URL, reason="chưa đặt TEST_DATABASE_URL")


def test_every_state_table_goes_to_postgres_and_source_tables_stay_local():
    assert set(pg.TABLES) == {"actions", "consents", "ai_runs", "demo_receipts", "idempotency", "partner_events", "chat_turns",
                              "once_marks", "audit_log"}
    assert pg._pg("SELECT data FROM actions WHERE a = ? AND b LIKE 'x%'") == "SELECT data FROM fms.actions WHERE a = %s AND b LIKE 'x%%'"
    for t in db.SOURCE_TABLES + db.REFERENCE_TABLES + ("findings", "analysis", "ingest_issues"):
        assert not pg._TABLE.search(f"SELECT * FROM {t}")
    assert "vault" not in pg._ddl()


@pytest.fixture()
def state():
    s = pg.PgState(URL)
    yield s
    s.close()


@needs_pg
def test_audit_chain_from_two_servers_does_not_fork(state):
    before = audit.verify(state)
    assert before["ok"]

    def work(name):
        s = pg.PgState(URL)
        for i in range(25):
            audit.append(s, "X", name, "MCH-T", f"{name}{i}", {"i": i})
        s.close()
    threads = [threading.Thread(target=work, args=(n,)) for n in "ab"]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert audit.verify(state) == dict(ok=True, checked=before["checked"] + 50, broken_at=None)


@needs_pg
def test_audit_rows_cannot_be_changed(state):
    audit.append(state, "X", "u", "MCH-T", "S", {})
    for sql in ("UPDATE audit_log SET actor = 'ai do'", "DELETE FROM audit_log", "TRUNCATE fms.audit_log"):
        with pytest.raises(pg.psycopg.Error, match="chỉ cho ghi thêm"):
            state.execute(sql)
    assert audit.verify(state)["ok"]


@needs_pg
def test_failed_transaction_leaves_nothing_and_connection_still_works(state):
    n = audit.verify(state)["checked"]
    with pytest.raises(RuntimeError):
        with state.transaction():
            audit.append(state, "X", "u", "MCH-T", "S", {})
            raise RuntimeError("sập giữa chừng")
    with pytest.raises(pg.psycopg.Error):
        with state.transaction():
            audit.append(state, "X", "u", "MCH-T", "S", {})
            state.execute("SELECT khong_co FROM actions")
    assert audit.verify(state) == dict(ok=True, checked=n, broken_at=None)


@needs_pg
def test_reconnects_after_the_server_drops_the_connection(state, monkeypatch):
    with pg.psycopg.connect(URL, autocommit=True) as admin:
        admin.execute("SELECT pg_terminate_backend(%s)", (state._conn.info.backend_pid,))
    monkeypatch.setattr(pg, "PING_AFTER", 0)
    audit.append(state, "X", "u", "MCH-T", "sau khi mất kết nối", {})
    assert audit.verify(state)["ok"]


@needs_pg
def test_work_survives_a_restart(tmp_path, monkeypatch):
    for name, value in (("VAR_DIR", tmp_path), ("STORE_DB", tmp_path / "store.db"), ("VAULT_DB", tmp_path / "vault.db")):
        monkeypatch.setattr(config, name, value)
    actor = Actor("u-015-acct", "accountant", "Anh Tú")
    c = container.build()
    a = c.approvals.draft("MCH-015", "FND-ORD-F1502", actor,
                          manual=dict(action_type="LEDGER_FIX", amount_vnd=1234))["action"]
    c.approvals.decide("MCH-015", a["action_id"], Actor("u-015-owner", "owner", "Chủ"), "approve")
    count = audit.verify(c.conn)["checked"]
    generated = c.conn.execute("SELECT COUNT(*) FROM audit_log WHERE event_type = 'FINDING_GENERATED'").fetchone()[0]
    findings = repo.findings(c.conn, "MCH-015")
    c.conn.close()

    c = container.build()  # máy chủ mới: xóa hết file tạm, dựng lại từ đầu
    kept = repo.action(c.conn, "MCH-015", a["action_id"])
    assert kept["status"] == "REVIEWED" and kept["approval_1"]["user_id"] == "u-015-owner"
    assert audit.verify(c.conn) == dict(ok=True, checked=count, broken_at=None)  # không ghi lại kết quả đối soát
    assert c.conn.execute("SELECT COUNT(*) FROM audit_log WHERE event_type = 'FINDING_GENERATED'").fetchone()[0] == generated
    assert repo.findings(c.conn, "MCH-015") == findings
    c.conn.close()
