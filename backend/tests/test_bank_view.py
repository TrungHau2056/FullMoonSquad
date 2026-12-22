"""Màn cán bộ VPBank: đúng quyền, đúng số, gợi ý có lý do."""
import csv
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from app import db, repository as repo
from app.adapters.official import load_official
from app.approvals import consent
from app.ingest.pii import init_vault
from app.rules import calendar as cal
from app.services.bank_view import _inflow, _moment, _offers, _revenue, _status

API = "/api/v1"
DATASET = Path(__file__).resolve().parents[2] / "dataset" / "ai-merchant-revenue-assurance"


@pytest.fixture
def shared(client, login):
    owner, rm = login("u-018-owner"), login("u-rm")
    c = client.post(f"{API}/consent", json=dict(purpose="RM_VIEW"), headers=owner).json()
    yield owner, rm
    client.post(f"{API}/consent/{c['consent_id']}/revoke", headers=owner)
    client.post(f"{API}/demo/reset", headers=owner)


def _row(client, rm, mid="MCH-018"):
    return next(r for r in client.get(f"{API}/rm/portfolio", headers=rm).json()["data"] if r["merchant_id"] == mid)


def test_no_number_without_consent(client, login):
    rm, p = login("u-rm"), client.get(f"{API}/rm/portfolio", headers=login("u-rm")).json()
    assert set(_row(client, rm)) == {"merchant_id", "trade_name", "business_type", "shared"}
    assert p["shared"] == 0 and p["inflow_vnd"] == 0
    r = client.get(f"{API}/rm/merchants/MCH-018", headers=rm)
    assert r.status_code == 403 and r.json()["code"] == "consent_missing"
    assert client.put(f"{API}/rm/merchants/MCH-018/leads/MerchantQR", json=dict(stage="CONTACTED"), headers=rm).status_code == 403


def test_only_bank_staff(client, login):
    for u in ("u-018-owner", "u-018-acct"):
        assert client.get(f"{API}/rm/portfolio", headers=login(u)).status_code == 403
        assert client.get(f"{API}/rm/merchants/MCH-018", headers=login(u)).status_code == 403


def test_advice_consent_does_not_open_financing(client, shared):
    owner, rm = shared
    d = client.get(f"{API}/rm/merchants/MCH-018", headers=rm)
    assert d.json()["financing"] == {"consent": False} and "ORD-" not in d.text
    c = client.post(f"{API}/consent", json=dict(purpose="FINANCING"), headers=owner).json()
    assert client.get(f"{API}/rm/merchants/MCH-018", headers=rm).json()["financing"]["verified_received_vnd"] > 0
    client.post(f"{API}/consent/{c['consent_id']}/revoke", headers=owner)


def test_lead_moves_the_shop_and_the_owner_sees_it(client, shared):
    owner, rm = shared
    assert _row(client, rm)["moment"] == "now"
    url = f"{API}/rm/merchants/MCH-018/leads/MerchantQR"
    assert client.put(url, json=dict(stage="SOLD"), headers=rm).status_code == 422
    assert client.put(url.replace("MerchantQR", "Loan"), json=dict(stage="PILOT"), headers=rm).status_code == 404
    assert client.put(url, json=dict(stage="CONTACTED"), headers=rm).json()["stage"] == "CONTACTED"
    assert _row(client, rm)["moment"] == "doing"
    log = client.get(f"{API}/audit", headers=owner).json()["data"]
    assert log[0]["event_type"] == "BANK_LEAD_MOVED" and log[0]["actor"] == "u-rm"


def test_bank_staff_never_get_fee_rates(client, shared):
    _, rm = shared
    h = rm | {"X-Merchant-Id": "MCH-018"}
    for r in (client.get(f"{API}/overview", headers=h), client.post(f"{API}/reconcile/merchant", json={}, headers=h)):
        assert r.status_code == 200 and "fee" not in r.text and "recommendation" not in r.json()
    assert client.post(f"{API}/channels/recommend", json={}, headers=h).status_code == 403


def test_revenue_skips_cancelled_orders_and_compares_equal_periods():
    f = lambda day, v, st="DELIVERED": dict(order_time=f"{day}T09:00:00+07:00", gmv_vnd=v, order_status=st)
    end = cal.CUTOFF_DATE
    day = lambda n: (end - timedelta(days=n)).isoformat()
    r = _revenue([f(day(0), 100), f(day(29), 40), f(day(30), 150), f(day(59), 50), f(day(60), 999), f(day(1), 999, "CANCELLED"), f(day(1), 999, "RETURNED")])
    assert r == dict(last_vnd=140, prev_vnd=200, last_orders=2, prev_orders=2, change_pct=-30)
    assert _status([], r) == ["down"] and _status([dict(now=True)], r) == ["stuck", "down"]
    assert _status([], _revenue([f(day(0), 100)])) == ["ok"]  # chưa có kỳ trước thì không kết luận


def test_moment_ignores_offers_already_closed():
    o = dict(stage="NEW", now=True)
    assert _moment([o]) == "now" and _moment([o | dict(stage="DECLINED")]) == "watch" == _moment([o | dict(stage="ACTIVE")])
    assert _moment([o, o | dict(stage="PILOT")]) == "doing"


def test_sample_consent_only_in_demo_and_only_for_advice(monkeypatch):
    conn = sqlite3.connect(":memory:")
    repo.init(conn)
    assert consent.is_sample(consent.active(conn, "MCH-030", "RM_VIEW"))
    assert consent.active(conn, "MCH-030", "FINANCING") is None is consent.active(conn, "MCH-018", "RM_VIEW")
    monkeypatch.setattr(consent.config, "DEMO_MODE", False)
    assert consent.active(conn, "MCH-030", "RM_VIEW") is None and consent.active_shops(conn, "RM_VIEW") == {}
    conn.close()


@pytest.mark.skipif(not (DATASET / "data" / "bank_statement.csv").exists(), reason="không có dataset BTC")
def test_inflow_matches_the_statement_file(tmp_path):
    """Đáp án đọc thẳng từ file sao kê: các dòng PAYOUT, gồm cả đợt đối tác thu lại tiền."""
    with open(DATASET / "data" / "bank_statement.csv", encoding="utf-8-sig") as fh:
        want = sum(int(r["amount_vnd"]) for r in csv.DictReader(fh) if r["description"].startswith("PAYOUT"))
    conn, vault = db.connect(tmp_path / "a.db"), init_vault(tmp_path / "v.db")
    load_official(DATASET, conn, vault)
    ids = [r[0] for r in conn.execute("SELECT merchant_id FROM merchants")]
    assert sum(sum(_inflow(db.MerchantScope(conn, m), {}).values()) for m in ids) == want == 1_158_760_039
    conn.close(), vault.close()


def _finding(**kw):
    return dict(channel="WEB", method="COD", provider="JNT", is_exception=1, root_cause_code="COD_NOT_REMITTED", open_exposure_vnd=418_460,
                days_overdue=79, order_time="2026-09-02T10:00:00+07:00", received_vnd=0) | kw


def test_offer_needs_a_problem_the_service_can_help_with():
    flow = dict(gateway=5_000_000, qr=0, market=0, carrier=3_000_000)
    cod, account = _offers([_finding()], flow, "TPBank")
    assert cod["product"] == "MerchantQR" and cod["now"] and cod["stuck_vnd"] == 400_000  # 5% của 8 triệu; số tiền đã làm tròn
    assert account["product"] == "ACCOUNT" and not account["now"] and not account["reasons"]
    small = _offers([_finding()], flow | dict(gateway=50_000_000), "VPBank")
    assert len(small) == 1 and not small[0]["now"] and small[0]["reasons"]  # đã ở VPBank thì không mời đổi tài khoản
    book = _offers([_finding(root_cause_code="FEE_NOT_ACCRUED")], flow, "VPBank")[0]
    assert not book["reasons"] and not book["now"]  # sai sổ không phải lý do để chào dịch vụ
