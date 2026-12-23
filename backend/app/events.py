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
AI_CHAT = "AI_CHAT"  # một lượt hỏi đáp; không ghi câu hỏi và câu trả lời
APPROVAL_REQUESTED = "APPROVAL_REQUESTED"
APPROVAL_COMPLETED = "APPROVAL_COMPLETED"
CONSENT_RECORDED = "CONSENT_RECORDED"
ACTION_STATUS_CHANGED = "ACTION_STATUS_CHANGED"
ACCESS_DENIED = "ACCESS_DENIED"
REQUEST_REJECTED = "REQUEST_REJECTED"  # đầu vào sai schema (422), vẫn ghi audit
EXTERNAL_SUBMITTED = "EXTERNAL_SUBMITTED"
DEMO_RESET = "DEMO_RESET"
FEE_VERSION_ADDED = "FEE_VERSION_ADDED"
FEE_SCHEDULE_CONFIRMED = "FEE_SCHEDULE_CONFIRMED"  # chủ shop xác nhận biểu phí, gồm cả các mức đang chờ
FEE_VERSION_VOIDED = "FEE_VERSION_VOIDED"
RUN_FINISHED = "RUN_FINISHED"  # một lần đối soát lại do người dùng bấm
APPROVAL_SETTING_CHANGED = "APPROVAL_SETTING_CHANGED"
CHANNEL_ADDED = "CHANNEL_ADDED"
STAFF_INVITED = "STAFF_INVITED"
SOURCE_CHANGED = "SOURCE_CHANGED"
SETUP_COMPLETED = "SETUP_COMPLETED"
DATA_IMPORTED = "DATA_IMPORTED"
SOURCE_SYNCED = "SOURCE_SYNCED"
AI_REVIEWED = "AI_REVIEWED"
TASK_ADDED = "TASK_ADDED"  # việc shop tự ghi
TASK_MOVED = "TASK_MOVED"
TASK_REMOVED = "TASK_REMOVED"
BANK_LEAD_MOVED = "BANK_LEAD_MOVED"  # cán bộ VPBank cập nhật tiến độ tư vấn; shop thấy trong nhật ký
OFFER_SENT = "OFFER_SENT"  # cán bộ VPBank gửi đề xuất dịch vụ tới chủ shop
OFFER_ANSWERED = "OFFER_ANSWERED"
CREDIT_LINKED = "CREDIT_LINKED"  # người dùng gắn một khoản tiền chưa rõ vào đơn
CREDIT_UNLINKED = "CREDIT_UNLINKED"
PERIOD_LOCKED = "PERIOD_LOCKED"
PERIOD_UNLOCKED = "PERIOD_UNLOCKED"
PARTNER_EVENT = "PARTNER_EVENT"  # tin từ ngân hàng, cổng, hãng giao

Handler = Callable[[str, str, "str | None", "str | None", dict], None]
Event = tuple[str, str, "str | None", "str | None", dict]  # cùng thứ tự tham số với Handler
BatchHandler = Callable[[list[Event]], None]


class EventBus:
    def __init__(self) -> None:
        self._subs: dict[str, list[Handler]] = defaultdict(list)
        self._batch: dict[Handler, BatchHandler] = {}

    def subscribe(self, event_type: str, handler: Handler, batch: BatchHandler | None = None) -> None:
        """`batch`: cách nhận cả lô một lần (nhật ký dùng để ghi 2.400 dòng trong một giao dịch)."""
        self._subs[event_type].append(handler)
        if batch:
            self._batch[handler] = batch

    def publish(self, event_type: str, *, actor: str, merchant_id: str | None, subject_id: str | None,
                payload: dict) -> None:
        for h in self._subs.get(event_type, []) + self._subs.get("*", []):
            h(event_type, actor, merchant_id, subject_id, payload)

    def publish_many(self, events: list[Event]) -> None:
        """Phát một lô sự kiện, giữ nguyên thứ tự. Bên nhận không có `batch` thì nhận từng sự kiện như publish()."""
        groups: dict[Handler, list[Event]] = {}
        for e in events:
            for h in self._subs.get(e[0], []) + self._subs.get("*", []):
                groups.setdefault(h, []).append(e)
        for h, evs in groups.items():
            if h in self._batch:
                self._batch[h](evs)
            else:
                for e in evs:
                    h(*e)
