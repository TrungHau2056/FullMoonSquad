"""Adapter LLM thật: lỗi gọi mô hình phải rơi về kết quả rule, không làm hỏng luồng."""
import json
import subprocess

import pytest

from app.adapters.llm import claude_cli
from app.adapters.llm.claude_cli import ClaudeCliError, ClaudeCliLLM
from app.ai_gateway.gateway import AIGateway, GatewayBlocked


class Boom:
    name, model = "boom", "boom-1"

    def complete(self, **_):
        raise TimeoutError("hết giờ")


def test_provider_error_becomes_gateway_blocked(client):  # client: dựng kho (vault) trước khi quét PII
    with pytest.raises(GatewayBlocked) as e:
        AIGateway(Boom()).run("advisor", "MCH-018", {"RULE_OUTPUT": {"merchant_id": "MCH-018"}})
    assert e.value.reason == "llm_unavailable"


def _fake_run(stdout, code=0):
    def run(cmd, **kw):
        assert "--tools" in cmd and cmd[cmd.index("--tools") + 1] == ""  # không tool nào
        assert "BEGIN_INPUT" in kw["input"]  # payload qua stdin, không trên dòng lệnh
        assert "ANTHROPIC_API_KEY" not in kw["env"] and "CLAUDECODE" not in kw["env"]
        return subprocess.CompletedProcess(cmd, code, stdout=stdout, stderr="lỗi")
    return run


def test_claude_cli_strips_fence_and_isolates(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(claude_cli.subprocess, "run",
                        _fake_run(json.dumps({"is_error": False, "result": "```json\n{\"a\": 1}\n```"})))
    out = ClaudeCliLLM(binary="claude").complete(agent="advisor", system="s", payload={"k": 1}, temperature=0.1)
    assert json.loads(out) == {"a": 1}


def test_claude_cli_error_raises(monkeypatch):
    monkeypatch.setattr(claude_cli.subprocess, "run", _fake_run("", code=1))
    with pytest.raises(ClaudeCliError):
        ClaudeCliLLM(binary="claude").complete(agent="advisor", system="s", payload={}, temperature=0.1)


# ---------------------------------------------------------------- Claude API (client giả, không gọi mạng)
from types import SimpleNamespace  # noqa: E402

from app.adapters.llm.anthropic_api import AnthropicLLM, AnthropicLLMError  # noqa: E402


class FakeClient:
    def __init__(self, stop_reason="end_turn", text='{"a": 1}'):
        self.calls = []
        resp = SimpleNamespace(stop_reason=stop_reason, model="claude-opus-5-5",
                               content=[SimpleNamespace(type="thinking", thinking=""),
                                        SimpleNamespace(type="text", text=f"```json\n{text}\n```")])
        create = SimpleNamespace(create=lambda **kw: (self.calls.append(kw), resp)[1])
        self.beta = SimpleNamespace(messages=create)
        self.messages = create


def test_anthropic_adapter_request_shape(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_FALLBACKS", raising=False)
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-opus-5-5")
    fake = FakeClient()
    llm = AnthropicLLM(client=fake)
    assert json.loads(llm.complete(agent="advisor", system="SYS", payload={"k": 1}, temperature=0.1)) == {"a": 1}
    kw = fake.calls[0]
    assert kw["system"] == "SYS" and "BEGIN_INPUT" in kw["messages"][0]["content"]
    assert "temperature" not in kw and "tools" not in kw  # Claude 5 không nhận temperature; không cấp tool
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]


def test_anthropic_adapter_refusal_raises():
    with pytest.raises(AnthropicLLMError):
        AnthropicLLM(client=FakeClient(stop_reason="refusal")).complete(agent="advisor", system="s", payload={}, temperature=0)


def test_anthropic_adapter_needs_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(AnthropicLLMError):
        AnthropicLLM()


def test_anthropic_adapter_haiku_skips_effort_and_fallbacks(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-haiku-4-5")
    fake = FakeClient()
    AnthropicLLM(client=fake).complete(agent="advisor", system="s", payload={}, temperature=0)
    kw = fake.calls[0]
    assert kw["model"] == "claude-haiku-4-5"
    assert "output_config" not in kw and "fallbacks" not in kw and "betas" not in kw


def test_advisor_may_cite_the_unsaved_candidate_action_id(client, login):
    """Bản nháp cho hành động chưa lưu: AI trích mã ACT-… của chính nó không bị coi là bản ghi lạ."""
    from app.api.main import C
    from app.validator.validator import ValidationContext
    seen = {}
    orig = ValidationContext.__init__

    def spy(self, *a, **kw):
        orig(self, *a, **kw)
        seen["refs"] = self.known_refs
    ValidationContext.__init__ = spy
    try:
        C().runner.run("advisor", "MCH-018", "ORD-F1818", "u-018-acct",
                       action=dict(action_id="ACT-ORD-F1818-9", action_type="PROVIDER_REQUEST", label="x",
                                   amount_vnd=247500, owner="payment_ops", recipient=None, required_approvals=1))
    finally:
        ValidationContext.__init__ = orig
    assert "ACT-ORD-F1818-9" in seen["refs"]


def test_converse_streams_text_and_keeps_usage():
    from types import SimpleNamespace as N
    from app import telemetry
    from app.adapters.llm.anthropic_api import AnthropicLLM

    block = N(type="text", text="Xin chào", to_dict=lambda: {"type": "text", "text": "Xin chào"})
    final = N(content=[block], stop_reason="end_turn", model="claude-sonnet-5-5", usage=N(input_tokens=3, output_tokens=2))

    class Stream:
        text_stream, request_id = ["Xin ", "chào"], "req_stream"
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self): return final

    client = N(messages=N(stream=lambda **kw: Stream()))
    client.with_options = lambda **kw: client
    got = []
    out = AnthropicLLM(client=client).converse(system="s", messages=[], tools=[], on_text=got.append)
    assert got == ["Xin ", "chào"] and out["text"] == "Xin chào"
    assert telemetry.llm_usage()["provider_request_id"] == "req_stream" and telemetry.llm_usage()["output_tokens"] == 2


def test_drafting_uses_low_effort_and_one_bounded_call(monkeypatch):
    """Người dùng chờ tin: advisor nghĩ ít hơn, có hạn giờ thì SDK không tự gọi lại. Investigator giữ mức cũ."""
    for k in ("ANTHROPIC_EFFORT", "ANTHROPIC_DRAFT_EFFORT"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    fake, options = FakeClient(), []
    fake.with_options = lambda **kw: (options.append(kw), fake)[1]
    llm = AnthropicLLM(client=fake)
    llm.complete(agent="advisor", system="s", payload={}, temperature=0, timeout_s=12.5)
    llm.complete(agent="investigator", system="s", payload={}, temperature=0)
    assert [c["output_config"]["effort"] for c in fake.calls] == ["low", "high"]
    assert options == [dict(timeout=12.5, max_retries=0)]


@pytest.mark.parametrize("budget_s, calls", [(1, 1), (60, 2)])
def test_runner_does_not_rewrite_when_time_is_up(client, budget_s, calls):
    """Tin trượt kiểm tra: còn giờ thì viết lại một lần, hết giờ thì dừng và trả về kết quả rule."""
    from app.agents.runner import drive
    from app.api.main import C

    c = C()
    row = c.conn.execute("select merchant_id, order_id from findings where root_cause_code = 'COD_NOT_REMITTED'").fetchone()
    run = drive(c.approvals.runner.steps("advisor", row[0], row[1], "u-test", simulate="wrong_amount", budget_s=budget_s))
    assert run["status"] == "NEEDS_REVIEW" and len(run["attempts"]) == calls
