"""Chatbot hỏi đáp: chỉ đọc, đúng shop, đúng số, có hạn mức. AI ở đây là bản giả lập hoặc kịch bản viết sẵn."""
import asyncio
import json
import threading
import time
from dataclasses import replace

import pytest

from app.ai_gateway.gateway import AIGateway
from app.api.main import C
from app.api.security import USERS, Principal
from app.chat import sources
from app.chat.service import ChatService
from app.chat.tools import TOOLS, ToolContext, norm_order
from app.ingest.pii import find_pii

API = "/api/v1"
ORDER = "ORD-00047"


class Script:
    """Model trả lời theo kịch bản: tuple = gọi hàm, chuỗi = câu trả lời."""
    name, model = "script", "script-1"

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def converse(self, *, system, messages, tools):
        self.seen.append(dict(messages=json.loads(json.dumps(messages)), tools=[t["name"] for t in tools]))
        s = self.steps.pop(0)
        if isinstance(s, Exception):
            raise s
        if isinstance(s, str):
            return dict(content=s, text=s, tool_calls=[])
        call = dict(id=f"toolu_{len(self.seen)}", name=s[0], input=s[1])
        return dict(content=[dict(type="tool_use", **call)], text="", tool_calls=[call])


@pytest.fixture
def ask(client, monkeypatch):
    monkeypatch.setenv("CHAT_DAILY_LIMIT", "1000")

    def run(script, question, user="u-018-owner", **kw):
        c, u = C(), USERS[user]
        p = Principal(user, u["name"], u["role"], u["merchant_id"], u["merchant_id"])
        return asyncio.run(ChatService(c.conn, c.bus, AIGateway(script), c.approvals).ask(p, question, **kw))
    return run


def _v(n):
    return f"{n:,}".replace(",", ".") + " ₫"


def _missing():
    return TOOLS["get_order"].run(ToolContext(C().conn, "MCH-018", C().approvals), {"order_id": ORDER})["missing_vnd"]


# ------------------------------------------------------------------ API
def test_order_question_then_follow_up(client, login):
    h = login("u-018-owner")
    a = client.post(f"{API}/findings/{ORDER}/questions", headers=h, json={"question": "Vì sao đơn này thiếu tiền?"})
    assert a.status_code == 200, a.text
    a = a.json()
    assert a["status"] == "ANSWERED" and _v(_missing()) in a["answer"] and a["order_ids"] == [ORDER]
    b = client.post(f"{API}/questions", headers=h, json={"question": "Còn đơn nào khác?", "conversation_id": a["conversation_id"]})
    assert b.json()["conversation_id"] == a["conversation_id"]
    assert b.json()["usage"]["remaining"] == a["usage"]["remaining"] - 1


def test_info_lists_what_the_chatbot_reads(client, login):
    j = client.get(f"{API}/questions", headers=login("u-018-owner")).json()
    assert [x["key"] for x in j["reads"]] == list(sources.SOURCES) and j["usage"]["limit"] > 0


def test_other_shop_and_rm_are_refused(client, login):
    q = {"question": "Đơn này thế nào?"}
    assert client.post(f"{API}/findings/{ORDER}/questions", headers=login("u-011-owner"), json=q).json()["code"] == "cross_merchant"
    assert client.post(f"{API}/questions", headers=login("u-rm"), json=q).status_code == 403


def test_daily_limit_tells_when_it_opens_again(client, login, monkeypatch):
    monkeypatch.setenv("CHAT_DAILY_LIMIT", "1")
    h = login("u-015-acct")
    assert client.post(f"{API}/questions", headers=h, json={"question": "Tổng quan?"}).status_code == 200
    x = client.post(f"{API}/questions", headers=h, json={"question": "Tổng quan?"})
    assert x.status_code == 429 and x.json()["code"] == "daily_limit"
    assert int(x.headers["retry-after"]) > 0 and x.json()["usage"]["resets_at"].endswith("T00:00:00+07:00")


# ------------------------------------------------------------------ dữ liệu được đọc
def test_switching_a_source_off_removes_its_tools(ask, monkeypatch):
    monkeypatch.setenv("CHAT_DATA", "orders, sai_ten")
    s = Script("Hệ thống chưa có dữ liệu đó.")
    ask(s, "Phí MoMo bao nhiêu?")
    assert s.seen[0]["tools"] == ["get_order", "search_orders"]
    monkeypatch.setenv("CHAT_DATA", "off")
    with pytest.raises(Exception) as e:
        ask(Script("x"), "Phí MoMo bao nhiêu?")
    assert e.value.code == "chat_disabled"


def test_every_source_has_a_tool_and_every_tool_a_source():
    assert {t.source for t in TOOLS.values()} == set(sources.SOURCES)


def test_tools_never_return_buyer_data_or_other_shops(client):
    """Quét mọi hàm trên mọi đơn của ba shop: không có PII, không có mã đơn của shop khác."""
    c = C()
    for m in ("MCH-018", "MCH-011", "MCH-015"):
        ctx = ToolContext(c.conn, m, c.approvals)
        mine = {f["order_id"] for f in ctx.findings()}
        other = next(r[0] for r in c.conn.execute("SELECT order_id FROM findings WHERE merchant_id != ?", (m,)))
        for t in TOOLS.values():
            for args in ([{"order_id": o} for o in sorted(mine)] if "order_id" in t.required else [{}]):
                body = json.dumps(t.run(ctx, args), ensure_ascii=False)
                assert not find_pii(body) and "PII-" not in body, (t.name, args)
            if "order_id" in t.properties:
                assert not json.dumps(t.run(ctx, {"order_id": other})).count("_vnd"), t.name


def test_second_approver_only_sees_own_cases(client):
    ctx = ToolContext(C().conn, "MCH-018", C().approvals, order_scope=set())
    assert TOOLS["search_orders"].run(ctx, {})["order_count"] == 0
    assert TOOLS["get_order"].run(ctx, {"order_id": ORDER})["found"] is False
    assert {s.key for s in sources.enabled("approver2")} == {"orders", "documents", "actions"}


def test_totals_are_computed_over_all_matches_not_only_the_listed_ones(client):
    ctx = ToolContext(C().conn, "MCH-018", C().approvals)
    r = TOOLS["search_orders"].run(ctx, {"limit": 1})
    assert len(r["orders"]) == 1 and r["not_listed_count"] == r["order_count"] - 1
    assert r["total_missing_vnd"] == sum(max(f["open_exposure_vnd"], 0) for f in ctx.findings())


@pytest.mark.parametrize("raw", ["47", "ord-47", "ORD-00047", " ord 00047"])
def test_order_code_can_be_typed_loosely(raw):
    assert norm_order(raw) == ORDER


# ------------------------------------------------------------------ kiểm câu trả lời
def test_wrong_answer_is_sent_back_once_then_shown(ask):
    s = Script(("get_order", {"order_id": ORDER}), f"{ORDER} còn thiếu 999.999 ₫.", f"{ORDER} còn thiếu {_v(_missing())}.")
    r = ask(s, "Thiếu bao nhiêu?", order_id=ORDER)
    assert r["status"] == "ANSWERED" and "999.999" not in r["answer"]
    assert "999.999" in s.seen[2]["messages"][-1]["content"]


@pytest.mark.parametrize("bad", [
    f"{ORDER} còn thiếu 999.999 ₫.", "Đơn này thiếu khoảng 0,4 triệu.", "Hạn trả là 25/12/2026.",
    "Đã gửi khiếu nại cho đơn này.", "Xem thêm đơn ORD-99999.", "Tiền đã về đủ, không cần làm gì.",
    "Gọi khách qua số 0912345678.", "Đơn này quá hạn 9999 ngày.",
    "Đơn này còn thiếu 418.46 ₫.", "Đơn này còn thiếu 1.853890 ₫.",
])
def test_answer_still_wrong_is_hidden(ask, bad):
    r = ask(Script(("get_order", {"order_id": ORDER}), bad, bad), "Đơn này sao rồi?", order_id=ORDER)
    assert r["status"] == "SYSTEM_ONLY" and bad not in r["answer"] and _v(_missing()) in r["answer"]


@pytest.mark.parametrize("good", [
    "Bảng kê sẽ cho biết J&T đã chuyển khoản tiền này chưa.", "Hệ thống chưa ghi nhận J&T đã chuyển tiền cho shop.",
    "Chưa có chứng từ cho thấy tiền đã chuyển khoản về shop.",
])
def test_saying_it_has_not_happened_is_fine(ask, good):
    assert ask(Script(("get_order", {"order_id": ORDER}), good), "Sao rồi?", order_id=ORDER)["answer"] == good


@pytest.mark.parametrize("bad", [
    "Chưa có bảng kê, nhưng shop đã gửi khiếu nại.", "Chưa thấy J&T đã chuyển tiền, còn shop đã chuyển tiền rồi.",
    "Đã gửi khiếu nại, J&T trả lời chưa.",
])
def test_done_claim_next_to_a_negation_is_still_caught(ask, bad):
    assert ask(Script(("get_order", {"order_id": ORDER}), bad, bad), "Sao rồi?", order_id=ORDER)["status"] == "SYSTEM_ONLY"


def test_number_without_any_lookup_is_hidden(ask):
    n = f"Đơn này còn thiếu {_v(_missing())}."
    assert ask(Script(n, n), "Thiếu bao nhiêu?", order_id=ORDER)["status"] == "SYSTEM_ONLY"


def test_follow_up_may_reuse_numbers_already_looked_up(ask):
    n = f"{ORDER} còn thiếu {_v(_missing())}."
    a = ask(Script(("get_order", {"order_id": ORDER}), n), "Thiếu bao nhiêu?", order_id=ORDER)
    s = Script(n)
    assert ask(s, "Nhắc lại?", conversation_id=a["conversation_id"])["status"] == "ANSWERED"
    assert [m["role"] for m in s.seen[0]["messages"]] == ["user", "assistant", "user"]


def test_history_belongs_to_one_person(ask):
    a = ask(Script("Bạn hỏi về đơn nào?"), "Xin chào")
    s = Script("Bạn hỏi về đơn nào?")
    ask(s, "Xin chào", user="u-018-acct", conversation_id=a["conversation_id"])
    assert len(s.seen[0]["messages"]) == 1


def test_order_the_shop_does_not_have_can_be_named_back(ask):
    """Người hỏi gõ mã của shop khác: được nói "không có đơn này", không được nói gì thêm về nó."""
    ok = "Không có đơn ORD-00373 trong dữ liệu của shop."
    assert ask(Script(("get_order", {"order_id": "ORD-00373"}), ok), "Xem đơn ORD-00373")["order_ids"] == []
    with_number = "Đơn ORD-00373 thiếu 922.807 ₫."
    assert ask(Script(with_number, with_number), "Xem đơn ORD-00373")["status"] == "SYSTEM_ONLY"


# ------------------------------------------------------------------ lỗi và vận hành
def test_buyer_phone_in_the_question_is_masked(ask):
    s = Script("Tôi không có thông tin người mua.")
    ask(s, "Khách 0912345678 mua đơn nào?")
    assert "0912345678" not in json.dumps(s.seen)
    assert not C().conn.execute("SELECT COUNT(*) FROM chat_turns WHERE CAST(details AS TEXT) LIKE '%0912345678%'").fetchone()[0]


def test_ai_failure_is_reported_and_not_charged(ask):
    before = C().conn.execute("SELECT COUNT(*) FROM chat_turns WHERE status != 'UNAVAILABLE'").fetchone()[0]
    with pytest.raises(Exception) as e:
        ask(Script(RuntimeError("mất mạng")), "Thiếu bao nhiêu?")
    assert e.value.status == 503 and e.value.code == "ai_unavailable"
    assert C().conn.execute("SELECT COUNT(*) FROM chat_turns WHERE status != 'UNAVAILABLE'").fetchone()[0] == before


def test_unknown_tool_gets_an_error_result(ask):
    s = Script(("xoa_don", {}), "Tôi không làm được việc đó.")
    ask(s, "Xóa đơn này")
    assert s.seen[1]["messages"][-1]["content"][0]["is_error"] is True


def test_endless_lookups_stop(ask):
    s = Script(*[("shop_summary", {})] * 20)
    assert ask(s, "Tổng quan?")["status"] == "SYSTEM_ONLY" and len(s.seen) <= 6


def test_other_requests_do_not_wait_for_the_ai(client, login, monkeypatch):
    h, real = login("u-018-acct"), C().gateway._provider.converse

    def slow(**kw):
        time.sleep(0.6)
        return real(**kw)
    monkeypatch.setattr(C().gateway._provider, "converse", slow, raising=False)
    out = {}
    t = threading.Thread(target=lambda: out.update(r=client.post(f"{API}/questions", headers=h, json={"question": "Tổng quan?"})))
    t.start()
    time.sleep(0.2)
    start = time.perf_counter()
    assert client.get(f"{API}/health").status_code == 200
    assert time.perf_counter() - start < 0.3
    t.join()
    assert out["r"].status_code == 200


def test_audit_has_the_turn_but_not_the_words(ask):
    r = ask(Script("Bạn hỏi về đơn nào?"), "Câu hỏi bí mật")
    row = C().conn.execute("SELECT payload FROM audit_log WHERE event_type = 'AI_CHAT' AND subject_id = ?",
                           (r["turn_id"],)).fetchone()[0]
    assert "bí mật" not in row and json.loads(row)["status"] == "ANSWERED"


def test_schemas_are_strict():
    for t in TOOLS.values():
        s = t.schema()
        assert s["strict"] and s["input_schema"]["additionalProperties"] is False and len(s["description"]) > 40
    assert replace(TOOLS["get_order"], name="x").schema()["name"] == "x"


# ------------------------------------------------------------------ trả lời theo luồng
class Typing(Script):
    """Như Script nhưng nhả chữ từng mẩu nhỏ như model thật."""

    def converse(self, *, on_text=None, **kw):
        out = super().converse(**kw)
        for i in range(0, len(out["text"]), 3):
            on_text(out["text"][i:i + 3])
        return out


def _events(body):
    rows = [x.split("\n") for x in body.strip().split("\n\n")]
    return [(e.removeprefix("event: "), json.loads(d.removeprefix("data: "))) for e, d in rows]


def _listen(ask, script, q="Thiếu bao nhiêu?", **kw):
    seen = []
    r = ask(script, q, emit=lambda e, d: seen.append((e, d.get("text", d.get("label")))), **kw)
    return r, [t for e, t in seen if e == "text"], [t for e, t in seen if e == "status"]


def test_stream_shows_whole_sentences_as_they_are_written(ask):
    a, b = f"{ORDER} còn thiếu {_v(_missing())}.", "Bạn nên yêu cầu J&T gửi bảng kê."
    r, texts, status = _listen(ask, Typing(("get_order", {"order_id": ORDER}), f"{a} {b}\n- Xem vận đơn"), order_id=ORDER)
    assert texts == [a, f"{a} {b}"] and r["answer"].startswith(texts[-1])
    assert "Đang tra đơn hàng" in status


def test_stream_never_shows_a_wrong_number(ask):
    good = f"{ORDER} còn thiếu {_v(_missing())}."
    r, texts, _ = _listen(ask, Typing(("get_order", {"order_id": ORDER}), f"{good} Phí là 999.999 ₫. Xong việc.", f"{good} Hết."),
                          order_id=ORDER)
    assert r["status"] == "ANSWERED" and not any("999" in t for t in texts)
    assert texts[:2] == [good, ""]  # câu sai: bỏ phần đã hiện rồi viết lại


def test_stream_drops_the_words_said_before_a_lookup(ask):
    class Preamble(Typing):
        def converse(self, *, on_text=None, **kw):
            if not self.seen:
                on_text("Để tôi xem giúp bạn. ")
            return super().converse(on_text=on_text, **kw)
    _, texts, _ = _listen(ask, Preamble(("get_order", {"order_id": ORDER}), "Bạn cần gì thêm?"), order_id=ORDER)
    assert texts == ["Để tôi xem giúp bạn.", ""]


def test_stream_over_http_ends_with_the_same_result_as_json(client, login, monkeypatch):
    monkeypatch.setenv("CHAT_DAILY_LIMIT", "1000")  # các bài test dùng chung một tài khoản
    h = login("u-018-owner") | {"Accept": "text/event-stream"}
    r = client.post(f"{API}/findings/{ORDER}/questions", headers=h, json={"question": "Vì sao thiếu tiền?"})
    assert r.headers["content-type"].startswith("text/event-stream") and r.headers["x-request-id"]
    ev = _events(r.text)
    assert ev[0][0] == "status" and ev[-1][0] == "done"
    assert ev[-1][1]["status"] == "ANSWERED" and {"turn_id", "answer", "usage", "looked_up"} <= set(ev[-1][1])


def test_stream_errors(client, login, monkeypatch):
    h, q = login("u-011-acct") | {"Accept": "text/event-stream"}, {"question": "Tổng quan?"}
    monkeypatch.setattr(C().gateway._provider, "converse", lambda **kw: 1 / 0, raising=False)
    ev = _events(client.post(f"{API}/questions", headers=h, json=q).text)
    assert ev[-1][0] == "error" and ev[-1][1]["code"] == "ai_unavailable" and ev[-1][1]["usage"]["used"] == 0
    monkeypatch.setenv("CHAT_DAILY_LIMIT", "0")
    r = client.post(f"{API}/questions", headers=h, json=q)
    assert r.status_code == 429 and r.json()["code"] == "daily_limit"


# ------------------------------------------------------------------ việc đã làm tới đâu
@pytest.fixture
def claimed(client, login):
    """ORD-00047: việc đòi tiền đã lập và duyệt. Trả về hàm ghi J&T đã trả đủ."""
    h = login("u-018-acct")

    def post(path, **body):
        r = client.post(f"{API}{path}", headers=h, json=body)
        assert r.status_code < 300, r.text
        return r.json()
    post("/demo/reset")
    a = post(f"/findings/{ORDER}/draft", action_type="CLAIM_CARRIER", rule_text="")["action"]
    url = f"/actions/{a['action_id']}"
    post(f"{url}/approve", approver_id="u-018-acct", decision="approve")

    def paid():
        post(f"{url}/outcome", kind="executed", external_ref="JT-1")
        post("/demo/receipts", order_id=ORDER, kind="bank_credit", amount_vnd=a["amount_vnd"])
    yield paid
    post("/demo/reset")


def test_existing_task_gets_an_open_button_not_a_create_button(ask, claimed):
    q = "Việc gì cần làm trước?"
    r = ask(Script(("search_orders", {"status": "can_xu_ly"}), f"Làm {ORDER} trước."), q)
    t = next(t for t in r["tasks"] if t["order_id"] == ORDER)
    assert "action_type" not in t and t["step"] == "đã duyệt, chờ người làm" and t["action_id"]


def test_collected_order_is_no_longer_called_unpaid(ask, claimed):
    ctx = lambda: ToolContext(C().conn, "MCH-018", C().approvals)  # noqa: E731
    owed = _missing()
    claimed()
    o = TOOLS["get_order"].run(ctx(), {"order_id": ORDER})
    assert (o["missing_vnd"], o["settled_vnd"], o["days_overdue"]) == (0, owed, 0)
    bad = f"{ORDER}: J&T chưa nộp tiền về."
    r = ask(Script(("get_order", {"order_id": ORDER}), bad, bad), "Đơn này sao rồi?", order_id=ORDER)
    assert r["status"] == "SYSTEM_ONLY"
    listed = [x["order_id"] for x in TOOLS["search_orders"].run(ctx(), {"status": "can_xu_ly"})["orders"]]
    assert ORDER not in listed or all(TOOLS["get_order"].run(ctx(), {"order_id": x})["missing_vnd"] == 0
                                      for x in listed[listed.index(ORDER):] if ctx().finding(x)["priority"] == "P1")
