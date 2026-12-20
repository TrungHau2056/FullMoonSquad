"""Trả kết quả theo dòng sự kiện (Server-Sent Events) khi client gửi `Accept: text/event-stream`."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Awaitable, Callable

from fastapi import Request
from fastapi.responses import StreamingResponse

from .. import telemetry
from ..chat.service import ChatError

MEDIA_TYPE = "text/event-stream"
Emit = Callable[[str, dict], None]
_RUNNING: set[asyncio.Task] = set()


def _pack(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def answer(request: Request, start: Callable[[Emit | None], Awaitable[dict]]):
    """`start(emit)` chạy việc và gọi `emit(tên, dữ liệu)` khi có tiến triển; kết quả cuối đi ở sự kiện `done`.

    Lỗi xảy ra trước sự kiện đầu tiên (hết lượt, chatbot tắt) vẫn là mã HTTP như bản JSON. Lỗi về sau đi ở sự kiện `error`.
    Người dùng đóng trang giữa chừng thì lượt hỏi vẫn chạy nốt, được lưu và được tính."""
    if MEDIA_TYPE not in request.headers.get("accept", ""):
        return await start(None)
    queue: asyncio.Queue = asyncio.Queue()

    async def run() -> None:
        try:
            queue.put_nowait(("done", await start(lambda event, data: queue.put_nowait((event, data)))))
        except ChatError as e:
            queue.put_nowait(("error", e))
        except Exception as e:  # noqa: BLE001 - đầu response đã gửi, không đổi được mã HTTP nữa
            telemetry.log("unhandled_error", logging.ERROR, path=request.url.path, error=type(e).__name__,
                          where=telemetry.where(e))
            queue.put_nowait(("error", ChatError(500, "internal_error", "Lỗi máy chủ. Bạn thử lại sau.")))

    task = asyncio.create_task(run())
    _RUNNING.add(task)  # giữ tham chiếu để task không bị dọn giữa chừng
    task.add_done_callback(_RUNNING.discard)
    first = await queue.get()
    if first[0] == "error":
        raise first[1]

    async def body():
        event, data = first
        while True:
            if event == "error":
                data = dict(status=data.status, code=data.code, detail=data.message) | data.ext
            yield _pack(event, data)
            if event in ("done", "error"):
                return
            event, data = await queue.get()

    return StreamingResponse(body(), media_type=MEDIA_TYPE,
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
