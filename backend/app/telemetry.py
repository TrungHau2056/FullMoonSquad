"""Log kỹ thuật: mỗi sự kiện một dòng JSON ra stdout (Vercel Logs, docker logs, journald đều đọc được).

Khác với nhật ký nghiệp vụ (audit/log.py):
- Audit trả lời "ai quyết định gì, dựa vào chứng từ nào", lưu trong kho, có chuỗi băm.
- Log này trả lời "request nào chậm, lỗi ở đâu, AI tốn bao nhiêu token", không lưu trong kho.
Hai bên nối nhau bằng request_id.

Không ghi: nội dung request, query string, prompt, câu trả lời của AI, token đăng nhập, khóa API, lời của exception
(có thể chứa dữ liệu khách). Chỉ ghi mã, số đo và tên loại lỗi.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import traceback
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Iterator

VN_TZ = timezone(timedelta(hours=7))
_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_llm_usage: ContextVar[dict | None] = ContextVar("llm_usage", default=None)


class _Stdout(logging.Handler):
    """Ghi ra sys.stdout hiện tại. Lỗi ghi log không được làm hỏng request."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            sys.stdout.write(record.getMessage() + "\n")
            sys.stdout.flush()
        except Exception:  # noqa: BLE001
            pass


logger = logging.getLogger("fms")
if not logger.handlers:
    logger.addHandler(_Stdout())
    logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
    logger.propagate = False


def log(event: str, level: int = logging.INFO, **fields) -> None:
    if not logger.isEnabledFor(level):
        return
    row = dict(ts=datetime.now(VN_TZ).isoformat(timespec="milliseconds"), level=logging.getLevelName(level), event=event,
               request_id=current_request_id()) | fields
    # ASCII để console Windows không lỗi bảng mã; bỏ trường rỗng cho dòng log gọn.
    logger.log(level, "%s", json.dumps({k: v for k, v in row.items() if v is not None}, default=str))


def current_request_id() -> str | None:
    return _request_id.get()


@contextmanager
def request_scope(request_id: str) -> Iterator[None]:
    """Trong khối này, mọi dòng log và mọi dòng audit đều mang request_id."""
    tok = _request_id.set(request_id)
    try:
        yield
    finally:
        _request_id.reset(tok)


def ms_since(start: float) -> int:
    return round((perf_counter() - start) * 1000)


def where(e: BaseException) -> str | None:
    """Chỗ phát sinh lỗi trong code của mình (file:dòng hàm), không kèm lời lỗi."""
    frames = traceback.extract_tb(e.__traceback__)
    own = [f for f in frames if f"{os.sep}app{os.sep}" in f.filename and "site-packages" not in f.filename]
    f = (own or frames or [None])[-1]
    return f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" if f else None


# ------------------------------------------------------------------ số đo một lần gọi model
def begin_llm_call() -> None:
    _llm_usage.set(None)


def record_llm_usage(**fields) -> None:
    """Adapter gọi ngay khi có phản hồi, kể cả phản hồi bị loại sau đó (từ chối, bị cắt): các lần này vẫn tốn token."""
    _llm_usage.set({k: v for k, v in fields.items() if v is not None})


def llm_usage() -> dict:
    return _llm_usage.get() or {}
