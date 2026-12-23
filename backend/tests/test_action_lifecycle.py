"""Vòng đời hành động theo Sequence Diagram V1, sơ đồ 3–5, và quy ước HTTP của API v1.

Mỗi test dùng đơn riêng: ORD-F1818 (MCH-018), ORD-F1501 (MCH-015), ORD-F1107 (MCH-011).
"""
import uuid


def _draft(client, h, order_id, **body):
    r = client.post(f"/api/v1/findings/{order_id}/draft", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["action"]


def _decide(client, h, aid, uid, decision="approve", comment=""):
    return client.post(f"/api/v1/actions/{aid}/approve", headers=h,
                       json={"approver_id": uid, "decision": decision, "comment": comment})


def _outcome(client, h, aid, **body):
    return client.post(f"/api/v1/actions/{aid}/outcome", json=body, headers=h)


def _receipt(client, h, order_id, kind, amount):
    r = client.post("/api/v1/demo/receipts", json={"order_id": order_id, "kind": kind, "amount_vnd": amount}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["changed"]


def test_claim_tracked_until_full_bank_credit_then_receipt_entries(client, login):
    acct, owner = login("u-018-acct"), login("u-018-owner")
    a = _draft(client, acct, "ORD-F1818")
    aid = a["action_id"]
    assert a["action_type"] == "PROVIDER_REQUEST" and a["amount_vnd"] == 247500
    assert _decide(client, acct, aid, "u-018-acct").json()["status"] == "APPROVED"
    r = _outcome(client, acct, aid, kind="executed")
    assert r.status_code == 422 and r.json()["code"] == "reference_required"
    r = _outcome(client, acct, aid, kind="executed", external_ref="ZLP-TICKET-55", note="Đã gửi yêu cầu chi")
    assert r.json()["action"]["status"] == "COMPLETED_EXTERNALLY"
    # Phản hồi của đối tác không tự đóng ca: phải thấy tiền trong ngân hàng.
    r = _outcome(client, acct, aid, kind="partner_reply", reply="accepted", note="Đối tác hẹn chi tuần sau")
    assert r.json()["action"]["status"] == "COMPLETED_EXTERNALLY"
    changed = _receipt(client, acct, "ORD-F1818", "bank_credit", 100000)
    assert {"action_id": aid, "before": "COMPLETED_EXTERNALLY", "after": "PARTLY_RECOVERED",
            "recovered_vnd": 100000} in changed
    _receipt(client, acct, "ORD-F1818", "bank_credit", 40000)  # thu một phần lần hai, trạng thái không đổi
    changed = _receipt(client, acct, "ORD-F1818", "bank_credit", 107500)
    assert any(c["action_id"] == aid and c["after"] == "CLOSED" for c in changed)
    # Mỗi lần tiền về, hệ thống soạn bút toán Nợ 112 / Có 131, cần 2 người duyệt.
    acts = [x for x in client.get("/api/v1/actions", headers=owner, params={"limit": 200}).json()["data"]
            if x["order_id"] == "ORD-F1818" and x["action_type"] == "RECEIPT_ENTRY"]
    assert sorted(x["amount_vnd"] for x in acts) == [40000, 100000, 107500]
    # Nhật ký ghi đúng số vừa về từng lần, không phải số của cả yêu cầu.
    log = client.get("/api/v1/audit", headers=owner, params={"limit": 200}).json()["data"]
    seen = sorted((e["seq"], e["payload"]["newly_vnd"], e["payload"]["recovered_vnd"], e["payload"]["after"]) for e in log
                  if e["subject_id"] == aid and e["payload"].get("event") == "evidence_found")
    assert [x[1:] for x in seen] == [(100000, 100000, "PARTLY_RECOVERED"), (40000, 140000, "PARTLY_RECOVERED"), (107500, 247500, "CLOSED")]
    e = acts[0]
    assert e["maker"] == "system:rule-engine" and e["required_approvals"] == 2 and e["receipt_for"] == aid
    assert {(j["account_code"], j["debit_vnd"], j["credit_vnd"]) for j in e["journal_lines"]} == \
           {("112", e["amount_vnd"], 0), ("131", 0, e["amount_vnd"])}
    for x in acts:  # cả hai bút toán đều duyệt được, không bị coi là trùng
        assert _decide(client, acct, x["action_id"], "u-018-acct").json()["status"] == "REVIEWED"
        assert _decide(client, owner, x["action_id"], "u-018-owner").json()["status"] == "APPROVED"


def test_request_info_then_partial_recovery_and_two_person_write_off(client, login):
    acct, owner, appr2 = login("u-015-acct"), login("u-015-owner"), login("u-015-appr2")
    first = dict(single_approver_limit_vnd=1_000_000, approval_order="accountant_first")
    assert client.put("/api/v1/settings/approval", headers=owner, json=first).status_code == 200
    a = _draft(client, acct, "ORD-F1501")
    aid = a["action_id"]
    assert a["amount_vnd"] == 430000  # FALSE_PAYMENT_SUCCESS: số khách phải trả (SAMPLE-18 của BTC)
    r = _decide(client, owner, aid, "u-015-owner", "request_info")
    assert r.status_code == 422 and r.json()["code"] == "reason_required"
    r = _decide(client, owner, aid, "u-015-owner", "request_info", "Cần thêm ảnh biên nhận POS")
    assert r.json()["status"] == "PROPOSED" and r.json()["approval_1"] is None and len(r.json()["info_requests"]) == 1
    assert _decide(client, acct, aid, "u-015-acct").json()["status"] == "APPROVED"
    _outcome(client, acct, aid, kind="executed", external_ref="POS-CASE-9")
    r = _outcome(client, acct, aid, kind="write_off", note="")
    assert r.status_code == 422 and r.json()["code"] == "reason_required"  # xóa nợ phải có lý do
    _receipt(client, acct, "ORD-F1501", "bank_credit", 24840)
    r = _outcome(client, acct, aid, kind="write_off", note="Cổng từ chối, khách đã rời đi")
    assert r.status_code == 200, r.text
    w = r.json()["write_off"]
    assert w["action_type"] == "WRITE_OFF" and w["amount_vnd"] == 430000 - 24840 and w["required_approvals"] == 2
    assert w["maker"] == "u-015-acct" and w["write_off_for"] == aid
    assert _decide(client, owner, w["action_id"], "u-015-owner").json()["code"] == "role_forbidden"  # kế toán ký trước
    assert _decide(client, acct, w["action_id"], "u-015-acct").json()["status"] == "REVIEWED"
    for h, uid in ((acct, "u-015-acct"), (appr2, "u-015-appr2")):  # lượt 2 chỉ chủ shop
        assert _decide(client, h, w["action_id"], uid).json()["code"] == "role_forbidden"
    r = _decide(client, owner, w["action_id"], "u-015-owner", "request_info", "Cần thư từ chối của cổng")
    assert r.json()["status"] == "PROPOSED" and r.json()["approval_1"] is None
    assert _decide(client, acct, w["action_id"], "u-015-acct").json()["status"] == "REVIEWED"
    assert _decide(client, owner, w["action_id"], "u-015-owner").json()["status"] == "CLOSED"
    parent = client.get(f"/api/v1/actions/{aid}", headers=owner).json()
    assert parent["status"] == "CLOSED" and parent["written_off_vnd"] == 405160 and parent["recovered_vnd"] == 24840
    client.put("/api/v1/settings/approval", headers=owner, json=first | dict(approval_order="any"))


def test_recheck_cancels_when_money_already_arrived(client, login):
    acct, owner = login("u-011-acct"), login("u-011-owner")
    a = _draft(client, acct, "ORD-F1107")
    r = client.post("/api/v1/findings/ORD-F1107/draft", json={}, headers=acct)
    assert r.status_code == 409 and r.json()["code"] == "duplicate_action"
    _receipt(client, acct, "ORD-F1107", "bank_credit", a["amount_vnd"])
    r = _decide(client, acct, a["action_id"], "u-011-acct")
    assert r.json()["status"] == "CANCELLED" and r.json()["cancel_reason"]["code"] == "money_arrived"


# ------------------------------------------------------------------ quy ước HTTP
def test_problem_details_and_request_id(client, login):
    r = client.get("/api/v1/findings/ORD-99999", headers=login("u-018-owner") | {"X-Request-ID": "req-abc.123"})
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/problem+json")
    d = r.json()
    assert d["type"] == "urn:fullmoonsquad:problem:not_found" and d["status"] == 404 and d["code"] == "not_found"
    assert d["instance"] == "/api/v1/findings/ORD-99999" and d["title"] and d["detail"]
    assert d["request_id"] == "req-abc.123" == r.headers["x-request-id"]
    r = client.get("/api/v1/system", headers={"X-Request-ID": "bad id with spaces"})
    assert r.headers["x-request-id"] != "bad id with spaces" and len(r.headers["x-request-id"]) == 32
    r = client.get("/api/v1/findings")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer" and r.json()["code"] == "unauthenticated"


def test_idempotency_key_replays_and_rejects_reuse(client, login):
    owner = login("u-018-owner")
    key = uuid.uuid4().hex
    body = {"purpose": "RM_VIEW", "days": 30}
    first = client.post("/api/v1/consent", json=body, headers=owner | {"Idempotency-Key": key})
    again = client.post("/api/v1/consent", json=body, headers=owner | {"Idempotency-Key": key})
    assert first.status_code == again.status_code == 201
    assert again.headers.get("idempotent-replayed") == "true" and again.json() == first.json()
    assert first.json()["status"] == "AUTHORISED"
    r = client.post("/api/v1/consent", json=body | {"days": 31}, headers=owner | {"Idempotency-Key": key})
    assert r.status_code == 422 and r.json()["code"] == "idempotency_key_reused"
    r = client.post("/api/v1/consent", json=body, headers=owner | {"x-test-no-idempotency-key": "1"})
    assert r.status_code == 400 and r.json()["code"] == "idempotency_key_required"
    assert client.post(f"/api/v1/consent/{first.json()['consent_id']}/revoke", headers=owner).json()["status"] == "REVOKED"


def test_cursor_pagination_walks_every_finding_once(client, login):
    h = login("u-018-owner")
    full = client.get("/api/v1/findings", headers=h, params={"limit": 200}).json()
    assert full["next_cursor"] is None
    seen, cursor = [], None
    while True:
        page = client.get("/api/v1/findings", headers=h, params={"limit": 7} | ({"cursor": cursor} if cursor else {})).json()
        seen += [x["order_id"] for x in page["data"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == [x["order_id"] for x in full["data"]] and len(seen) == len(set(seen))
    assert client.get("/api/v1/findings", headers=h, params={"cursor": "%%%"}).json()["code"] == "cursor_invalid"
    waits = client.get("/api/v1/findings", headers=h, params={"status": "WAIT", "limit": 200}).json()["data"]
    assert waits and all(x["status"] == "WAIT" for x in waits)
