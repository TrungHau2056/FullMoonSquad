"""Các đường UI chính dùng (web/live.js): duyệt đề xuất của rule, ghi kết quả, làm lại demo, góp ý.

Đặt lại demo xóa đề xuất của cả shop, nên file này chạy sau cùng và bắt đầu bằng việc đặt lại.
"""
import pytest

API = "/api/v1"


def _post(client, path, h=None, **body):
    return client.post(API + path, json=body, headers=h)


@pytest.fixture
def shop(client, login):
    """MCH-018 ở trạng thái chưa có đề xuất nào."""
    acct, owner = login("u-018-acct"), login("u-018-owner")
    assert _post(client, "/demo/reset", acct).status_code == 200
    return acct, owner


def _rule(client, h, order_id, action_type, text=""):
    return _post(client, f"/findings/{order_id}/draft", h, action_type=action_type, rule_text=text)


def _approve(client, h, aid, uid, **more):
    return _post(client, f"/actions/{aid}/approve", h, approver_id=uid, decision="approve", **more)


def test_rule_proposal_is_saved_without_ai_and_accountant_can_sign(client, shop):
    acct, _ = shop
    r = _rule(client, acct, "ORD-00047", "CLAIM_CARRIER", "Đơn chưa trả COD, gọi 0912345678")
    assert r.status_code == 201 and r.json()["ai_run"] is None
    a = r.json()["action"]
    assert a["maker"] == "system:rule-engine" and a["maker_info"]["requested_by"] == "u-018-acct"
    assert a["amount_vnd"] == 418460 and a["required_approvals"] == 1  # số tiền và số chữ ký do rule, không do UI gửi
    assert "0912345678" not in a["draft"]["text"]
    assert _rule(client, acct, "ORD-00047", "CLAIM_CARRIER").json()["code"] == "duplicate_action"
    r = _approve(client, acct, a["action_id"], "u-018-acct", text="Lời nhắn kế toán sửa lại")
    assert r.json()["status"] == "APPROVED"
    assert r.json()["draft"]["text"] == "Lời nhắn kế toán sửa lại" and r.json()["draft"]["edited_by"] == "u-018-acct"


def test_rule_text_cannot_invent_an_action(client, shop):
    r = _rule(client, shop[0], "ORD-00047", "REFUND", "Hoàn tiền")
    assert r.status_code == 409 and r.json()["code"] == "no_recommendation"
    r = _rule(client, shop[0], "ORD-00047", None, "Không ghi loại")
    assert r.status_code == 409


def test_rejected_request_does_not_change_the_message(client, shop):
    acct, owner = shop
    aid = _rule(client, acct, "ORD-00047", "CLAIM_CARRIER", "Bản gốc").json()["action"]["action_id"]
    r = _post(client, f"/actions/{aid}/approve", acct, approver_id="u-018-acct", decision="reject", comment="Sai", text="Khác")
    assert r.json()["status"] == "REJECTED" and r.json()["draft"]["text"] == "Bản gốc"


def test_executed_amount_and_reminder(client, shop):
    acct, _ = shop
    aid = _rule(client, acct, "ORD-00047", "CLAIM_CARRIER").json()["action"]["action_id"]
    _approve(client, acct, aid, "u-018-acct")
    body = dict(kind="executed", external_ref="JT-1", remind_on="2026-12-09")
    r = _post(client, f"/actions/{aid}/outcome", acct, **body, amount_vnd=418461)
    assert r.status_code == 422 and r.json()["code"] == "amount_over_action"
    r = _post(client, f"/actions/{aid}/outcome", acct, **body, amount_vnd=400000)
    out = r.json()["action"]["outcome"]
    assert out["amount_vnd"] == 400000 and out["remind_on"] == "2026-12-09"


def test_reset_clears_one_shop_and_keeps_the_audit_trail(client, login, shop):
    acct, owner = shop
    other = login("u-011-owner")
    before = client.get(f"{API}/actions", params={"limit": 200}, headers=other).json()["data"]
    broken_at = client.get(f"{API}/audit/verify", headers=owner).json()["broken_at"]  # test_security cố ý phá một dòng
    aid = _rule(client, acct, "ORD-00047", "CLAIM_CARRIER").json()["action"]["action_id"]
    _approve(client, acct, aid, "u-018-acct")
    _post(client, f"/actions/{aid}/outcome", acct, kind="executed", external_ref="JT-1")
    _post(client, "/demo/receipts", acct, order_id="ORD-00047", kind="bank_credit", amount_vnd=418460)
    _post(client, "/consent", owner, purpose="FINANCING")
    r = _post(client, "/demo/reset", acct)
    assert r.json() == {"merchant_id": "MCH-018", "removed_actions": 2}  # yêu cầu gửi hãng và bút toán tiền về
    assert client.get(f"{API}/actions", headers=owner).json()["data"] == []
    assert client.get(f"{API}/consent", headers=owner).json() == []
    assert client.get(f"{API}/actions", params={"limit": 200}, headers=other).json()["data"] == before
    log = client.get(f"{API}/audit", headers=owner).json()["data"]
    assert log[0]["event_type"] == "DEMO_RESET" and any(e["subject_id"] == aid for e in log)
    sent = next(e for e in log if e["subject_id"] == aid and e["payload"].get("event") == "executed")["payload"]
    assert (sent["action_type"], sent["amount_vnd"], sent["external_ref"]) == ("CLAIM_CARRIER", 418460, "JT-1")  # đọc được dù đề xuất đã xóa
    assert client.get(f"{API}/audit/verify", headers=owner).json()["broken_at"] == broken_at
    # làm lại từ đầu được, tiền giả lập của lần trước không còn làm đề xuất mới tự hủy
    again = _rule(client, acct, "ORD-00047", "CLAIM_CARRIER").json()["action"]["action_id"]
    assert _approve(client, acct, again, "u-018-acct").json()["status"] == "APPROVED"


def test_own_tasks_stay_in_their_shop_and_out_of_the_reconciliation(client, login, shop):
    acct, owner = shop
    url, other = f"{API}/tasks", login("u-011-owner")
    body = dict(title="Gọi J&T hỏi lịch trả tiền, số 0912345678", assignee="accountant", due_on="2026-12-05", order_id="ORD-00047")
    before = client.get(f"{API}/overview", headers=owner).json(), client.get(f"{API}/actions", headers=owner).json()["data"]
    r = _post(client, "/tasks", owner, **body)
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["status"] == "TODO" and "0912345678" not in t["title"]  # số điện thoại không được lưu
    free = _post(client, "/tasks", acct, **body | dict(title="Kiểm kho", order_id=None)).json()
    assert [x["task_id"] for x in client.get(url, headers=acct).json()["data"]] == [t["task_id"], free["task_id"]]
    for bad, code in ((dict(order_id="ORD-00373"), "order_unknown"), (dict(title="    "), "title_required"), (dict(assignee="rm"), None), (dict(due_on="x"), None)):
        r = _post(client, "/tasks", owner, **body | bad)
        assert r.status_code == 422 and code in (None, r.json()["code"]), r.text
    one = f"{url}/{t['task_id']}"
    assert client.get(url, headers=other).json()["data"] == []
    assert client.put(one, json=dict(status="DONE"), headers=other).status_code == 404 == client.delete(one, headers=other).status_code
    assert client.get(url, headers=login("u-rm")).status_code == 403
    assert client.put(one, json=dict(status="WAITING"), headers=acct).json()["status"] == "WAITING"
    assert client.put(one, json=dict(status="PAID"), headers=acct).status_code == 422
    assert before == (client.get(f"{API}/overview", headers=owner).json(), client.get(f"{API}/actions", headers=owner).json()["data"])
    assert client.delete(one, headers=owner).json()["removed"] and client.delete(one, headers=owner).status_code == 404
    log = [e["event_type"] for e in client.get(f"{API}/audit", params=dict(subject=t["task_id"]), headers=owner).json()["data"]]
    assert [e for e in log if e.startswith("TASK_")] == ["TASK_REMOVED", "TASK_MOVED", "TASK_ADDED"]  # lượt gửi sai cũng được ghi
    _post(client, "/demo/reset", acct)
    assert client.get(url, headers=owner).json()["data"] == []


def test_reset_needs_a_shop_member_and_demo_mode(client, login, monkeypatch):
    assert client.post(f"{API}/demo/reset").status_code == 401
    assert _post(client, "/demo/reset", login("u-rm")).status_code == 403
    from app import config
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert _post(client, "/demo/reset", login("u-018-acct")).status_code == 404


def test_feedback_is_public_redacted_and_limited(client, monkeypatch):
    from app.api import main
    body = dict(screen="home", shop="MCH-018", role="acc", order=None, name="Lan", message="Gọi tôi 0912345678 nhé")
    r = client.post("/api/feedback", json=body)
    assert r.status_code == 201
    row = main.C().conn.execute("SELECT message, shop FROM feedback WHERE feedback_id = ?", (r.json()["id"],)).fetchone()
    assert "0912345678" not in row[0] and row[1] == "MCH-018"
    assert client.post("/api/feedback", json=body | {"message": "a"}).status_code == 422
    monkeypatch.setattr(main, "FEEDBACK_PER_DAY", 1)
    assert client.post("/api/feedback", json=body).status_code == 429


def test_main_page_loads_the_bridge_and_live_files(client):
    assert 'src="api-bridge.js"' in client.get("/").text and 'src="app.js"' not in client.get("/").text
    assert "live.js" in client.get("/api-bridge.js").text
    assert client.get("/live.js").status_code == 200


def test_server_answers_others_while_the_ai_is_writing(client, shop, monkeypatch):
    """AI viết mất nửa phút: trong lúc đó người khác vẫn duyệt được, và đơn đã có người lập thì bản nháp về sau bị từ chối."""
    import threading

    from app.api.main import C
    provider, asked, go_on = C().gateway._provider, threading.Event(), threading.Event()
    real = provider.complete

    def slow(**kw):
        asked.set()
        assert go_on.wait(10)
        return real(**kw)
    monkeypatch.setattr(provider, "complete", slow)
    C().gateway.clear_cache()
    acct, _ = shop
    got = []
    t = threading.Thread(target=lambda: got.append(_post(client, "/findings/ORD-00047/draft", acct, action_type="CLAIM_CARRIER")))
    t.start()
    assert asked.wait(10)
    try:
        a = _rule(client, acct, "ORD-00047", "CLAIM_CARRIER")  # trả lời được trong lúc AI chưa xong
        assert a.status_code == 201 and not got
        assert _approve(client, acct, a.json()["action"]["action_id"], "u-018-acct").json()["status"] == "APPROVED"
    finally:
        go_on.set()
        t.join(10)
    assert got[0].status_code == 409 and got[0].json()["code"] == "duplicate_action"


def test_system_tells_the_ui_when_servers_do_not_share_state(client, monkeypatch):
    from app import config
    from app.api.main import C
    assert client.get(f"{API}/system").json()["state_shared"] is True
    monkeypatch.setattr(config, "MULTI_SERVER", True)
    assert client.get(f"{API}/system").json()["state_shared"] is hasattr(C().conn, "state")  # chỉ Postgres là dùng chung


def test_message_is_a_step_after_the_task_and_ai_runs_only_when_asked(client, shop, monkeypatch):
    from app.api.main import C
    acct, owner = shop
    calls, real = [], C().runner.steps
    monkeypatch.setattr(C().approvals.runner, "steps", lambda *a, **k: (calls.append(a[0]), real(*a, **k))[1])
    a = client.post(f"{API}/findings/ORD-00047/draft", headers=acct, json=dict(action_type="CLAIM_CARRIER", rule_text="")).json()["action"]
    url = f"/actions/{a['action_id']}/message"
    assert _post(client, url, acct).json()["code"] == "wrong_state"  # việc chưa tạo xong: chưa soạn tin
    assert _approve(client, acct, a["action_id"], "u-018-acct").json()["status"] == "APPROVED"
    assert calls == []  # tạo và duyệt việc không gọi AI
    done = _post(client, url, owner).json()
    assert calls == ["advisor"] and done["status"] == "APPROVED" and done["amount_vnd"] == a["amount_vnd"]
    assert done["draft"]["written_by"] == "ai" and "418.460" in done["draft"]["text"]
    good = dict(amounts_ok=True, cause_ok=True, evidence_ok=True, action_ok=True)
    assert _post(client, "/ai/reviews", acct, subject_type="draft", subject_id=a["action_id"], **good).status_code < 300
    mine = _post(client, url, acct, text="Nhờ J&T kiểm tra. Gọi 0912345678").json()["draft"]  # lưu chữ người viết
    assert calls == ["advisor"] and mine["edited_by"] == "u-018-acct" and "0912345678" not in mine["text"]
    assert client.post(f"{API}/actions/{a['action_id']}/outcome", headers=acct | {"Idempotency-Key": "msg-step-0001"},
                       json=dict(kind="executed", external_ref="JT-1")).status_code == 200
    assert _post(client, url, acct, text="Sửa sau khi gửi").json()["code"] == "wrong_state"


def test_failed_message_leaves_the_task_alone(client, shop):
    acct, _ = shop
    a = _rule(client, acct, "ORD-00047", "CLAIM_CARRIER").json()["action"]
    _approve(client, acct, a["action_id"], "u-018-acct")
    bad = _post(client, f"/actions/{a['action_id']}/message", acct, simulate="wrong_amount")
    assert bad.status_code == 422 and bad.json()["code"] == "ai_draft_unavailable"
    after = client.get(f"{API}/actions/{a['action_id']}", headers=acct).json()
    assert after["status"] == "APPROVED" and (after["draft"] or {}).get("written_by") != "ai"
