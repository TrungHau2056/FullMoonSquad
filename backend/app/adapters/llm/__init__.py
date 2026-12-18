"""Registry nhà cung cấp LLM. Chọn bằng biến môi trường LLM_PROVIDER.

Thêm nhà cung cấp thật (ví dụ Amazon Bedrock hoặc Claude API):
  1. Viết class có name, model, complete(agent, system, payload, temperature) -> str
  2. Đăng ký vào PROVIDERS. Gateway, validator, agent spec giữ nguyên.
VPBank cần xác nhận môi trường LLM được phép dùng trước khi lên production.
"""
from __future__ import annotations

import os

from .anthropic_api import AnthropicLLM
from .claude_cli import ClaudeCliLLM
from .mock import MockLLM

PROVIDERS = {"mock": MockLLM, "claude-cli": ClaudeCliLLM, "anthropic": AnthropicLLM}


def make_provider(name: str):
    if name not in PROVIDERS:
        raise ValueError(f"LLM_PROVIDER không hỗ trợ: {name}. Có: {sorted(PROVIDERS)}")
    try:
        return PROVIDERS[name]()
    except Exception:
        # Trên web demo (LLM_FALLBACK=mock): chưa có khóa thì vẫn chạy bằng AI giả; GET /system cho biết đang dùng gì.
        if os.environ.get("LLM_FALLBACK") == "mock" and name != "mock":
            return MockLLM()
        raise
