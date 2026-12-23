"""Đề xuất dịch vụ của VPBank: cần đồng ý, không làm phiền, shop trả lời thì bảng tư vấn đổi theo."""
import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from app import repository as repo
from app.api.main import C
from app.approvals.fsm import Actor

API, URL = "/api/v1", "/api/v1/rm/merchants/MCH-018/offers"
QR = dict(product="MerchantQR", message="Shop có muốn nghe tư vấn về mã QR không?")


@pytest.fixture
def shop(client, login):
    owner, rm = login("u-018-owner"), login("u-rm")
    client.post(f"{API}/consent", json=dict(purpose="RM_VIEW"), headers=owner)
    yield owner, rm
    client.post(f"{API}/demo/reset", headers=owner)


def _stage(client, rm):
    d = client.get(f"{API}/rm/merchants/MCH-018", headers=rm).json()
    return next(o for o in d["offers"] if o["product"] == "MerchantQR")


def test_offer_needs_consent_and_the_right_role(client, login):
    assert client.post(URL, json=QR, headers=login("u-rm")).json()["code"] == "consent_missing"
    assert client.post(URL, json=QR, headers=login("u-018-owner")).status_code == 403
    for u in ("u-rm", "u-018-acct", "u-018-appr2"):
        assert client.get(f"{API}/offers", headers=login(u)).status_code == 403


def test_owner_answers_and_the_board_follows(client, login, shop):
    owner, rm = shop
    o = client.post(URL, json=QR | dict(message="Gọi 0912345678 để nghe tư vấn mã QR nhé"), headers=rm).json()
    assert "0912345678" not in o["message"]
    assert (_stage(client, rm)["stage"], _stage(client, rm)["sent"]["status"]) == ("CONTACTED", "SENT")
    assert client.post(URL, json=QR, headers=rm).json()["code"] == "offer_pending"
    assert client.get(f"{API}/offers", headers=owner).json()["unread"] == 1
    assert client.get(f"{API}/offers", headers=login("u-015-owner")).json()["data"] == []
    assert client.post(f"{API}/offers/read", headers=owner).json()["unread"] == 0
    ans = f"{API}/offers/{o['offer_id']}/answer"
    assert client.post(ans, json=dict(answer="INTERESTED"), headers=login("u-015-owner")).status_code == 404
    assert client.post(ans, json=dict(answer="DECLINED"), headers=owner).json()["status"] == "DECLINED"
    assert client.post(ans, json=dict(answer="INTERESTED"), headers=owner).status_code == 409
    assert _stage(client, rm)["stage"] == "DECLINED"
    assert client.post(URL, json=QR, headers=rm).json()["code"] == "offer_declined"
    log = client.get(f"{API}/audit", headers=owner).json()["data"]
    assert {"OFFER_SENT", "OFFER_ANSWERED"} <= {e["event_type"] for e in log} and QR["message"] not in json.dumps(log, ensure_ascii=False)


def test_same_key_sends_once(client, shop):
    owner, rm = shop
    h = rm | {"Idempotency-Key": "gui-mot-lan-thoi"}
    assert client.post(URL, json=QR, headers=h).json()["offer_id"] == client.post(URL, json=QR, headers=h).json()["offer_id"]
    assert len(client.get(f"{API}/offers", headers=owner).json()["data"]) == 1


def test_limits(client, shop):
    owner, rm = shop
    assert client.post(URL, json=QR | dict(product="Loan"), headers=rm).status_code == 404
    assert client.post(URL, json=QR | dict(message="   ngắn     "), headers=rm).status_code == 422
    old = (datetime.fromisoformat(C().bank.move("MCH-018", Actor("u-rm", "rm"), "MerchantQR", "NEW")["updated_at"])
           - timedelta(days=31)).isoformat()
    row = lambda i, **k: repo.save_shop(C().conn, "service_offers", dict(
        offer_id=f"OFR-{i}", merchant_id="MCH-018", product="MerchantQR", message="x", status="DECLINED", sent_by="u-rm", sent_by_name="T",
        sent_at=old, answered_by="u-018-owner", answered_at=old) | k)
    row(1)
    C().offers._check("MCH-018", "MerchantQR")  # từ chối đã quá 30 ngày
    today = datetime.fromisoformat(old) + timedelta(days=31)
    for i in (2, 3, 4):
        row(i, product="EcomPay", sent_at=today.isoformat())
    assert client.post(URL, json=QR, headers=rm).json()["code"] == "offer_limit"


def test_database_allows_one_open_offer_per_service():
    conn = sqlite3.connect(":memory:")
    repo.init(conn)
    add = lambda i, st: conn.execute("INSERT INTO service_offers VALUES (?, 'M', 'EcomPay', 'x', ?, 'u', 't', NULL, ?, '{}')", (i, st, "t" if st == "DECLINED" else None))
    add("a", "DECLINED"), add("b", "SENT")
    with pytest.raises(sqlite3.IntegrityError):
        add("c", "READ")
