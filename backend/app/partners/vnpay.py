"""VNPAY: IPN báo kết quả thanh toán, phiên bản 2.1.0. Tài liệu: sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html.

Số tiền nhân 100, ngày dạng yyyyMMddHHmmss giờ Việt Nam. IPN không có phí: cột phí vẫn lấy từ báo cáo quyết toán.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime
from urllib.parse import quote_plus

from .common import VN_TZ, BadPayload, BadSignature, same, text, whole

REPLY = {"00": "Confirm Success", "01": "Order not found", "02": "Order already confirmed", "04": "invalid amount",
         "97": "Invalid signature", "99": "Unknow error"}  # đúng chữ trong tài liệu VNPAY
FAILURE = {"07": "RISK_REVIEW", "11": "TIMEOUT_AT_TERMINAL"}


def reply(code: str) -> dict:
    return dict(RspCode=code, Message=REPLY[code])


def _enc(v: str) -> str:
    return quote_plus(str(v)).replace("~", "%7E")  # giống urlencode của PHP trong code mẫu


def sign(params: dict[str, str], secret: str) -> str:
    """HMAC-SHA512 trên các tham số vnp_, xếp theo tên, bỏ chính chữ ký."""
    data = "&".join(f"{_enc(k)}={_enc(v)}" for k, v in sorted(params.items())
                    if k.startswith("vnp_") and k not in ("vnp_SecureHash", "vnp_SecureHashType"))
    return hmac.new(secret.encode(), data.encode(), hashlib.sha512).hexdigest()


def verify(params: dict[str, str], secret: str) -> None:
    if not secret or not same(params.get("vnp_SecureHash", "").lower(), sign(params, secret)):
        raise BadSignature


def status_of(response: str, transaction: str) -> str:
    """Thành công chỉ khi CẢ HAI mã là 00. Hai trang tài liệu của VNPAY ghi khác nhau (|| và &&), chọn cách chặt hơn."""
    if response == transaction == "00":
        return "success"
    if "07" in (response, transaction):
        return "held"
    return "pending" if "00" in (response, transaction) else "failed"


def parse(params: dict[str, str]) -> dict:
    amount = whole(params.get("vnp_Amount"))
    if amount % 100:
        raise BadPayload("vnp_Amount không chia hết cho 100")
    ref = text(params.get("vnp_TxnRef"))
    m = re.fullmatch(r"PAY([0-9A-Z]+)", ref)  # merchant gửi mã thanh toán của mình làm vnp_TxnRef
    response, transaction = text(params.get("vnp_ResponseCode")), text(params.get("vnp_TransactionStatus"))
    paid_at = ""
    if params.get("vnp_PayDate"):
        try:
            paid_at = datetime.strptime(params["vnp_PayDate"], "%Y%m%d%H%M%S").replace(tzinfo=VN_TZ).isoformat()
        except ValueError as e:
            raise BadPayload("vnp_PayDate sai định dạng") from e
    status = status_of(response, transaction)
    return dict(event_key=f"{ref}:{transaction}", payment_id=f"PAY-{m[1]}" if m else ref,
                terminal=text(params.get("vnp_TmnCode")),
                provider_txn_id=f"TXN-{whole(params.get('vnp_TransactionNo')):06d}", status=status,
                amount_vnd=amount // 100, completed_at=paid_at, description=text(params.get("vnp_OrderInfo")),
                failure_reason="" if status == "success" else FAILURE.get(response, f"VNPAY_{response}"))
