"""Event bus nội bộ (Observer). Các module phát sự kiện nghiệp vụ; audit log đăng ký nhận.

Tách "việc gì xảy ra" khỏi "ghi lại ở đâu": sau này có thể thêm subscriber gửi thông báo,
đẩy sang SIEM hay message queue mà không sửa module phát sự kiện.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable

# Tên sự kiện tối thiểu theo BRD 13.3 (+ truy cập bị từ chối)
FINDING_GENERATED = "FINDING_GENERATED"
AI_DRAFT = "AI_DRAFT"
AI_VALIDATION_FAILED = "AI_VALIDATION_FAILED"
APPROVAL_REQUESTED = "APPROVAL_REQUESTED"
APPROVAL_COMPLETED = "APPROVAL_COMPLETED"
CONSENT_RECORDED = "CONSENT_RECORDED"
ACTION_STATUS_CHANGED = "ACTION_STATUS_CHANGED"
ACCESS_DENIED = "ACCESS_DENIED"
REQUEST_REJECTED = "REQUEST_REJECTED"  # đầu vào sai schema (422), vẫn ghi audit
EXTERNAL_SUBMITTED = "EXTERNAL_SUBMITTED"

Handler = Callable[[str, str, "str | None", "str | None", dict], None]


class EventBus:
    def __init__(self) -> None:
        self._subs: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._subs[event_type].append(handler)

    def publish(self, event_type: str, *, actor: str, merchant_id: str | None, subject_id: str | None,
                payload: dict) -> None:
        for h in self._subs.get(event_type, []) + self._subs.get("*", []):
            h(event_type, actor, merchant_id, subject_id, payload)
