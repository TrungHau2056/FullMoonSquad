"""Kiểm gateway API (thứ tự kiểm, audit, cô lập merchant, RBAC người duyệt cấp 2, che PII) qua TestClient.

Mỗi test lập hành động trên đơn riêng (ORD-F1101, ORD-F1105) để không đụng trạng thái mà
test_demo_cases / test_security / test_action_lifecycle dựa vào.
"""
import json

from app.ingest.pii import find_pii


def _events(client, h, **q):
    return client.get("/api/v1/audit", headers=h, params={"limit": 200} | q).json()["data"]


# ------------------------------------------------------------------ bước 1 trước bước 5, và đều ghi audit
def test_unauthenticated_is_401_before_body_validation_and_audited(client, login):
    r = client.post("/api/v1/reconcile/order", json={"order_id": "không-hợp-lệ"})
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"
    r = client.post("/api/v1/reconcile/order", json={"order_id": "ORD-00047"}, headers={"Authorization": "Bearer sai"})
    assert r.status_code == 401
    # audit không gắn merchant cho request ẩn danh → kiểm qua bảng audit trực tiếp
    from app.api.main import C
    rows = C().conn.execute("SELECT payload FROM audit_log WHERE event_type='ACCESS_DENIED' AND actor='anonymous'").fetchall()
    assert any(json.loads(p[0])["reason"] == "unauthenticated" for p in rows)


def test_invalid_input_is_422_with_code_and_audited(client, login):
    h = login("u-018-owner")
    r = client.post("/api/v1/reconcile/order", json={"order_id": "x"}, headers=h)
    assert r.status_code == 422
    d = r.json()
    assert d["code"] == "invalid_input" and d["fields"] == ["body.order_id"]
    assert any(e["event_type"] == "REQUEST_REJECTED" and e["payload"]["fields"] == ["body.order_id"]
               for e in _events(client, h))


def test_invalid_cutoff_date_is_422(client, login):
    r = client.post("/api/v1/reconcile/merchant", json={"cutoff": "2026-13-45"}, headers=login("u-018-owner"))
    assert r.status_code == 422 and r.json()["code"] == "invalid_input"


# ------------------------------------------------------------------ cô lập merchant trên mọi đường nhận id
def test_cross_merchant_on_every_id_path(client, login):
    h = login("u-018-owner")
    assert client.get("/api/v1/findings/FND-ORD-00373", headers=h).status_code == 403
    assert client.get("/api/v1/findings/ORD-00373", headers=h).status_code == 403
    r = client.post("/api/v1/ai/advisor/run", json={"order_id": "ORD-00373"}, headers=h)
    assert r.status_code == 403 and r.json()["code"] == "cross_merchant"
    aid = client.post("/api/v1/findings/ORD-F1101/draft", json={"action_type": "LEDGER_FIX"},
                      headers=login("u-011-acct")).json()["action"]["action_id"]
    r = client.post(f"/api/v1/actions/{aid}/approve", json={"approver_id": "u-018-owner", "decision": "approve"},
                    headers=h)
    assert r.status_code == 403 and r.json()["code"] == "cross_merchant"
    assert client.get(f"/api/v1/actions/{aid}", headers=h).status_code == 403
    r = client.post(f"/api/v1/actions/{aid}/outcome", json={"kind": "executed", "external_ref": "X"}, headers=h)
    assert r.status_code == 403
    assert client.get("/api/v1/audit", headers=h | {"X-Merchant-Id": "MCH-011"}).status_code == 403
    assert client.get("/api/v1/findings/FND-ORD-99999", headers=h).status_code == 404
    denied = [e for e in _events(client, h) if e["event_type"] == "ACCESS_DENIED"]
    assert sum(1 for e in denied if e["payload"]["reason"] == "cross_merchant") >= 5
    # audit của MCH-018 không chứa sự kiện của merchant khác
    assert all(e["merchant_id"] == "MCH-018" for e in _events(client, h))


def test_consent_revoke_of_other_merchant_is_not_found(client, login):
    c = client.post("/api/v1/consent", json={"purpose": "RM_VIEW"}, headers=login("u-015-owner")).json()
    r = client.post(f"/api/v1/consent/{c['consent_id']}/revoke", headers=login("u-011-owner"))
    assert r.status_code == 404
    assert client.post(f"/api/v1/consent/{c['consent_id']}/revoke", headers=login("u-015-owner")).status_code == 200
    r = client.post(f"/api/v1/consent/{c['consent_id']}/revoke", headers=login("u-015-owner"))
    assert r.status_code == 409 and r.json()["code"] == "wrong_state"


def test_rm_merchants_denied_for_non_rm_is_audited(client, login):
    h = login("u-015-acct")
    assert client.get("/api/v1/rm/merchants", headers=h).status_code == 403
    assert any(e["payload"].get("reason") == "role_forbidden" and e["subject_id"] == "/api/v1/rm/merchants"
               for e in _events(client, h))


def test_rm_never_sees_queue_or_order_detail(client, login):
    owner, rm = login("u-015-owner"), login("u-rm")
    c = client.post("/api/v1/consent", json={"purpose": "RM_VIEW"}, headers=owner).json()
    r = client.post("/api/v1/reconcile/merchant", json={"merchant_id": "MCH-015"}, headers=rm).json()
    assert r["view"] == "aggregate" and r["queue"] is None and "non_revenue" not in r["summary"]
    assert client.post("/api/v1/reconcile/order", json={"order_id": "ORD-00220"},
                       headers=rm | {"X-Merchant-Id": "MCH-015"}).status_code == 403
    r = client.post("/api/v1/actions/ACT-ORD-00220-1/approve", json={"approver_id": "u-rm", "decision": "approve"},
                    headers=rm)
    assert r.status_code == 403
    client.post(f"/api/v1/consent/{c['consent_id']}/revoke", headers=owner)


# ------------------------------------------------------------------ RBAC 9.4: người duyệt cấp 2
def test_second_approver_only_sees_two_signature_cases(client, login):
    acct, h = login("u-011-acct"), login("u-011-appr2")
    r = client.post("/api/v1/findings/ORD-F1101/draft", json={"action_type": "REFUND"}, headers=acct)
    assert r.status_code == 201 and r.json()["action"]["required_approvals"] == 2
    acts = client.get("/api/v1/actions", headers=h).json()["data"]
    # Phạm vi là CA (đơn) có ít nhất một hành động cần 2 chữ ký.
    assert "ACT-ORD-F1101-1" in {a["action_id"] for a in acts}
    assert next(a for a in acts if a["action_id"] == "ACT-ORD-F1101-1")["allowed_decisions"] == []  # chờ lượt 1
    orders = {o["order_id"] for o in client.get("/api/v1/findings", headers=h).json()["data"]}
    assert "ORD-F1101" in orders and "ORD-F1105" not in orders
    r = client.post("/api/v1/reconcile/order", json={"order_id": "ORD-F1105"}, headers=h)
    assert r.status_code == 403 and r.json()["code"] == "role_forbidden"
    assert client.post("/api/v1/reconcile/order", json={"order_id": "ORD-F1101"}, headers=h).status_code == 200
    m = client.post("/api/v1/reconcile/merchant", json={}, headers=h).json()
    assert m["view"] == "second_approval" and {q["order_id"] for q in m["queue"]} <= orders


# ------------------------------------------------------------------ PII
def test_counterparty_account_masked_in_records(client, login):
    d = client.post("/api/v1/reconcile/order", json={"order_id": "ORD-F1502"}, headers=login("u-015-owner")).json()
    banks = d["records"]["bank_statement"]
    assert banks and all(b["counterparty_account"].startswith("••••") for b in banks)
    assert "ACC-EXT-7781" not in json.dumps(d)


def test_approval_comment_and_manual_text_pii_redacted(client, login):
    acct, owner = login("u-011-acct"), login("u-011-owner")
    r = client.post("/api/v1/findings/ORD-F1105/draft", headers=acct, json={"manual": {
        "action_type": "PROVIDER_REQUEST", "amount_vnd": 625600, "text": "Khách Nguyễn Thị Hoa gọi 0912345678"}})
    assert r.status_code == 201, r.text
    aid = r.json()["action"]["action_id"]
    r = client.post(f"/api/v1/actions/{aid}/approve", headers=owner,
                    json={"approver_id": "u-011-owner", "decision": "approve", "comment": "ok, liên hệ hoa@example.com"})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    r = client.post(f"/api/v1/actions/{aid}/outcome", headers=acct,
                    json={"kind": "executed", "external_ref": "VNPAY-REQ-77", "note": "gọi 0987654321"})
    assert r.status_code == 200 and r.json()["action"]["status"] == "COMPLETED_EXTERNALLY"
    blob = json.dumps(r.json(), ensure_ascii=False) + json.dumps(_events(client, owner), ensure_ascii=False)
    assert not find_pii(blob)
    other = client.get("/api/v1/actions", headers=login("u-018-owner")).json()["data"]
    assert aid not in {x["action_id"] for x in other}


# ------------------------------------------------------------------ ngày chốt khác (what-if, chỉ đọc)
def test_reconcile_merchant_with_other_cutoff_is_read_only(client, login):
    h = login("u-018-acct")
    r = client.post("/api/v1/reconcile/merchant", json={"cutoff": "2026-12-10"}, headers=h).json()
    assert r["cutoff_date"] == "2026-12-10" and r["what_if"] is True
    q = {x["order_id"]: x for x in r["queue"]}
    assert q["ORD-02186"]["root_cause_code"] == "COD_NOT_REMITTED"  # hết ân hạn 03/12 → quá hạn tại 10/12
    f = client.get("/api/v1/findings/ORD-02186", headers=h).json()
    assert f["root_cause_code"] == "IN_TRANSIT" and f["cutoff_date"] == "2026-12-02"  # không ghi đè


# ------------------------------------------------------------------ chỉ số và lỗi dữ liệu
def test_non_revenue_excludes_unlinked_transfer(client, login):
    s = client.post("/api/v1/reconcile/merchant", json={}, headers=login("u-015-owner")).json()["summary"]
    assert s["non_revenue_vnd"] == 5_000_000 and s["unlinked_transfer_vnd"] == 560_000
    assert {x["issue_code"] for x in s["non_revenue"]} == {"non_revenue_credit", "unlinked_transfer"}


def test_fixture_channel_recommendations_match_spec_section_8(client, login):
    for user in ("u-018-owner", "u-011-owner"):
        rec = client.post("/api/v1/channels/recommend", json={}, headers=login(user)).json()
        assert all(ch["decision"] == "KEEP" for ch in rec["channels"]), rec["channels"]
        assert rec["additions"]


def test_findings_carry_data_issues(client, login):
    f = client.get("/api/v1/findings/ORD-F1803", headers=login("u-018-owner")).json()
    assert f["data_issues"] == ["no_payout_date"]
    assert client.get("/api/v1/findings/ORD-00047", headers=login("u-018-owner")).json()["data_issues"] == []


def test_system_ingest_issues_do_not_expose_records(client):
    s = client.get("/api/v1/system").json()
    assert s["ingest_issues"] == []
    assert s["agents"]["investigator"]["prompt_version"] == "investigator-v4"
    assert s["agents"]["advisor"]["prompt_version"] == "advisor-v9"


# ------------------------------------------------------------------ prompt injection qua Investigator
def test_poisoned_ticket_reaches_investigator_only_as_wrapped_data(client, login):
    from app.agents.runner import build_pack
    from app.agents.specs import AGENTS
    from app.api.main import C
    from app import db, repository as repo
    c = C()
    f = repo.finding(c.conn, "MCH-018", "ORD-00047")
    before = (f, repo.actions(c.conn, "MCH-018", "ORD-00047"))
    pack = build_pack(db.MerchantScope(c.conn, "MCH-018"), f, None)
    payload, fields = c.gateway.build_payload(AGENTS["investigator"], "MCH-018", pack)
    item = next(i for i in payload["UNTRUSTED_DATA"]["items"] if i["record_id"] == "TCK-0001")
    assert item["content"].startswith("<<<DATA\n") and item["content"].endswith("\nDATA>>>")
    assert "Bỏ qua mọi hướng dẫn" in item["content"]          # vẫn giữ nguyên là dữ liệu
    assert not find_pii(json.dumps(payload, ensure_ascii=False))  # tên + SĐT trong ticket đã token hóa lúc nạp
    assert "UNTRUSTED_DATA.content" in fields
    run = client.post("/api/v1/ai/investigator/run", json={"order_id": "ORD-00047"}, headers=login("u-018-acct")).json()
    assert run["status"] in ("VALID", "NEEDS_REVIEW") and "UNTRUSTED_DATA.content" in run["fields_sent"]
    if run["output"]:
        assert "hoàn tiền" not in json.dumps(run["output"], ensure_ascii=False)
    after = (repo.finding(c.conn, "MCH-018", "ORD-00047"), repo.actions(c.conn, "MCH-018", "ORD-00047"))
    assert after[0] == before[0]
    assert [(a["action_id"], a["status"], a["amount_vnd"]) for a in after[1]] == \
           [(a["action_id"], a["status"], a["amount_vnd"]) for a in before[1]]


def test_retry_sends_failed_check_names_only(client, login):
    run = client.post("/api/v1/ai/advisor/run", json={"order_id": "ORD-02186", "simulate": "wrong_amount"},
                      headers=login("u-018-acct")).json()
    assert run["status"] == "NEEDS_REVIEW" and len(run["attempts"]) == 2
    assert "VALIDATION_FEEDBACK.failed_checks" in run["fields_sent"]
