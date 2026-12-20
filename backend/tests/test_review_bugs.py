"""Lỗi tìm thấy khi soát backend ngày 20/12/2026: quyền xem, dữ liệu gửi sai, câu trả lời bịa số."""
import base64
import json

import pytest

from app.chat.checks import Facts, check

API = "/api/v1"
enc = lambda x: base64.urlsafe_b64encode(json.dumps(x).encode()).decode().rstrip("=")  # noqa: E731


def test_revoking_consent_covers_every_open_grant(client, login):
    owner, rm = login("u-015-owner"), login("u-rm") | {"X-Merchant-Id": "MCH-015"}
    ids = [client.post(f"{API}/consent", json=dict(purpose="RM_VIEW", scope="x"), headers=owner).json()["consent_id"] for _ in range(2)]
    assert client.get(f"{API}/overview", headers=rm).status_code == 200
    r = client.get(f"{API}/overview?provider=JNT", headers=rm)  # lọc hẹp dần thì ra số của từng đơn
    assert (r.status_code, r.json()["code"]) == (403, "aggregate_only")
    assert client.post(f"{API}/consent/{ids[1]}/revoke", headers=owner).status_code == 200
    assert client.get(f"{API}/overview", headers=rm).status_code == 403


def test_second_approver_sees_no_shop_totals(client, login):
    r = client.post(f"{API}/reconcile/merchant", json={}, headers=login("u-018-appr2")).json()
    assert r["summary"]["orders"] == len(r["queue"]) == sum(r["status_counts"].values())
    assert "channels" not in r and "recommendation" not in r


def test_agent_cannot_change_a_shop_through_demo_routes(client, login):
    h = login("svc-agent") | {"X-Merchant-Id": "MCH-018"}
    assert client.post(f"{API}/demo/reset", headers=h).status_code == 403
    assert client.post(f"{API}/demo/receipts", json=dict(order_id="ORD-00047", kind="bank_credit", amount_vnd=1), headers=h).status_code == 403


@pytest.mark.parametrize("path, key", [("findings", 5), ("findings", None), ("findings", ["a"]), ("runs", 5), ("actions", None), ("audit", [-10**30])])
def test_bad_cursor_is_a_400(client, login, path, key):
    assert client.get(f"{API}/{path}", params=dict(cursor=enc(key)), headers=login("u-018-owner")).status_code == 400


def test_nul_character_is_refused(client, login):
    h = login("u-018-owner")
    assert client.post(f"{API}/consent", json=dict(purpose="RM_VIEW", scope="a\x00b"), headers=h).status_code == 422
    assert client.get(f"{API}/audit?subject=%00", headers=h).status_code == 422


def test_phone_number_in_a_field_name_is_not_logged(client, login):
    h = login("u-018-owner")
    r = client.post(f"{API}/sources/bank/uploads", json=dict(filename="a.csv", content_base64="YQ==", fixes={"0912345678": "x"}), headers=h)
    assert r.status_code == 422 and "0912345678" not in r.text
    assert "0912345678" not in client.get(f"{API}/audit", headers=h).text


@pytest.mark.parametrize("text", ["Còn 9999 ₫.", "Phí 500 đồng.", "Từ 418.460-999.999 ₫.", "Lệch -999.999 ₫.", "Tổng 1 000 000 ₫."])
def test_invented_amounts_are_caught(text):
    facts = Facts()
    facts.add(dict(open_exposure_vnd=418460))
    assert [e["check"] for e in check(text, facts, {}, None, [], set())] == ["amounts"]
    assert not check("Còn thiếu 418.460 ₫.", facts, {}, None, [], set())
