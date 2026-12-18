"""Adapter LLM gọi Claude qua lệnh `claude -p` (Claude Code CLI), dùng gói subscription đang đăng nhập.

Chỉ dùng TẠM cho prototype khi chưa có API key. Khi có key, thêm adapter Claude API và đổi LLM_PROVIDER;
gateway, validator, prompt giữ nguyên.

Cách gọi được khóa chặt để model chỉ làm đúng việc "nhận payload, trả JSON":
- --tools "" : không có tool nào (không đọc file, không chạy lệnh, không lên mạng).
- --strict-mcp-config không kèm config: không nạp MCP server nào.
- --disable-slash-commands, --no-session-persistence: không skill, không lưu phiên.
- --system-prompt-file: thay hẳn system prompt mặc định của Claude Code bằng prompt của agent.
- Chạy trong một thư mục tạm trống để không nạp CLAUDE.md hay memory của repo.
- Payload đi qua stdin, không nằm trên dòng lệnh (không lộ qua danh sách tiến trình).

Hạn chế: CLI không cho đặt temperature, nên tham số temperature của agent bị bỏ qua ở adapter này.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

# Biến môi trường khiến CLI con tưởng đang chạy lồng trong một phiên Claude Code khác.
_STRIP_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)

USER_TEMPLATE = (
    "Dữ liệu đầu vào (JSON) nằm giữa hai dòng BEGIN_INPUT và END_INPUT. "
    "Chỉ trả về đúng một đối tượng JSON theo schema trong system prompt, không thêm chữ nào khác.\n"
    "BEGIN_INPUT\n{body}\nEND_INPUT"
)


class ClaudeCliError(RuntimeError):
    pass


class ClaudeCliLLM:
    name = "claude-cli"

    def __init__(self, model: str | None = None, timeout_s: int | None = None, binary: str | None = None):
        self.model = model or os.environ.get("CLAUDE_CLI_MODEL", "sonnet")
        self.timeout_s = timeout_s or int(os.environ.get("CLAUDE_CLI_TIMEOUT", "180"))
        self.binary = binary or os.environ.get("CLAUDE_CLI_BIN") or shutil.which("claude")
        if not self.binary:
            raise ClaudeCliError("Không tìm thấy lệnh `claude`. Cài Claude Code và đăng nhập, hoặc đặt CLAUDE_CLI_BIN.")

    def _env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k not in _STRIP_ENV}
        # Ép dùng subscription đang đăng nhập, không lẫn sang API key nếu máy có đặt sẵn.
        env.pop("ANTHROPIC_API_KEY", None)
        return env

    def complete(self, *, agent: str, system: str, payload: dict, temperature: float) -> str:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        with tempfile.TemporaryDirectory(prefix="h4b-llm-") as tmp:
            sys_file = Path(tmp) / "system.md"
            sys_file.write_text(system, encoding="utf-8")
            cmd = [self.binary, "-p", "--output-format", "json", "--model", self.model,
                   "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
                   "--no-session-persistence", "--system-prompt-file", str(sys_file)]
            try:
                proc = subprocess.run(cmd, input=USER_TEMPLATE.format(body=body), capture_output=True,
                                      text=True, encoding="utf-8", cwd=tmp, env=self._env(),
                                      timeout=self.timeout_s)
            except subprocess.TimeoutExpired as e:
                raise ClaudeCliError(f"Claude CLI quá {self.timeout_s}s") from e
        if proc.returncode != 0:
            raise ClaudeCliError(f"Claude CLI lỗi (mã {proc.returncode}): {(proc.stderr or proc.stdout)[-500:]}")
        try:
            envelope = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise ClaudeCliError(f"Claude CLI trả về không phải JSON: {proc.stdout[:300]}") from e
        if envelope.get("is_error"):
            raise ClaudeCliError(f"Claude CLI báo lỗi: {str(envelope.get('result'))[:500]}")
        # Model đôi khi bọc JSON trong ```json ... ```; bỏ vỏ, phần còn lại để validator kiểm.
        return _FENCE.sub("", (envelope.get("result") or "").strip())
