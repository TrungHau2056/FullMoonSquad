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
    assert set(pg.TABLES) == {"actions", "action_approvals", "consents", "ai_runs", "demo_receipts", "idempotency", "partner_events",
                              "chat_turns", "once_marks", "feedback", "audit_log", "fee_versions", "reconciliation_runs",
                              "reconciliation_run_items", "approval_settings", "merchant_channels", "staff_invitations",
                              "source_connections", "shop_setup", "import_batches", "import_rows", "ai_reviews", "own_tasks",
                              "bank_leads", "service_offers"}
    assert pg._pg("SELECT details FROM actions WHERE a = ? AND b LIKE 'x%'") == "SELECT details FROM fms.actions WHERE a = %s AND b LIKE 'x%%'"
    for t in db.SOURCE_TABLES + db.REFERENCE_TABLES + ("findings", "analysis", "ingest_issues"):
        assert not pg._TABLE.search(f"SELECT * FROM {t}")
    assert len(repo.COLUMNS) == 48 and "vault" not in repo.COLUMNS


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
    monkeypatch.setattr(pg, "PING_AFTER", -1)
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


def test_unreachable_database_keeps_the_demo_readable_but_stops_a_real_deployment(tmp_path, monkeypatch):
    for name, value in (("VAR_DIR", tmp_path), ("STORE_DB", tmp_path / "store.db"), ("VAULT_DB", tmp_path / "vault.db"),
                        ("DATABASE_URL", "postgresql://u:p@127.0.0.1:9/x")):
        monkeypatch.setattr(config, name, value)
    c = container.build()
    assert not hasattr(c.conn, "state") and repo.findings(c.conn, "MCH-018")
    c.conn.close()
    monkeypatch.setattr(config, "DEMO_MODE", False)
    with pytest.raises(pg.Unreachable):
        container.build()


@needs_pg
def test_old_tables_are_not_used_with_a_new_schema(monkeypatch):
    monkeypatch.setattr(repo, "SCHEMA_SQL", repo.SCHEMA_SQL + " ")
    with pytest.raises(RuntimeError, match="schema.sql đã đổi"):
        pg.PgState(URL)


# ------------------------------------------------------------------ dataset BTC trên schema nguyên bản
OFFICIAL = config.ROOT / "dataset" / "ai-merchant-revenue-assurance"


@pytest.fixture(scope="module")
def official(tmp_path_factory):
    """Một máy chủ chạy dataset BTC, database trống, không nới ràng buộc nào."""
    with pg.psycopg.connect(URL, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS fms_official WITH (FORCE)")
        admin.execute("CREATE DATABASE fms_official")
    tmp, mp = tmp_path_factory.mktemp("official"), pytest.MonkeyPatch()
    for name, value in (("VAR_DIR", tmp), ("STORE_DB", tmp / "store.db"), ("VAULT_DB", tmp / "vault.db"), ("DATA_DIR", OFFICIAL),
                        ("DATABASE_URL", pg.psycopg.conninfo.make_conninfo(URL, dbname="fms_official"))):
        mp.setattr(config, name, value)
    mp.setenv("DATA_SOURCE", "official")
    c = container.build()
    yield c
    c.conn.close()
    mp.undo()


@needs_pg
def test_official_dataset_loads_completely_and_identically(official):
    """Mỗi bảng đủ dòng, và từng ô bằng bản mà rule đã dùng để tính."""
    pgc, total = official.conn.state, 0
    for t in db.SOURCE_TABLES + db.REFERENCE_TABLES + ("chart_of_accounts",):
        types = repo.COLUMNS[t]
        local = [dict(r) for r in official.conn.local.execute(f"SELECT * FROM {t}")]
        cols = list(local[0])
        assert set(cols) <= set(types), t
        there = {tuple(map(_same, r)) for r in pgc._run(f"SELECT {', '.join(cols)} FROM fms.{t}")}
        here = {tuple(_same(pg._value(r[k], types[k])) for k in cols) for r in local}
        assert there == here, t
        total += len(local)
    assert total > 36_000
    n = {t: pgc._run(f"SELECT COUNT(*) FROM fms.{t}").fetchone()[0] for t in ("findings", "analysis", "providers", "users")}
    assert n == dict(findings=2400, analysis=40, providers=n["providers"], users=11) and n["providers"] >= 10


def _same(v):
    """So theo nghĩa: số và chữ số như nhau, thời điểm không phụ thuộc cách viết múi giờ."""
    return None if v is None else str(v)


@needs_pg
def test_second_start_copies_nothing(official):
    from app.api.security import USERS
    assert official.conn.mirror(USERS) == {}


@needs_pg
def test_approvals_become_rows_and_the_database_refuses_bad_ones(official):
    c, shop = official, "MCH-018"
    acct, owner = Actor("u-018-acct", "accountant", "Anh Tú"), Actor("u-018-owner", "owner", "Chị Lan")
    appr2 = Actor("u-018-appr2", "approver2", "Chị Hằng")
    a = c.approvals.draft(shop, "FND-ORD-00047", acct, manual=dict(action_type="LEDGER_FIX", amount_vnd=418_460))["action"]
    c.approvals.decide(shop, a["action_id"], owner, "approve")
    c.approvals.decide(shop, a["action_id"], appr2, "request_info", "thiếu biên bản")
    c.approvals.decide(shop, a["action_id"], owner, "approve")
    c.approvals.decide(shop, a["action_id"], appr2, "approve")
    rows = c.conn.execute("SELECT level, decision, decided_by, voided_at IS NOT NULL FROM action_approvals ORDER BY approval_id")
    assert [tuple(r) for r in rows] == [(1, "approve", "u-018-owner", True), (2, "request_info", "u-018-appr2", False),
                                        (1, "approve", "u-018-owner", False), (2, "approve", "u-018-appr2", False)]
    got = c.conn.execute("SELECT status, amount_vnd, requested_by FROM actions WHERE action_id = ?", (a["action_id"],)).fetchone()
    assert tuple(got) == ("APPROVED", 418_460, "u-018-acct")
    bad = (
        ("một người ký cả hai lượt", "INSERT INTO action_approvals (action_id, level, decision, decided_by, decided_at) "
                                    f"VALUES ('{a['action_id']}', 2, 'approve', 'u-018-owner', now())"),
        ("đề xuất cho đơn của shop khác", "UPDATE actions SET order_id = 'ORD-00373'"),
        ("trạng thái lạ", "UPDATE actions SET status = 'PAID'"),
        ("số tiền âm", "UPDATE actions SET amount_vnd = -1"),
        ("thanh toán trỏ sang đơn shop khác", "UPDATE fms.payments SET order_id = 'ORD-00373' WHERE payment_id = 'PAY-000045'"),
        ("xóa đơn đang có chứng từ", "DELETE FROM fms.sales_orders WHERE order_id = 'ORD-00047'"))
    for why, sql in bad:
        with pytest.raises(pg.psycopg.errors.IntegrityError):
            c.conn.state.execute(sql)
            pytest.fail("database không chặn: " + why)


@needs_pg
def test_upgrade_tables_reject_bad_rows(official):
    """schema_v2.sql: database tự chặn những gì tài liệu nói, kể cả khi code gọi sai. Xong thì hủy hết."""
    with pg.psycopg.connect(pg.psycopg.conninfo.make_conninfo(URL, dbname="fms_official")) as c:
        c.execute("SET search_path TO fms")
        E = pg.psycopg.errors

        def blocked(error, query):
            with pytest.raises(error), c.transaction():
                c.execute(query)
        row = c.execute("SELECT sum(orders), sum(matched), sum(missing_vnd) FROM shop_overview WHERE merchant_id = 'MCH-018' AND channel = 'WEB'").fetchone()
        assert row[:2] == (32, 22) and row[2] > 0  # bằng số trên màn Tổng quan
        fee = ("INSERT INTO fee_versions (fee_version_id, merchant_id, base_contract_id, percent_bps, fixed_fee_vnd, commission_bps, effective_from, "
               "effective_to, source, affected_orders, created_by, created_at, details) VALUES ('{}', 'MCH-018', '{}', {}, 0, 0, '2026-12-01', {}, "
               "'MANUAL', 0, 'u-018-owner', now(), '{{}}')")
        c.execute(fee.format("F1", "CTR-0203", 160, "'2026-12-31'"))
        blocked(E.CheckViolation, fee.format("F2", "CTR-0203", -1, "NULL"))
        blocked(E.CheckViolation, fee.format("F3", "CTR-0203", 160, "'2026-11-01'"))
        blocked(E.ForeignKeyViolation, fee.format("F4", "CTR-9999", 160, "NULL"))
        blocked(E.CheckViolation, "INSERT INTO approval_settings (merchant_id, single_approver_limit_vnd, updated_by, updated_at, details) "
                                  "VALUES ('MCH-018', 1000001, 'u-018-owner', now(), '{}')")
        c.execute("INSERT INTO import_batches (import_id, merchant_id, source_type, file_name, rows_total, rows_new, rows_duplicate, rows_error, "
                  "rows_matched, created_by, created_at, details) VALUES ('I1', 'MCH-018', 'bank', 'a.csv', 1, 1, 0, 0, 0, 'u-018-owner', now(), '{}')")
        line = "INSERT INTO import_rows (merchant_id, source_type, row_key, import_id, line_no, details) VALUES ('{}', 'bank', 'FT1', 'I1', {}, '{{}}')"
        c.execute(line.format("MCH-018", 2))
        blocked(E.UniqueViolation, line.format("MCH-018", 3))  # một giao dịch chỉ một lần
        c.rollback()


@needs_pg
@pytest.mark.parametrize("table, mark", [("own_tasks", "schema3"), ("bank_leads", "schema4"), ("service_offers", "schema5")])
def test_later_upgrades_add_their_tables_and_keep_existing_rows(official, table, mark):
    """Database đang ở bản 2 (web hiện tại): khởi động thêm đúng các bảng của bản mới, dữ liệu cũ còn nguyên, lần sau không chạy lại."""
    url = pg.psycopg.conninfo.make_conninfo(URL, dbname="fms_official")
    with pg.psycopg.connect(url, autocommit=True) as c:
        c.execute(f"DROP TABLE fms.{table}")
        c.execute(f"DELETE FROM fms.once_marks WHERE mark LIKE '{mark}:%'")
        before = c.execute("SELECT count(*) FROM fms.sales_orders").fetchone()[0], c.execute("SELECT count(*) FROM fms.audit_log").fetchone()[0]
        for _ in range(2):
            pg.PgState(url).close()
        names = [t.removeprefix("fms.") for t in table.split(", ")]
        assert all(c.execute(f"SELECT to_regclass('fms.{t}') IS NOT NULL").fetchone()[0] for t in names)
        assert c.execute(f"SELECT count(*) FROM fms.once_marks WHERE mark LIKE '{mark}:%'").fetchone()[0] == 1
        assert before == (c.execute("SELECT count(*) FROM fms.sales_orders").fetchone()[0], c.execute("SELECT count(*) FROM fms.audit_log").fetchone()[0])
        assert all(c.execute(f"SELECT relrowsecurity FROM pg_class WHERE oid = 'fms.{t}'::regclass").fetchone()[0] for t in names)
