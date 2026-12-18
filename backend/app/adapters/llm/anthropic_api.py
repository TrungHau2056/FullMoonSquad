"""Adapter LLM gọi Claude API bằng SDK chính thức `anthropic`.

Cấu hình qua biến môi trường (đặt trong file .env ở thư mục gốc repo, file này không lên git):
  ANTHROPIC_API_KEY   khóa API (bắt buộc)
  ANTHROPIC_MODEL     mặc định claude-sonnet-5-5 (team chọn 18/12)
  ANTHROPIC_EFFORT    low | medium | high | xhigh | max, mặc định high (bỏ qua với Haiku 4.5, Sonnet 4.5)
  ANTHROPIC_FALLBACKS "default" để bật chuyển model phía server khi bị từ chối (chỉ Opus 5, Fable 5), "off" để tắt
  ANTHROPIC_TIMEOUT   giây, mặc định 120

Giống adapter claude-cli: không có tool nào, chỉ "nhận payload, trả JSON"; gateway, validator, prompt giữ nguyên.
Không gửi temperature: dòng Claude 5 không nhận tham số lấy mẫu (gửi là lỗi 400). Độ sâu suy nghĩ chỉnh bằng effort.
"""
from __future__ import annotations

import json
import os
import re

import anthropic

from .claude_cli import USER_TEMPLATE

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# effort không có trên Haiku 4.5 và Sonnet 4.5 (gửi là lỗi 400).
NO_EFFORT_PREFIXES = ("claude-haiku-4-5", "claude-sonnet-4-5")
# Chuyển model phía server khi bị từ chối: chỉ dòng Opus 5 và Fable 5.
FALLBACK_PREFIXES = ("claude-opus-5", "claude-fable-5")


class AnthropicLLMError(RuntimeError):
    pass


class AnthropicLLM:
    name = "anthropic"

    def __init__(self, client: anthropic.Anthropic | None = None):
        if client is None and not os.environ.get("ANTHROPIC_API_KEY"):
            raise AnthropicLLMError("Chưa có ANTHROPIC_API_KEY. Thêm vào file .env ở thư mục gốc repo.")
        self.model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.effort = os.environ.get("ANTHROPIC_EFFORT", "high")
        self.fallbacks = os.environ.get("ANTHROPIC_FALLBACKS", "default")
        self.client = client or anthropic.Anthropic(timeout=float(os.environ.get("ANTHROPIC_TIMEOUT", "120")),
                                                    max_retries=2)

    def complete(self, *, agent: str, system: str, payload: dict, temperature: float) -> str:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        params = dict(model=self.model, max_tokens=16000, system=system,
                      messages=[{"role": "user", "content": USER_TEMPLATE.format(body=body)}])
        if not self.model.startswith(NO_EFFORT_PREFIXES):
            params["output_config"] = {"effort": self.effort}
        if self.fallbacks != "off" and self.model.startswith(FALLBACK_PREFIXES):
            params |= dict(betas=[FALLBACK_BETA], fallbacks=self.fallbacks)
        try:
            if "betas" in params:
                resp = self.client.beta.messages.create(**params)
            else:
                resp = self.client.messages.create(**params)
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

        if resp.stop_reason == "refusal":
            raise AnthropicLLMError("Model từ chối trả lời")
        if resp.stop_reason == "max_tokens":
            raise AnthropicLLMError("Output bị cắt vì chạm max_tokens")
        self.last_served_model = resp.model  # model thực sự trả lời (khác self.model nếu đã chuyển fallback)
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        return _FENCE.sub("", text)
