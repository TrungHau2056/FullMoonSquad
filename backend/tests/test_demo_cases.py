"""4 tình huống demo bắt buộc (đề mục 7)."""


def order(client, headers, oid):
    r = client.post("/api/v1/reconcile/order", json={"order_id": oid}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_money_at_risk_ord_00047(client, login):
    d = order(client, login("u-018-owner"), "ORD-00047")
    f = d["finding"]
    assert f["root_cause_code"] == "COD_NOT_REMITTED"
    assert f["priority"] == "P1"
    assert f["contractual_net_vnd"] == 418460
    assert f["open_exposure_vnd"] == 418460
    assert f["expected_payout_date"] == "2026-09-14" and f["grace_end_date"] == "2026-09-15"
    assert f["days_overdue"] == 79 and f["is_exception"] == 1 and f["contract_id"] == "CTR-0211"
    assert f["net_breakdown"]["processing_fee"] == 17540  # phí carrier: 150 bps × 436.000 + 11.000
    assert f["status"] == "OPEN"
    claim = f["recommended_actions"][0]
    assert claim["action_id"] == "ACT-ORD-00047-1"
    assert claim["action_type"] == "CLAIM_CARRIER" and claim["amount_vnd"] == 418460 and claim["required_approvals"] == 1


def test_customer_money_ord_00373(client, login):
    d = order(client, login("u-011-owner"), "ORD-00373")
    f = d["finding"]
    assert f["root_cause_code"] == "DUPLICATE_CAPTURE" and f["priority"] == "P0"
    assert f["contractual_net_vnd"] == 922807 and f["received_vnd"] == 1845614
    assert f["open_exposure_vnd"] == -922807 and f["expected_payout_date"] == "2026-09-15"
    assert f["contract_id"] == "CTR-0121" and f["money_state"] == "CUSTOMER_MONEY"
    refund, ledger = f["recommended_actions"]
    assert refund["action_type"] == "REFUND" and refund["amount_vnd"] == 931000 and refund["required_approvals"] == 1
    assert ledger["action_type"] == "LEDGER_FIX" and ledger["required_approvals"] == 2


def test_no_loss_no_chase_ord_02186(client, login):
    d = order(client, login("u-018-owner"), "ORD-02186")
    f = d["finding"]
    assert f["root_cause_code"] == "IN_TRANSIT" and f["is_exception"] == 0
    assert f["open_exposure_vnd"] == 0 and f["in_transit_vnd"] == 120990 and f["contractual_net_vnd"] == 120990
    assert f["expected_payout_date"] == "2026-12-02" and f["grace_end_date"] == "2026-12-03"
    assert f["recheck_date"] == "2026-12-04"
    assert f["status"] == "WAIT" and f["recommended_actions"] == [] and d["actions"] == []
    r = client.post("/api/v1/findings/ORD-02186/draft", json={}, headers=login("u-018-acct"))
    assert r.status_code == 409 and r.json()["code"] == "no_action_needed"  # tiền đang về: không đòi


def test_team_case_order_mapping_via_investigator(client, login):
    h = login("u-015-acct")
    for oid in ("ORD-00219", "ORD-00220"):
        f = order(client, h, oid)["finding"]
        assert f["root_cause_code"] == "ORDER_MAPPING_ERROR" and f["open_exposure_vnd"] == 0 and f["needs_ai"]
    run = client.post("/api/v1/ai/investigator/run", json={"order_id": "ORD-00220"}, headers=h).json()
    assert run["status"] == "VALID", run
    assert run["output"]["root_cause_code"] == "ORDER_MAPPING_ERROR"
    assert run["output"]["proposed_link"]["to_order"] == "ORD-00220"
    r = client.post("/api/v1/findings/ORD-00220/draft", json={}, headers=h)
    assert r.status_code == 201, r.text
    after = order(client, h, "ORD-00220")["actions"][0]
    assert after["status"] == "PROPOSED" and after["required_approvals"] == 2
    assert after["action_type"] == "LINK_CORRECTION"  # sửa liên kết, không thu thêm tiền của khách


def test_edge_not_collected_cod_is_not_exception(client, login):
    f = order(client, login("u-018-owner"), "ORD-F1803")["finding"]
    assert f["status"] == "WAIT" and f["is_exception"] == 0 and f["expected_payout_date"] is None and f["money_state"] == "NOT_COLLECTED"


def test_non_revenue_not_allocated(client, login):
    s = client.post("/api/v1/reconcile/merchant", json={}, headers=login("u-015-owner")).json()["summary"]
    kinds = {x["kind"] for x in s["non_revenue"]}
    assert "OWNER_FUNDS" in kinds and "UNLINKED_TRANSFER" in kinds
