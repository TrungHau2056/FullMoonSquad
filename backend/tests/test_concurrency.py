"""Ba lỗi liên quan tới tiền: hai người bấm cùng lúc, hoàn quá số khách trả, gửi hai lần sát nhau."""
import asyncio
import threading
import types

import pytest

from app import config, db
from app import events as ev
from app import repository as repo
from app.api import http
from app.approvals import fsm
from app.approvals.fsm import Actor, DomainError
from app.approvals.service import ApprovalService
from app.audit import log as audit
from app.ingest.pii import init_vault

ACCT, OWNER = Actor("u-a", "accountant", "Kế toán"), Actor("u-o", "owner", "Chủ shop")
F = dict(finding_id="FND-ORD-1", merchant_id="MCH-001", order_id="ORD-1", status="OPEN", root_cause_code="CANCEL_NOT_REFUNDED",
         open_exposure_vnd=-100_000, received_vnd=100_000, entitled_net_vnd=0, priority="P0", owner="merchant_finance",
         provider="MOMO", evidence_refs=["ORD-1"], extra=dict(refund_amount=100_000), is_exception=1)


def _connect(path):
    """Một máy chủ. Có TEST_DATABASE_URL thì phần trạng thái nằm ở Postgres, như khi chạy với Supabase."""
    local = db.connect(path)
    if not config.DATABASE_URL:
        return local
    import psycopg
    from app.adapters.postgres import PgState, SplitStore
    return SplitStore(local, PgState(psycopg.conninfo.make_conninfo(config.DATABASE_URL, dbname="fms_race")))


def _service(path) -> ApprovalService:
    conn, bus = _connect(path), ev.EventBus()
    bus.subscribe("*", lambda *e: audit.append(conn, *e))
    return ApprovalService(conn, bus)


@pytest.fixture()
def path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "VAULT_DB", tmp_path / "vault.db")
    init_vault().close()
    p = tmp_path / "store.db"
    conn = _connect(p)
    if config.DATABASE_URL:
        _wipe(conn)
    repo.init(conn)
    audit.init(conn)
    conn.execute("CREATE TABLE payments (payment_id, merchant_id, order_id, status, amount_vnd)")
    conn.execute("CREATE TABLE refunds (refund_id, merchant_id, order_id, status, amount_vnd)")
    conn.execute("CREATE TABLE cod_shipments (shipment_id, merchant_id, order_id, cod_collected, cod_amount_vnd)")
    conn.execute("INSERT INTO payments VALUES ('P1', 'MCH-001', 'ORD-1', 'CAPTURED', 100000)")
    repo.save_findings(conn, [F])
    conn.commit()
    conn.close()
    return p


def _wipe(conn):
    raw = conn.state._conn
    raw.execute("ALTER TABLE fms.audit_log DISABLE TRIGGER ALL")
    raw.execute("TRUNCATE fms.merchants, fms.idempotency, fms.audit_log CASCADE")
    conn.state.load(dict(merchants=[dict(merchant_id="MCH-001", trade_name="Thử")],
                         users=[dict(user_id=u, name=u, role=r, merchant_id="MCH-001")
                                for u, r in (("u-a", "accountant"), ("u-o", "owner"), ("u-k2", "accountant"))],
                         sales_orders=[dict(order_id="ORD-1", merchant_id="MCH-001")],
                         findings=[F | dict(root_cause_code=None, status="NEEDS_REVIEW", details="{}")]))
    raw.execute("ALTER TABLE fms.audit_log ENABLE TRIGGER ALL")


def _race(path, jobs):
    """Chạy các việc cùng lúc, mỗi việc một kết nối riêng như hai máy chủ khác nhau."""
    gate, out = threading.Barrier(len(jobs)), [None] * len(jobs)

    def work(i, job):
        s = _service(path)
        try:
            gate.wait()
            out[i] = job(s)
        except DomainError as e:
            out[i] = e.code
        except Exception as e:  # noqa: BLE001 - lỗi trong luồng phải hiện ra ở test
            out[i] = repr(e)
        finally:
            s.conn.close()
    threads = [threading.Thread(target=work, args=x) for x in enumerate(jobs)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert all(isinstance(x, dict) or x in ("wrong_state", "duplicate_action") for x in out), out
    return out


def _manual(s, amount, actor=ACCT, kind="REFUND"):
    return s.draft("MCH-001", "FND-ORD-1", actor, manual=dict(action_type=kind, amount_vnd=amount))["action"]


@pytest.mark.parametrize("_", range(8))
def test_approve_and_reject_at_once_only_one_wins(path, _):
    s = _service(path)
    aid = _manual(s, 100_000)["action_id"]
    other = Actor("u-k2", "accountant", "Kế toán 2")
    got = _race(path, [lambda x: x.decide("MCH-001", aid, other, "approve"),
                       lambda x: x.decide("MCH-001", aid, OWNER, "reject", "sai số")])
    assert got.count("wrong_state") == 1
    a = repo.action(s.conn, "MCH-001", aid)
    assert (a["status"] == fsm.APPROVED and a["rejection"] is None) or (a["status"] == fsm.REJECTED and a["approval_1"] is None)
    events = [e["event_type"] for e in audit.events(s.conn, "MCH-001")]
    assert events.count(ev.APPROVAL_COMPLETED) == 1 and events.count(ev.ACCESS_DENIED) == 1  # lượt bị từ chối vẫn có trong nhật ký
    assert audit.verify(s.conn)["ok"]
    s.conn.close()


@pytest.mark.parametrize("_", range(8))
def test_two_drafts_at_once_create_one_action(path, _):
    got = _race(path, [lambda x: _manual(x, 60_000), lambda x: _manual(x, 60_000, OWNER)])
    assert got.count("duplicate_action") == 1
    s = _service(path)
    assert len(repo.actions(s.conn, "MCH-001")) == 1
    s.conn.close()


def test_refund_never_exceeds_what_the_customer_paid(path):
    s = _service(path)
    for amount, code in ((100_001, "refund_over_limit"), (0, "refund_amount_required")):
        with pytest.raises(DomainError) as e:
            _manual(s, amount)
        assert e.value.code == code
    assert "100.000 ₫" in _error(s, 100_001)
    s.conn.execute("INSERT INTO refunds VALUES ('R1', 'MCH-001', 'ORD-1', 'COMPLETED', 30000)")
    s.conn.commit()
    assert _error(s, 70_001) and repo.actions(s.conn, "MCH-001") == []
    a = _manual(s, 70_000)
    s.decide("MCH-001", a["action_id"], Actor("u-k2", "accountant", "Kế toán 2"), "approve")
    s.outcome("MCH-001", a["action_id"], ACCT, "executed", external_ref="REF-1")
    s.add_receipt("MCH-001", "ORD-1", "refund", 70_000, ACCT)
    assert repo.action(s.conn, "MCH-001", a["action_id"])["status"] == fsm.CLOSED
    assert "0 ₫" in _error(s, 1)  # đã hoàn đủ rồi thì không lập thêm được
    s.conn.close()


def test_refund_counts_cash_collected_by_the_carrier(path):
    s = _service(path)
    s.conn.execute("UPDATE payments SET status = 'COD'")
    assert _error(s, 1)
    s.conn.execute("INSERT INTO cod_shipments VALUES ('S1', 'MCH-001', 'ORD-1', 'Y', 100000)")
    s.conn.commit()
    assert _manual(s, 100_000)["status"] == fsm.PROPOSED
    s.conn.close()


def _error(s, amount) -> str:
    with pytest.raises(DomainError) as e:
        _manual(s, amount)
    return e.value.message


# ------------------------------------------------------------------ Idempotency-Key
class _Request:
    method, url, state = "POST", types.SimpleNamespace(path="/x"), types.SimpleNamespace()

    def __init__(self, body=b"{}", key="khoa-12345"):
        self.headers, self._body = {"idempotency-key": key}, body

    async def body(self):
        return self._body


def _send(conn, run, **kw):
    return asyncio.run(http.idempotent(_Request(**kw), conn, "u-a", run))


def test_second_click_while_the_first_is_running_does_not_run_again(path):
    a, b, runs = _connect(path), _connect(path), []

    def slow():
        runs.append(1)
        seen = []  # lượt thứ hai tới giữa lúc lượt đầu đang chạy, ở máy chủ khác
        t = threading.Thread(target=lambda: seen.append(_code(b, lambda: runs.append(2))))
        t.start()
        t.join()
        return 201, dict(second=seen[0])
    first = _send(a, slow)
    assert first.status_code == 201 and b"idempotency_in_progress" in first.body and runs == [1]
    again = _send(b, lambda: runs.append(3))
    assert again.body == first.body and again.headers["idempotent-replayed"] == "true" and runs == [1]
    a.close()
    b.close()


def _code(conn, run, **kw):
    try:
        return _send(conn, run, **kw).status_code
    except http.ProblemError as e:
        return e.code


def test_failed_request_releases_the_key(path):
    conn = _connect(path)

    def boom():
        raise RuntimeError("hỏng")
    with pytest.raises(RuntimeError):
        _send(conn, boom)
    assert _code(conn, lambda: (422, {})) == 422
    assert _code(conn, lambda: (201, {})) == 201
    assert _code(conn, lambda: (201, {}), body=b"khac") == "idempotency_key_reused"
    conn.close()


def test_key_left_by_a_dead_server_is_taken_over(path):
    conn = _connect(path)
    with db.transaction(conn):
        repo.idem_reserve(conn, "u-a", "khoa-12345", "POST", "/x", "cu", "2026-01-01T00:00:00+07:00")
    assert _code(conn, lambda: (201, {})) == 201
    conn.close()
