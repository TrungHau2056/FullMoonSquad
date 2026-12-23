"""Gợi ý đơn trùng số tiền và khóa kỳ đối soát. Chạy trên dataset BTC."""
import pytest

from app import repository as repo
from app.approvals.fsm import DomainError
from app.audit import log as audit
from app.rules import calendar as cal
from tests.test_shop import ACCT, FIRST, HEAD, LAST, M, OWNER, c, fee, order, server  # noqa: F401

GHN = HEAD + "01/12/2026,743.510,,GHN CHUYEN TIEN COD,FT-GHN-1\n"


def put(c, text):
    return c.imports.confirm(M, "bank", ACCT, "sk.csv", text.encode(), None, None)


def code(fn, *a, **kw):
    with pytest.raises(DomainError) as e:
        fn(*a, **kw)
    return e.value.code


# ------------------------------------------------------------------ gợi ý đơn trùng số tiền
def test_same_amount_is_suggested_and_only_a_person_links_it(c):
    put(c, GHN)
    v = c.credits.view(M)["unknown"]
    assert [(x["amount_vnd"], [k["order_id"] for k in x["candidates"]]) for x in v] == [(743_510, ["ORD-00710"])]
    assert v[0]["candidates"][0]["partner_in_text"] and order(c, "ORD-00710")["received_vnd"] == 0  # chưa ai gắn thì chưa đổi gì
    others = {f["order_id"]: f for f in repo.findings(c.conn, M)}
    r = c.credits.link(M, ACCT, v[0]["line_id"], "ORD-00710")
    f = order(c, "ORD-00710")
    assert (f["received_vnd"], f["open_exposure_vnd"], r["run"]["orders_changed"]) == (743_510, 0, 1)
    assert {o for o, x in others.items() if order(c, o) != x} == {"ORD-00710"}
    v = c.credits.view(M)
    assert not v["unknown"] and v["linked"][0]["linked_by"] == ACCT.user_id and v["linked"][0]["can_unlink"]
    e = next(x for x in audit.events(c.conn, M, limit=50) if x["event_type"] == "CREDIT_LINKED")
    assert e["actor"] == ACCT.user_id and e["payload"]["order_id"] == "ORD-00710"
    assert code(c.credits.link, M, ACCT, v["linked"][0]["line_id"], "ORD-00710") == "already_linked"


def test_wrong_link_can_be_undone(c):
    before = order(c, "ORD-00710")
    put(c, GHN)
    lid = c.credits.view(M)["unknown"][0]["line_id"]
    c.credits.link(M, OWNER, lid, "ORD-00710")
    c.credits.unlink(M, OWNER, lid)
    after = order(c, "ORD-00710")
    assert {k: after[k] for k in ("received_vnd", "open_exposure_vnd", "status")} == {k: before[k] for k in ("received_vnd", "open_exposure_vnd", "status")}
    assert c.credits.view(M)["unknown"][0]["line_id"] == lid
    assert code(c.credits.unlink, M, OWNER, lid) == "wrong_state"


def test_link_stays_once_the_order_has_work(c):
    c.approvals.draft(M, "ORD-00710", ACCT)
    put(c, GHN)
    lid = c.credits.view(M)["unknown"][0]["line_id"]
    c.credits.link(M, ACCT, lid, "ORD-00710")
    assert not c.credits.view(M)["linked"][0]["can_unlink"]
    assert code(c.credits.unlink, M, ACCT, lid) == "link_in_use"


def test_interest_other_amounts_and_early_money_get_no_suggestion(c):
    put(c, HEAD + "01/12/2026,743.510,,LAI TIEN GUI THANG 11,A1\n01/12/2026,743.511,,GHN COD,A2\n02/09/2026,743.510,,GHN COD,A3\n")
    v = c.credits.view(M)["unknown"]
    assert len(v) == 3 and not any(x["candidates"] for x in v)
    for x in v:
        assert code(c.credits.link, M, ACCT, x["line_id"], "ORD-00710") == "amount_mismatch"
    assert code(c.credits.link, M, ACCT, "IMP-none-1", "ORD-00710") == "not_found"


def test_one_order_is_not_paid_twice(c):
    put(c, GHN + "02/12/2026,743.510,,GHN COD LAN 2,FT-GHN-2\n")
    a, b = (x["line_id"] for x in c.credits.view(M)["unknown"])
    c.credits.link(M, ACCT, a, "ORD-00710")
    assert [x["candidates"] for x in c.credits.view(M)["unknown"]] == [[]]
    assert code(c.credits.link, M, ACCT, b, "ORD-00710") == "amount_mismatch"


# ------------------------------------------------------------------ khóa kỳ
def test_locked_period_cannot_change(c):
    p = c.period.lock(M, ACCT, "2026-09-30", dry_run=True)
    s = p["snapshot"]
    assert c.period.view(M)["locked_until"] is None and s["orders"] == s["matched"] + s["in_transit"] + s["open"] > 0
    assert c.period.lock(M, ACCT, "2026-09-30")["locked_until"] == "2026-09-30"
    before = {f["order_id"]: f for f in repo.findings(c.conn, M)}
    assert code(fee, c, effective_from="2026-09-15") == "period_locked"
    assert code(c.fees.run, M, OWNER, FIRST, LAST) == "period_locked"
    x = c.imports.preview(M, "bank", "sk.csv", (HEAD + "30/09/2026,418.460,,ORD-00047,B1\n01/10/2026,5.000,,khac,B2\n").encode())
    assert (x["rows_new"], x["rows_error"]) == (1, 1) and "đã khóa đến 30/09/2026" in x["problems"][0]["reason"] and x["problems"][0]["field"] is None
    assert {f["order_id"]: f for f in repo.findings(c.conn, M)} == before
    assert code(c.period.lock, M, OWNER, "2026-09-30") == "period_locked"
    assert c.period.lock(M, OWNER, "2026-10-31")["locked_until"] == "2026-10-31"  # khóa tiếp kỳ sau


def test_late_money_for_an_old_order_still_counts(c):
    c.period.lock(M, OWNER, "2026-09-30")
    assert order(c, "ORD-00047")["order_time"][:10] <= "2026-09-30"
    put(c, HEAD + "01/12/2026,418.460,,JNT ORD-00047,C1\n")
    assert order(c, "ORD-00047")["received_vnd"] == 418_460
    fee(c, effective_from="2026-10-01")
    assert c.fees.run(M, OWNER, "2026-10-01", LAST)["run_no"]


def test_lock_waits_for_fees_and_reruns(c):
    v = fee(c, ACCT, effective_from="2026-10-05")
    assert code(c.period.lock, M, OWNER, "2026-10-31") == "fee_waiting"
    assert c.period.lock(M, OWNER, "2026-10-04", dry_run=True)
    c.fees.confirm(M, OWNER)
    if v["affected_orders"]:
        assert code(c.period.lock, M, OWNER, "2026-11-30") == "rerun_needed"
        c.fees.run(M, OWNER, FIRST, LAST)
    c.period.lock(M, OWNER, "2026-11-30")
    assert code(c.fees.void, M, v["fee_version_id"], OWNER, "nham") == "period_locked"


def test_unlock_keeps_a_trace_and_setup_is_untouched(c):
    c.settings.complete_setup(M, OWNER)
    done = repo.shop_row(c.conn, "shop_setup", M)["completed_at"]
    assert code(c.period.unlock, M, OWNER, "x") == "wrong_state"
    c.period.lock(M, OWNER, "2026-09-30")
    c.fees.confirm(M, OWNER)
    assert c.period.view(M)["locked_until"] == "2026-09-30"  # xác nhận biểu phí không làm mất khóa
    c.period.unlock(M, OWNER, "Bổ sung sao kê")
    s = repo.shop_row(c.conn, "shop_setup", M)
    assert s["completed_at"] == done and s["locked_until"] is None
    e = [x for x in audit.events(c.conn, M, limit=50) if x["event_type"].startswith("PERIOD_")]
    assert {x["event_type"] for x in e[:2]} == {"PERIOD_LOCKED", "PERIOD_UNLOCKED"}
    assert code(c.period.lock, M, OWNER, "2027-01-01") == "date_range_invalid" and cal.CUTOFF_DATE.isoformat() == LAST


def test_link_in_a_locked_period_is_refused(c):
    put(c, GHN)
    lid = c.credits.view(M)["unknown"][0]["line_id"]
    c.period.lock(M, OWNER, LAST)
    assert code(c.credits.link, M, OWNER, lid, "ORD-00710") == "period_locked"


def test_rights(client, login):
    acct, own = login("u-018-acct"), login("u-018-owner")
    P = "/api/v1"
    assert client.get(f"{P}/credits", headers=acct).json() == {"unknown": [], "linked": []}
    assert client.post(f"{P}/period/unlock", headers=acct, json={"reason": "thu quyen"}).status_code == 403
    assert client.post(f"{P}/period/unlock", headers=own, json={"reason": "chua khoa"}).json()["code"] == "wrong_state"
    assert client.get(f"{P}/period", headers=own).json()["locked_until"] is None
