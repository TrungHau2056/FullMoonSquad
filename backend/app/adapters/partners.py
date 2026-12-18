"""Mock API bên ngoài (hãng vận chuyển, cổng thanh toán, sàn, hệ thống kế toán).

Chỉ nhận hồ sơ đã đủ chữ ký, do người bấm Gửi (ApprovalService kiểm). Agent không có tham chiếu tới module này.
Thay bằng tích hợp thật: viết adapter khác cùng interface PartnerGateway.submit().
"""
from __future__ import annotations

import uuid
from datetime import datetime

from ..audit.log import VN_TZ


class MockPartners:
    def __init__(self) -> None:
        self.inbox: list[dict] = []

    def submit(self, *, partner: str, kind: str, payload: dict) -> dict:
        receipt = dict(receipt_id=f"EXT-{uuid.uuid4().hex[:8]}", partner=partner, kind=kind,
                       received_at=datetime.now(VN_TZ).isoformat(timespec="seconds"), status="RECEIVED")
        self.inbox.append(receipt | {"payload": payload})
        return receipt
