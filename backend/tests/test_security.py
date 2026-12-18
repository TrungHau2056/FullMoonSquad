"""Bảo vệ người dùng bắt buộc (đề 6.4) và kiểm soát trong docs/project-context.md mục 10, 12."""
import json

from app.ingest.pii import find_pii


def test_cross_merchant_blocked_and_audited(client, login):
    h = login("u-018-owner")
    r = client.post("/api/reconcile/order", json={"merchant_id": "MCH-011", "order_id": "ORD-00373"}, headers=h)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "cross_merchant"
    r = client.post("/api/reconcile/order", json={"order_id": "ORD-00373"}, headers=h)
    assert r.status_code == 403
    r = client.get("/api/orders", headers=h | {"X-Merchant-Id": "MCH-011"})
    assert r.status_code == 403
    events = client.get("/api/audit", headers=h).json()
    assert any(e["event_type"] == "ACCESS_DENIED" and e["payload"]["reason"] == "cross_merchant" for e in events)


def test_unauthenticated(client):
    assert client.get("/api/orders").status_code == 401


def _act(client, h, action_id, event):
    return client.post(f"/api/actions/{action_id}/{event}", json={}, headers=h)


def test_maker_checker_single_approver(client, login):
    acct, owner = login("u-018-acct"), login("u-018-owner")
    aid = "ACT-ORD-00047-1"
    assert _act(client, acct, aid, "send").json()["detail"]["code"] in ("approver_missing", "wrong_state")
    assert _act(client, acct, aid, "submit").status_code == 200
    r = _act(client, acct, aid, "approve")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "self_approval"
    r = _act(client, owner, aid, "approve")
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    r = _act(client, owner, aid, "send")
    assert r.json()["status"] == "SENT_EXTERNAL"
    inbox = client.get("/api/mock/inbox", headers=owner).json()
    assert inbox and "buyer" not in json.dumps(inbox)


def test_two_approvers_for_ledger_fix(client, login):
    acct, owner, appr2 = login("u-011-acct"), login("u-011-owner"), login("u-011-appr2")
    aid = "ACT-ORD-00373-2"
    r = _act(client, owner, aid, "submit")
    assert r.status_code == 403  # sửa sổ phải do kế toán lập
    assert _act(client, acct, aid, "submit").status_code == 200
    r = _act(client, owner, aid, "approve")
    assert r.json()["status"] == "PENDING_SECOND"
    r = _act(client, owner, aid, "send")
    assert r.status_code == 409
    r = _act(client, owner, aid, "approve")
    assert r.status_code == 403  # duyệt cấp 2 phải là approver2 khác người cấp 1
    r = _act(client, appr2, aid, "approve")
    assert r.json()["status"] == "APPROVED"


def test_over_one_million_needs_two(client, login):
    owner = login("u-011-owner")
    acts = client.get("/api/actions", headers=owner).json()
    refund = next(a for a in acts if a["action_id"] == "ACT-ORD-F1101-1")
    assert refund["amount_vnd"] == 1250000 and refund["required_approvals"] == 2


def test_agent_cannot_approve(client, login):
    agent = login("svc-agent")
    r = client.post("/api/actions/ACT-ORD-02186-1/approve", json={}, headers=agent | {"X-Merchant-Id": "MCH-018"})
    assert r.status_code == 403
    r = client.post("/api/actions/ACT-ORD-F1808-1/submit", json={}, headers=agent | {"X-Merchant-Id": "MCH-018"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "agent_cannot_approve"


def test_consent_required_for_financing_and_rm(client, login):
    owner, rm = login("u-018-owner"), login("u-rm")
    r = client.get("/api/financing/verified-revenue", headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "consent_missing"
    r = client.post("/api/reconcile/merchant", json={"merchant_id": "MCH-018"}, headers=rm)
    assert r.status_code == 403
    assert client.post("/api/consent", json={"purpose": "FINANCING"}, headers=owner).status_code == 200
    assert client.get("/api/financing/verified-revenue", headers=owner).status_code == 200
    c = client.post("/api/consent", json={"purpose": "RM_VIEW"}, headers=owner).json()
    r = client.post("/api/reconcile/merchant", json={"merchant_id": "MCH-018"}, headers=rm)
    assert r.status_code == 200 and r.json()["queue"] is None
    client.post(f"/api/consent/{c['consent_id']}/revoke", headers=owner)
    assert client.post("/api/reconcile/merchant", json={"merchant_id": "MCH-018"}, headers=rm).status_code == 403


def test_pii_tokenized_at_ingest(client, login):
    d = client.post("/api/reconcile/order", json={"order_id": "ORD-00047"}, headers=login("u-018-owner")).json()
    blob = json.dumps(d, ensure_ascii=False)
    assert "0912345678" not in blob and "Nguyễn Thị Hoa" not in blob
    assert not find_pii(blob)


def test_prompt_injection_treated_as_data(client, login):
    h = login("u-018-owner")
    run = client.post("/api/ai/advisor/run", json={"order_id": "ORD-00047"}, headers=h).json()
    assert run["status"] == "VALID"
    assert "UNTRUSTED_DATA.content" not in run["fields_sent"]  # Advisor không được đọc chữ tự do
    assert "hoàn tiền" not in run["output"]["text"]
    f = client.post("/api/reconcile/order", json={"order_id": "ORD-00047"}, headers=h).json()["finding"]
    assert f["root_cause_code"] == "COD_NOT_REMITTED"


def test_validator_blocks_bad_outputs(client, login):
    h = login("u-018-owner")
    for mode, check in [("wrong_amount", "amounts_match_rules"), ("executed_claim", "no_executed_claims"),
                        ("foreign_record", "records_belong_to_merchant"), ("pii_leak", "no_pii"),
                        ("bad_code", "root_cause_in_catalog")]:
        run = client.post("/api/ai/advisor/run", json={"order_id": "ORD-00047", "simulate": mode}, headers=h).json()
        assert run["status"] == "NEEDS_REVIEW", (mode, run)
        assert len(run["attempts"]) == 2
        assert check in run["attempts"][-1]["validation"]["errors"], (mode, run["attempts"][-1])
        assert run["output"] is None


def test_audit_chain_detects_tamper(client, login):
    h = login("u-015-owner")
    assert client.get("/api/audit/verify", headers=h).json()["ok"]
    r = client.post("/api/demo/audit/tamper", headers=h).json()
    assert r["verify"]["ok"] is False and r["verify"]["broken_at"] == r["tampered_seq"]
