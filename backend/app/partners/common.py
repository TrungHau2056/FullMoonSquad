from __future__ import annotations

import hmac
from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))


class BadSignature(Exception):
    """Chữ ký, token hoặc thời điểm gửi không hợp lệ. Không đọc nội dung."""


class BadPayload(Exception):
    """Chữ ký đúng nhưng nội dung thiếu trường hoặc sai kiểu."""


def same(a: str, b: str) -> bool:
    """So chữ ký với thời gian không đổi."""
    return hmac.compare_digest(a.encode(), b.encode())


def whole(value, *, minimum: int = 0) -> int:
    """Số nguyên đúng nghĩa: không nhận số thập phân, true/false hay chuỗi rỗng."""
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not str(value).lstrip("-").isascii() \
            or not str(value).lstrip("-").isdigit():
        raise BadPayload("không phải số nguyên")
    n = int(value)
    if n < minimum:
        raise BadPayload("số nhỏ hơn mức cho phép")
    return n


def text(value, *, limit: int = 500, required: bool = True) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str) or (required and not value) or len(value) > limit:
        raise BadPayload("chuỗi không hợp lệ")
    return value


def iso_to_vn(value: str) -> str:
    """2026-07-15T04:49:47.811Z → 2026-07-15T11:49:47+07:00"""
    try:
        at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise BadPayload("thời gian không hợp lệ") from e
    if at.tzinfo is None:
        raise BadPayload("thời gian thiếu múi giờ")
    return at.astimezone(VN_TZ).isoformat(timespec="seconds")
