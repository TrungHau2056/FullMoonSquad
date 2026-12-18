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


def test_provider_error_becomes_gateway_blocked():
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
