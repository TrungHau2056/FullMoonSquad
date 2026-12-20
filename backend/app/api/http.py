"""Quy ước HTTP dùng chung cho API v1.

- Lỗi: RFC 9457 Problem Details (`application/problem+json`), thêm `code` để máy đọc và `request_id`.
- Truy vết: nhận `X-Request-ID` (hoặc tự sinh) và W3C `traceparent`, trả lại trên mọi response.
- Ghi an toàn khi gửi lại: `Idempotency-Key` (IETF draft-ietf-httpapi-idempotency-key-header) cho các POST
  đổi trạng thái. Cùng khóa + cùng nội dung → trả lại đúng response cũ, không làm lại; khác nội dung → 422;
  yêu cầu trước còn đang chạy → 409.
- Danh sách: phân trang bằng con trỏ mờ `cursor` + `limit`, trả `{data, next_cursor}`.
- Tiền là số nguyên VND (ISO 4217, 0 chữ số thập phân), mỗi tài nguyên có `currency: "VND"`;
  thời điểm ISO 8601 có múi giờ +07:00.
"""
from __future__ import annotations

import base64
import hashlib
import inspect
import json
import re
import uuid
from datetime import datetime, timedelta
from typing import Awaitable, Callable

from fastapi import Request
from fastapi.responses import JSONResponse

from .. import db
from .. import repository as repo
from ..audit.log import VN_TZ

PROBLEM_BASE = "urn:fullmoonsquad:problem:"
TITLES = {
    400: "Yêu cầu không hợp lệ", 401: "Chưa xác thực", 403: "Không có quyền", 404: "Không tìm thấy",
    409: "Xung đột trạng thái", 422: "Không xử lý được nội dung", 429: "Gọi quá nhiều lần",
    500: "Lỗi máy chủ", 503: "Dịch vụ tạm thời không dùng được",
}
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
IDEM_KEY_RE = re.compile(r"^[\x21-\x7e]{8,128}$")


def request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    if rid:
        return rid
    given = request.headers.get("x-request-id") or ""
    rid = given if REQUEST_ID_RE.match(given) else uuid.uuid4().hex
    request.state.request_id = rid
    return rid


def problem(request: Request, status: int, code: str, detail: str, headers: dict | None = None,
            **extensions) -> JSONResponse:
    request.state.error_code = code  # cho dòng log của request
    body = dict(type=PROBLEM_BASE + code, title=TITLES.get(status, "Lỗi"), status=status, detail=detail,
                instance=request.url.path, code=code, request_id=request_id(request)) | extensions
    return JSONResponse(status_code=status, content=body, media_type="application/problem+json",
                        headers=headers or {})


class ProblemError(Exception):
    """Lỗi do route tự ném, đã có đủ thông tin để thành Problem Details."""

    def __init__(self, status: int, code: str, detail: str, headers: dict | None = None, **extensions):
        super().__init__(detail)
        self.status, self.code, self.detail, self.headers, self.extensions = status, code, detail, headers, extensions


# ------------------------------------------------------------------ Idempotency-Key
def _hash(method: str, path: str, body: bytes) -> str:
    return hashlib.sha256(method.encode() + b" " + path.encode() + b"\n" + body).hexdigest()


async def idempotent(request: Request, conn, user_id: str, run: Callable[[], tuple[int, object] | Awaitable[tuple[int, object]]],
                     required: bool = True) -> JSONResponse:
    key = request.headers.get("idempotency-key")
    if not key:
        if required:
            raise ProblemError(400, "idempotency_key_required",
                               "Thao tác này đổi trạng thái: gửi kèm header Idempotency-Key (8–128 ký tự).")
        status, body = run()
        return JSONResponse(status_code=status, content=body)
    if not IDEM_KEY_RE.match(key):
        raise ProblemError(400, "idempotency_key_invalid", "Idempotency-Key phải dài 8–128 ký tự in được.")
    body_hash = _hash(request.method, request.url.path, await request.body())
    mine = datetime.now(VN_TZ).isoformat(timespec="microseconds")
    with db.transaction(conn):  # giữ khóa trước khi chạy: gửi hai lần sát nhau thì chỉ một lần được chạy
        old = repo.idem_get(conn, user_id, key)
        if old and old["status"] == 0 and _stale(old["created_at"]):
            repo.idem_release(conn, user_id, key, old["created_at"])
            old = None
        if not old:
            repo.idem_reserve(conn, user_id, key, request.method, request.url.path, body_hash, mine)
    if old:
        if old["body_hash"] != body_hash:
            raise ProblemError(422, "idempotency_key_reused",
                               "Idempotency-Key này đã dùng cho một yêu cầu khác. Dùng khóa mới cho yêu cầu mới.")
        if old["status"] == 0:
            raise ProblemError(409, "idempotency_in_progress", "Yêu cầu này đang được xử lý, chờ vài giây rồi gửi lại.",
                               {"Retry-After": "5"})
        return JSONResponse(status_code=old["status"], content=old["response"], headers={"Idempotent-Replayed": "true"})
    done = False
    try:
        out = run()
        status, body = await out if inspect.isawaitable(out) else out
        done = 200 <= status < 300
        if done:
            with db.transaction(conn):
                repo.idem_finish(conn, user_id, key, status, body)
    finally:
        if not done:
            with db.transaction(conn):
                repo.idem_release(conn, user_id, key, mine)
    return JSONResponse(status_code=status, content=body)


def _stale(created_at: str) -> bool:
    """Lượt giữ khóa đã chết: máy chủ dừng giữa chừng. Một request không sống quá 120 giây (vercel.json)."""
    return datetime.now(VN_TZ) - datetime.fromisoformat(created_at) > timedelta(seconds=180)


# ------------------------------------------------------------------ phân trang
def _enc(key) -> str:
    return base64.urlsafe_b64encode(json.dumps(key, ensure_ascii=False).encode()).decode().rstrip("=")


def _dec(cursor: str):
    try:
        key = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if isinstance(key, list):
            return key
    except (ValueError, RecursionError):
        pass
    raise ProblemError(400, "cursor_invalid", "Con trỏ phân trang không hợp lệ.")


def cursor_seq(cursor: str | None) -> int | None:
    """Con trỏ của danh sách xếp theo seq giảm dần (khóa là (-seq,)) → seq để lọc ngay trong SQL."""
    if not cursor:
        return None
    key = _dec(cursor)
    if not (isinstance(key, list) and len(key) == 1 and type(key[0]) is int and abs(key[0]) < 2**63):
        raise ProblemError(400, "cursor_invalid", "Con trỏ phân trang không hợp lệ.")
    return -key[0]


def paginate(items: list[dict], sort_key: Callable[[dict], tuple], limit: int, cursor: str | None) -> dict:
    """Phân trang theo khóa sắp xếp (keyset): ổn định khi danh sách thay đổi giữa hai trang."""
    rows = sorted(items, key=sort_key)
    if cursor:
        after = tuple(_dec(cursor))
        try:
            rows = [r for r in rows if tuple(sort_key(r)) > after]
        except TypeError:  # khóa của danh sách khác
            raise ProblemError(400, "cursor_invalid", "Con trỏ phân trang không hợp lệ.")
    page = rows[:limit]
    nxt = _enc(list(sort_key(page[-1]))) if len(rows) > limit else None
    return dict(data=page, next_cursor=nxt, limit=limit)
