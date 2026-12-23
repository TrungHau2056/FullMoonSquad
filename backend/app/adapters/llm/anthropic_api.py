"""Adapter LLM gọi Claude API bằng SDK chính thức `anthropic`.

Cấu hình qua biến môi trường (đặt trong file .env ở thư mục gốc repo, file này không lên git):
  ANTHROPIC_API_KEY   khóa API (bắt buộc)
  ANTHROPIC_MODEL     mặc định claude-sonnet-5-5 (team chọn 18/12)
  ANTHROPIC_EFFORT    low | medium | high | xhigh | max, mặc định high (bỏ qua với Haiku 4.5, Sonnet 4.5)
  ANTHROPIC_DRAFT_EFFORT  độ sâu suy nghĩ riêng cho soạn tin (advisor), mặc định low (người dùng đang chờ)
  ANTHROPIC_FALLBACKS "default" để bật chuyển model phía server khi bị từ chối (chỉ Opus 5, Fable 5), "off" để tắt
  ANTHROPIC_TIMEOUT   giây, mặc định 120

  CHAT_EFFORT         độ sâu suy nghĩ riêng cho hỏi đáp, mặc định low (người dùng đang chờ)

complete(): nhận payload, trả JSON, không có tool nào. converse(): hội thoại có hàm tra cứu chỉ đọc cho chatbot.
Không gửi temperature: dòng Claude 5 không nhận tham số lấy mẫu (gửi là lỗi 400). Độ sâu suy nghĩ chỉnh bằng effort.
"""
from __future__ import annotations

import json
import os
import re

import anthropic

from ... import telemetry
from .claude_cli import USER_TEMPLATE

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# effort không có trên Haiku 4.5 và Sonnet 4.5 (gửi là lỗi 400).
NO_EFFORT_PREFIXES = ("claude-haiku-4-5", "claude-sonnet-4-5")
# Chuyển model phía server khi bị từ chối: chỉ dòng Opus 5 và Fable 5.
FALLBACK_PREFIXES = ("claude-opus-5", "claude-fable-5")


USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


class AnthropicLLMError(RuntimeError):
    pass


class AnthropicLLM:
    name = "anthropic"
    takes_timeout = True  # complete() nhận timeout_s

    def __init__(self, client: anthropic.Anthropic | None = None):
        if client is None and not os.environ.get("ANTHROPIC_API_KEY"):
            raise AnthropicLLMError("Chưa có ANTHROPIC_API_KEY. Thêm vào file .env ở thư mục gốc repo.")
        self.model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.effort = os.environ.get("ANTHROPIC_EFFORT", "high")
        self.draft_effort = os.environ.get("ANTHROPIC_DRAFT_EFFORT", "low")
        self.chat_effort = os.environ.get("CHAT_EFFORT", "low")
        self.fallbacks = os.environ.get("ANTHROPIC_FALLBACKS", "default")
        self.client = client or anthropic.Anthropic(timeout=float(os.environ.get("ANTHROPIC_TIMEOUT", "120")),
                                                    max_retries=2)

    def complete(self, *, agent: str, system: str, payload: dict, temperature: float, timeout_s: float | None = None) -> str:
        """`timeout_s`: người dùng đang chờ, nên chỉ gọi một lần trong khoảng đó và SDK không tự gọi lại."""
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        params = dict(model=self.model, max_tokens=16000, system=system,
                      messages=[{"role": "user", "content": USER_TEMPLATE.format(body=body)}])
        if not self.model.startswith(NO_EFFORT_PREFIXES):
            params["output_config"] = {"effort": self.draft_effort if agent.startswith("advisor") else self.effort}
        client = self.client if timeout_s is None else self.client.with_options(timeout=timeout_s, max_retries=0)
        resp = self._create(client, params)
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        return _FENCE.sub("", text)

    def converse(self, *, system: str, messages: list[dict], tools: list[dict], on_text=None) -> dict:
        """Một bước hội thoại. Vòng lặp do chat/service.py điều khiển vì mỗi bước phải quét PII và kiểm câu trả lời.
        Có `on_text` thì nhận phản hồi theo luồng và gọi on_text(đoạn chữ) ngay khi có."""
        params = dict(model=self.model, max_tokens=8000, system=system, messages=messages, tools=tools,
                      cache_control={"type": "ephemeral"})
        if not self.model.startswith(NO_EFFORT_PREFIXES):
            params["output_config"] = {"effort": self.chat_effort}
        resp = self._create(self.client.with_options(timeout=60.0, max_retries=1), params, on_text)
        return dict(content=[b.to_dict() for b in resp.content],
                    text="".join(b.text for b in resp.content if b.type == "text").strip(),
                    tool_calls=[dict(id=b.id, name=b.name, input=b.input) for b in resp.content if b.type == "tool_use"])

    def _create(self, client: anthropic.Anthropic, params: dict, on_text=None):
        if self.fallbacks != "off" and self.model.startswith(FALLBACK_PREFIXES):
            params = params | dict(betas=[FALLBACK_BETA], fallbacks=self.fallbacks)
        messages = client.beta.messages if "betas" in params else client.messages
        stream_request_id = None
        try:
            if on_text:
                with messages.stream(**params) as stream:
                    for piece in stream.text_stream:
                        on_text(piece)
                    resp, stream_request_id = stream.get_final_message(), stream.request_id
            else:
                resp = messages.create(**params)
        except anthropic.AuthenticationError as e:
            raise AnthropicLLMError("API key không hợp lệ") from e
        except anthropic.NotFoundError as e:
            raise AnthropicLLMError(f"Không có model {self.model}") from e
        except anthropic.RateLimitError as e:
            raise AnthropicLLMError("Hết hạn mức gọi API, thử lại sau") from e
        except anthropic.APIStatusError as e:
            raise AnthropicLLMError(f"Claude API lỗi {e.status_code} (request {e.request_id})") from e
        except anthropic.APIConnectionError as e:
            raise AnthropicLLMError("Không kết nối được Claude API") from e

        usage = getattr(resp, "usage", None)
        telemetry.record_llm_usage(served_model=resp.model, stop_reason=resp.stop_reason,
                                   provider_request_id=getattr(resp, "_request_id", None) or stream_request_id,
                                   **{k: getattr(usage, k, None) for k in USAGE_FIELDS})
        if resp.stop_reason == "refusal":
            raise AnthropicLLMError("Model từ chối trả lời")
        if resp.stop_reason == "max_tokens":
            raise AnthropicLLMError("Output bị cắt vì chạm max_tokens")
        self.last_served_model = resp.model  # model thực sự trả lời (khác self.model nếu đã chuyển fallback)
        return resp
