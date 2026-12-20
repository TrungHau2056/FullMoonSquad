"""SePay: báo biến động số dư ngân hàng. Tài liệu: developer.sepay.vn/en/sepay-webhooks (tich-hop-webhook, xac-thuc)."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime

from .common import BadPayload, BadSignature, same, text, whole

WINDOW_SECONDS = 300  # theo code mẫu của SePay; phần chữ của tài liệu không nêu con số này
OK = {"success": True}  # SePay chỉ coi là đã nhận khi body đúng như vậy và HTTP 200/201


def sign(raw: bytes, timestamp: int, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), f"{timestamp}.".encode() + raw, hashlib.sha256).hexdigest()


def verify(raw: bytes, headers, secret: str, now: float) -> None:
    """Băm đúng chuỗi byte nhận được, không băm JSON đã đọc rồi ghi lại."""
    stamp = headers.get("x-sepay-timestamp") or ""
    if not (stamp.isascii() and stamp.isdigit() and len(stamp) <= 12) or abs(now - int(stamp)) > WINDOW_SECONDS:
        raise BadSignature
    if not secret or not same(headers.get("x-sepay-signature") or "", sign(raw, int(stamp), secret)):
        raise BadSignature


def parse(raw: bytes) -> dict:
    try:
        b = json.loads(raw)
    except ValueError as e:
        raise BadPayload("không phải JSON") from e
    if not isinstance(b, dict) or b.get("transferType") not in ("in", "out"):
        raise BadPayload("thiếu transferType")
    amount = whole(b.get("transferAmount"), minimum=1)
    try:
        day = datetime.strptime(text(b.get("transactionDate")), "%Y-%m-%d %H:%M:%S").date().isoformat()
    except ValueError as e:
        raise BadPayload("transactionDate sai định dạng") from e
    ref = text(b.get("referenceCode"), required=False)
    return dict(event_key=str(whole(b.get("id"))), statement_line_id=f"BNK-{whole(b.get('id')):06d}",
                bank_name=text(b.get("gateway")), account_no=text(b.get("accountNumber")), booking_date=day,
                value_date=day, amount_vnd=amount if b["transferType"] == "in" else -amount,
                balance_after_vnd=whole(b.get("accumulated")), description=text(b.get("content"), required=False),
                bank_ref=ref, end_to_end_id=ref if ref.startswith("E2E") else "")
