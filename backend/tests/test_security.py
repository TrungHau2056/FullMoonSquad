"""Bảo vệ người dùng bắt buộc (đề 6.4) và kiểm soát trong docs/project-context.md mục 10, 12."""
import json
from app import config

from app.ingest.pii import find_pii


def test_cross_merchant_blocked_and_audited(client, login):
    h = login("u-018-owner")
    r = client.post("/api/v1/reconcile/order", json={"merchant_id": "MCH-011", "order_id": "ORD-00373"}, headers=h)
    assert r.status_code == 403 and r.json()["code"] == "cross_merchant"
    r = client.post("/api/v1/reconcile/order", json={"order_id": "ORD-00373"}, headers=h)
    assert r.status_code == 403
    r = client.get("/api/v1/findings", headers=h | {"X-Merchant-Id": "MCH-011"})
    assert r.status_code == 403
    events = client.get("/api/v1/audit", headers=h, params={"limit": 200}).json()["data"]
    assert any(e["event_type"] == "ACCESS_DENIED" and e["payload"]["reason"] == "cross_merchant" for e in events)


def test_unauthenticated(client):
    assert client.get("/api/v1/findings").status_code == 401


def _draft(client, h, order_id, **body):
    return client.post(f"/api/v1/findings/{order_id}/draft", json=body, headers=h)


def _decide(client, h, action_id, user_id, decision="approve", comment=""):
    return client.post(f"/api/v1/actions/{action_id}/approve",
                       json={"approver_id": user_id, "decision": decision, "comment": comment}, headers=h)


def test_maker_checker_single_approver(client, login):
    acct, owner = login("u-018-acct"), login("u-018-owner")
    r = _draft(client, acct, "ORD-00047")
    assert r.status_code == 201, r.text
    a = r.json()["action"]
    aid = a["action_id"]
    assert aid == "ACT-ORD-00047-1" and a["status"] == "PROPOSED" and a["maker"] == "agent:advisor"
    assert a["required_approvals"] == 1 and a["draft"]["written_by"] == "ai"
    r = client.post(f"/api/v1/actions/{aid}/outcome", json={"kind": "executed", "external_ref": "GHN-1"}, headers=acct)
    assert r.status_code == 409 and r.json()["code"] == "wrong_state"  # chưa duyệt thì chưa được làm
    r = _decide(client, acct, aid, "u-018-owner")
    assert r.status_code == 403 and r.json()["code"] == "approver_mismatch"
    r = _decide(client, acct, aid, "u-018-acct")
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    assert r.json()["approval_1"]["user_id"] == "u-018-acct"
    r = _decide(client, owner, aid, "u-018-owner")
    assert r.status_code == 409 and r.json()["code"] == "wrong_state"  # đã đủ chữ ký


def test_maker_cannot_approve_own_manual_action(client, login):
    acct, owner = login("u-015-acct"), login("u-015-owner")
    r = _draft(client, acct, "ORD-F1502", manual={"action_type": "LINK_CORRECTION", "amount_vnd": 560000,
                                                  "text": "Gắn khoản chuyển khoản vào đơn"})
    assert r.status_code == 201, r.text
    a = r.json()["action"]
    assert a["maker"] == "u-015-acct" and a["source"] == "manual" and a["required_approvals"] == 2
    r = _decide(client, acct, a["action_id"], "u-015-acct")
    assert r.status_code == 403 and r.json()["code"] == "self_approval"
    assert _decide(client, owner, a["action_id"], "u-015-owner").json()["status"] == "REVIEWED"


def test_owner_signs_first_by_default_and_choice_is_saved(client, login):
    acct, owner, appr2 = login("u-011-acct"), login("u-011-owner"), login("u-011-appr2")
    get = lambda: client.get("/api/v1/settings", headers=acct).json()["approval"]["approval_order"]  # noqa: E731
    assert get() == "any"
    aid = _draft(client, acct, "ORD-00373", action_type="LEDGER_FIX").json()["action"]["action_id"]
    assert "approve" in client.get(f"/api/v1/actions/{aid}", headers=owner).json()["allowed_decisions"]
    assert _decide(client, owner, aid, "u-011-owner").json()["status"] == "REVIEWED"
    assert _decide(client, owner, aid, "u-011-owner").status_code == 403  # một người không ký cả hai lượt
    assert _decide(client, acct, aid, "u-011-acct").json()["status"] == "APPROVED"
    put = lambda who, **x: client.put("/api/v1/settings/approval", headers=who, json=dict(single_approver_limit_vnd=1_000_000) | x)  # noqa: E731
    assert put(acct, approval_order="accountant_first").status_code == 403
    assert put(owner, approval_order="khac").status_code == 422
    assert put(owner, approval_order="accountant_first").status_code == 200 and get() == "accountant_first"
    assert put(owner).status_code == 200 and get() == "accountant_first"  # không gửi thì giữ nguyên
    client.post("/api/v1/demo/reset", headers=owner)
    assert get() == "any"


def test_two_approvers_for_ledger_fix(client, login):
    acct, owner, appr2 = login("u-011-acct"), login("u-011-owner"), login("u-011-appr2")
    first = dict(single_approver_limit_vnd=1_000_000, approval_order="accountant_first")
    assert client.put("/api/v1/settings/approval", headers=owner, json=first).status_code == 200
    r = _draft(client, acct, "ORD-00373", action_type="LEDGER_FIX")
    assert r.status_code == 201, r.text
    aid = r.json()["action"]["action_id"]
    assert aid == "ACT-ORD-00373-2" and r.json()["action"]["required_approvals"] == 2
    r = _decide(client, owner, aid, "u-011-owner")
    assert r.status_code == 403 and r.json()["code"] == "accountant_first"
    assert client.get(f"/api/v1/actions/{aid}", headers=owner).json()["allowed_decisions"] == ["reject", "request_info"]
    r = _decide(client, acct, aid, "u-011-acct")
    assert r.json()["status"] == "REVIEWED"
    r = client.post(f"/api/v1/actions/{aid}/outcome", json={"kind": "executed", "external_ref": "BT-1"}, headers=owner)
    assert r.status_code == 409
    r = _decide(client, acct, aid, "u-011-acct")
    assert r.status_code == 403 and r.json()["code"] == "role_forbidden"  # kế toán không ký lượt 2
    r = _decide(client, appr2, aid, "u-011-appr2")
    assert r.json()["status"] == "APPROVED" and r.json()["approval_2"]["user_id"] == "u-011-appr2"
    client.put("/api/v1/settings/approval", headers=owner, json=first | dict(approval_order="any"))


def test_over_one_million_needs_two(client, login):
    f = client.get("/api/v1/findings/ORD-F1101", headers=login("u-011-owner")).json()
    refund = next(a for a in f["recommended_actions"] if a["action_type"] == "REFUND")
    assert refund["amount_vnd"] == 1250000 and refund["required_approvals"] == 2


def test_agent_cannot_approve(client, login):
    acct, agent = login("u-018-acct"), login("svc-agent")
    aid = _draft(client, acct, "ORD-F1808", manual={"action_type": "CLAIM_PROVIDER", "amount_vnd": 3040}).json()[
        "action"]["action_id"]
    r = client.post(f"/api/v1/actions/{aid}/approve", json={"approver_id": "svc-agent", "decision": "approve"},
                    headers=agent | {"X-Merchant-Id": "MCH-018"})
    assert r.status_code == 403 and r.json()["code"] == "agent_cannot_approve"
    r = _draft(client, agent | {"X-Merchant-Id": "MCH-018"}, "ORD-F1809", manual={"action_type": "LEDGER_FIX",
                                                                                   "amount_vnd": 4100})
    assert r.status_code == 403


def test_consent_required_for_financing_and_rm(client, login):
    owner, rm = login("u-018-owner"), login("u-rm")
    r = client.get("/api/v1/financing/verified-revenue", headers=owner)
    assert r.status_code == 409 and r.json()["code"] == "consent_missing"
    r = client.post("/api/v1/reconcile/merchant", json={"merchant_id": "MCH-018"}, headers=rm)
    assert r.status_code == 403
    assert client.post("/api/v1/consent", json={"purpose": "FINANCING"}, headers=owner).status_code == 201
    assert client.get("/api/v1/financing/verified-revenue", headers=owner).status_code == 200
    c = client.post("/api/v1/consent", json={"purpose": "RM_VIEW"}, headers=owner).json()
    r = client.post("/api/v1/reconcile/merchant", json={"merchant_id": "MCH-018"}, headers=rm)
    assert r.status_code == 200 and r.json()["queue"] is None
    client.post(f"/api/v1/consent/{c['consent_id']}/revoke", headers=owner)
    assert client.post("/api/v1/reconcile/merchant", json={"merchant_id": "MCH-018"}, headers=rm).status_code == 403


def test_pii_tokenized_at_ingest(client, login):
    d = client.post("/api/v1/reconcile/order", json={"order_id": "ORD-00047"}, headers=login("u-018-owner")).json()
    blob = json.dumps(d, ensure_ascii=False)
    assert "0912345678" not in blob and "Nguyễn Thị Hoa" not in blob
    assert not find_pii(blob)


def test_prompt_injection_treated_as_data(client, login):
    h = login("u-018-owner")
    run = client.post("/api/v1/ai/advisor/run", json={"order_id": "ORD-00047"}, headers=h).json()
    assert run["status"] == "VALID"
    assert "UNTRUSTED_DATA.content" not in run["fields_sent"]  # Advisor không được đọc chữ tự do
    assert "hoàn tiền" not in run["output"]["text"]
    f = client.post("/api/v1/reconcile/order", json={"order_id": "ORD-00047"}, headers=h).json()["finding"]
    assert f["root_cause_code"] == "COD_NOT_REMITTED"


def test_validator_blocks_bad_outputs(client, login):
    h = login("u-018-owner")
    for mode, check in [("wrong_amount", "amounts_match_rules"), ("executed_claim", "no_executed_claims"),
                        ("foreign_record", "records_belong_to_merchant"), ("pii_leak", "no_pii"),
                        ("bad_code", "root_cause_in_catalog")]:
        run = client.post("/api/v1/ai/advisor/run", json={"order_id": "ORD-00047", "simulate": mode}, headers=h).json()
        assert run["status"] == "NEEDS_REVIEW", (mode, run)
        assert len(run["attempts"]) == 2
        assert check in run["attempts"][-1]["validation"]["errors"], (mode, run["attempts"][-1])
        assert run["output"] is None


def test_audit_chain_detects_tamper(client, login):
    if config.DATABASE_URL:  # kho lưu lâu dài: không cho giả lập sửa trộm
        h = login("u-018-owner")
        assert client.post("/api/v1/demo/audit/tamper", headers=h).json()["code"] == "persistent_audit"
        assert client.get("/api/v1/audit/verify", headers=h).json()["ok"]
        return
    h = login("u-015-owner")
    assert client.get("/api/v1/audit/verify", headers=h).json()["ok"]
    r = client.post("/api/v1/demo/audit/tamper", headers=h).json()
    assert r["verify"]["ok"] is False and r["verify"]["broken_at"] == r["tampered_seq"]
