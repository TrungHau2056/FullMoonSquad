"""Shopee: hỏi chi tiết tiền của một đơn (v2.payment.get_escrow_detail).

CHƯA XÁC MINH với tài liệu chính thức (open.shopee.com không đọc được): tên trường và cách ký lấy từ hai SDK mã mở
congminh1254/shopee-sdk và ultramcu/go-shopee. Phải thử trên sandbox của Shopee trước khi dùng thật.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Callable

from .common import BadPayload, whole

ESCROW_PATH = "/api/v2/payment/get_escrow_detail"
Transport = Callable[[str, dict], dict]  # (đường dẫn, tham số query) → JSON trả về


def sign(partner_id: int, path: str, timestamp: int, access_token: str, shop_id: int, partner_key: str) -> str:
    base = f"{partner_id}{path}{timestamp}{access_token}{shop_id}"
    return hmac.new(partner_key.encode(), base.encode(), hashlib.sha256).hexdigest()


class ShopeeClient:
    """Phía mình gọi Shopee. `send` là lớp gọi mạng: bản mô phỏng truyền vào hàm của simulator."""

    def __init__(self, partner_id: int, partner_key: str, send: Transport, clock: Callable[[], float]):
        self.partner_id, self.partner_key, self.send, self.clock = partner_id, partner_key, send, clock

    def escrow_detail(self, shop_id: int, access_token: str, order_sn: str) -> dict:
        ts = int(self.clock())
        body = self.send(ESCROW_PATH, dict(
            partner_id=self.partner_id, timestamp=ts, access_token=access_token, shop_id=shop_id, order_sn=order_sn,
            sign=sign(self.partner_id, ESCROW_PATH, ts, access_token, shop_id, self.partner_key)))
        if body.get("error"):
            raise BadPayload("Shopee trả lỗi " + str(body["error"])[:40])
        return body["response"]


def parse(response: dict) -> dict[str, int]:
    """order_income → số tiền có dấu theo loại dòng quyết toán. Chỉ trả loại có tiền."""
    i = response.get("order_income") or {}

    def get(k: str) -> int:
        return whole(i.get(k, 0), minimum=-10**12)
    out = dict(platform_subsidy=get("voucher_from_shopee"), commission=-get("commission_fee"),
               payment_fee=-get("seller_transaction_fee"),
               withholding=-(get("withholding_vat_tax") + get("withholding_pit_tax")),
               shipping_fee=-(get("actual_shipping_fee") - get("buyer_paid_shipping_fee") - get("shopee_shipping_rebate")))
    # Không có trường "doanh thu hàng" riêng trong phần đã đọc được: suy ngược từ số thực nhận.
    return {"sale": get("escrow_amount") - sum(out.values())} | {k: v for k, v in out.items() if v}
