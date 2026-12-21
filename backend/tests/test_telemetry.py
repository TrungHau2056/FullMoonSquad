"""Log kỹ thuật JSON, request_id nối log với audit, số đo gọi AI và trang trace."""
import json
import logging
import uuid
from types import SimpleNamespace

import pytest

from app import telemetry
from app.adapters.llm.anthropic_api import AnthropicLLM, AnthropicLLMError
from app.agents.specs import AGENTS
from app.ai_gateway.gateway import AIGateway, GatewayBlocked
from app.api.main import C


@pytest.fixture()
def lines():
    rows = []

    class Sink(logging.Handler):
        def emit(self, record):
            rows.append(json.loads(record.getMessage()))
    sink = Sink()
    telemetry.logger.addHandler(sink)
    yield rows
    telemetry.logger.removeHandler(sink)


def _of(rows, event):
    return [x for x in rows if x["event"] == event]


def test_request_line_has_id_user_status_and_no_query(client, login, lines):
    rid = uuid.uuid4().hex
    headers = login("u-018-acct")
    lines.clear()  # lần đăng nhập đầu tiên cũng ghi một dòng request
    client.get("/api/v1/audit", headers=headers | {"X-Request-ID": rid}, params={"subject": "bi-mat"})
    row, = _of(lines, "request")
    assert row["request_id"] == rid and row["status"] == 200 and row["path"] == "/api/v1/audit"
    assert row["user_id"] == "u-018-acct" and row["merchant_id"] == "MCH-018" and row["duration_ms"] >= 0
    assert "bi-mat" not in json.dumps(lines)


def test_error_code_is_logged_and_health_is_quiet(client, login, lines):
    client.get("/api/v1/health")
    assert lines == []
    client.get("/api/v1/me")
    client.get("/api/v1/findings/ORD-99999", headers=login("u-018-acct"))
    assert [(x["status"], x["code"], x["level"]) for x in _of(lines, "request")] == [
        (401, "unauthenticated", "WARNING"), (404, "not_found", "WARNING")]


def test_phone_in_path_is_masked(client, login, lines):
    client.get("/api/v1/findings/0912345678", headers=login("u-018-acct"))
    assert "0912345678" not in json.dumps(lines)


def test_unhandled_error_returns_id_and_hides_message(client, login, lines, monkeypatch):
    def boom(*_):
        raise RuntimeError("khách Nguyễn Văn A 0912345678")
    monkeypatch.setattr("app.api.main.order_trace", boom)
    r = client.get("/api/v1/findings/ORD-F1818/trace", headers=login("u-018-acct"))
    assert r.status_code == 500 and r.json()["code"] == "internal_error"
    err, = _of(lines, "unhandled_error")
    assert err["request_id"] == r.json()["request_id"] == r.headers["x-request-id"] and err["error"] == "RuntimeError"
    assert "0912345678" not in json.dumps(lines) + r.text


def test_ai_run_is_traceable_from_log_to_audit_to_trace(client, login, lines):
    h, rid = login("u-018-acct"), uuid.uuid4().hex
    run = client.post("/api/v1/ai/advisor/run", json={"order_id": "ORD-F1818", "simulate": "wrong_amount"},
                      headers=h | {"X-Request-ID": rid}).json()
    assert run["request_id"] == rid and len(run["attempts"]) == 2
    assert len(_of(lines, "ai_call")) == 2 and {x["request_id"] for x in lines} == {rid}
    assert [x["ok"] for x in _of(lines, "ai_validation")] == [False, False]
    t = client.get("/api/v1/findings/ORD-F1818/trace", headers=h).json()
    mine = [s for s in t["steps"] if s["request_id"] == rid]
    assert [s["event_type"] for s in mine] == ["AI_VALIDATION_FAILED", "AI_VALIDATION_FAILED", "AI_DRAFT"]
    assert mine[-1]["ai_run"]["run_id"] == run["run_id"] and mine[-1]["ai_run"]["attempts"][0]["duration_ms"] >= 0
    assert t["steps"][0]["event_type"] == "FINDING_GENERATED" and t["steps"][0]["request_id"] is None
    assert [s["seq"] for s in t["steps"]] == sorted(s["seq"] for s in t["steps"])
    assert client.get("/api/v1/audit/verify", headers=h).json()["checked"] > 0


def test_trace_is_isolated_by_merchant(client, login):
    assert client.get("/api/v1/findings/ORD-F1818/trace", headers=login("u-011-owner")).status_code == 403
    assert client.get("/api/v1/findings/ORD-F1818/trace").status_code == 401
    assert "Dòng thời gian của đơn" in client.get("/trace").text


def test_startup_audit_rows_have_no_request_id(client):
    rows = C().conn.execute("SELECT payload FROM audit_log WHERE event_type = 'FINDING_GENERATED'").fetchall()
    assert rows and all("request_id" not in json.loads(r[0]) for r in rows)


# ---------------------------------------------------------------- số đo từ Claude API (client giả, không gọi mạng)
def _claude(stop_reason="end_turn"):
    resp = SimpleNamespace(stop_reason=stop_reason, model="claude-sonnet-5-5", _request_id="req_1",
                           content=[SimpleNamespace(type="text", text='{"a": 1}')],
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20, cache_read_input_tokens=0,
                                                 cache_creation_input_tokens=None))
    return AnthropicLLM(client=SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: resp)))


def test_gateway_logs_tokens_and_cache_hit_costs_nothing(lines, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    gw = AIGateway(_claude())
    first, second = gw.run("advisor", "MCH-018", {}), gw.run("advisor", "MCH-018", {})
    assert first.usage["input_tokens"] == 100 and first.usage["provider_request_id"] == "req_1"
    assert second.cached and second.usage == {}
    a, b = _of(lines, "ai_call")
    assert a["output_tokens"] == 20 and a["provider_request_id"] == "req_1" and "output_tokens" not in b
    assert AGENTS["advisor"].system_prompt[:40] not in json.dumps(lines, ensure_ascii=False)


def test_truncated_answer_still_counts_tokens(lines, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    with pytest.raises(GatewayBlocked) as e:
        AIGateway(_claude("max_tokens")).run("advisor", "MCH-018", {})
    assert e.value.call["usage"]["output_tokens"] == 20 and e.value.call["error"] == AnthropicLLMError.__name__
    row, = _of(lines, "ai_call")
    assert row["ok"] is False and row["stop_reason"] == "max_tokens" and row["level"] == "ERROR"


def test_startup_is_logged(client, lines, monkeypatch):
    from app.api import main
    c = C()
    monkeypatch.setattr(main, "STATE", {})
    monkeypatch.setattr(main.container, "build", lambda reset: c)  # không dựng lại kho đang dùng chung
    main._ensure_state()
    row, = _of(lines, "startup")
    assert row["findings"] > 0 and row["provider"] == "mock" and "request_id" not in row
