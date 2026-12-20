"""GHN: webhook đổi trạng thái đơn giao và báo đã chuyển COD.

Tài liệu: developer.ghn.vn/en/docs/webhook/callback-order-status.

GHN không ký webhook: xác thực bằng header bí mật tự đặt trong trang cấu hình của GHN. Không có API phiên chuyển COD.
"""
from __future__ import annotations

import json

from .common import BadPayload, BadSignature, iso_to_vn, same, text, whole

TOKEN_HEADER = "X-FMS-Webhook-Token"
TYPES = {"create", "switch_status", "update_weight", "update_cod", "update_fee", "update_payment_type", "cod",
         "update_partial_return"}


def verify(headers, token: str) -> None:
    if not token or not same(headers.get(TOKEN_HEADER.lower()) or "", token):
        raise BadSignature


def parse(raw: bytes) -> dict:
    try:
        b = json.loads(raw)
    except ValueError as e:
        raise BadPayload("không phải JSON") from e
    if not isinstance(b, dict) or b.get("Type") not in TYPES:
        raise BadPayload("thiếu Type")
    code, at = text(b.get("OrderCode")), text(b.get("Time"))
    return dict(event_key=f"{code}:{b['Type']}:{at}",  # bộ khóa chống trùng GHN khuyên dùng
                tracking_no=code, order_id=text(b.get("ClientOrderCode")), shop_id=whole(b.get("ShopID")),
                type=b["Type"], status=text(b.get("Status")), at=iso_to_vn(at), cod_amount_vnd=whole(b.get("CODAmount")),
                carrier_fee_vnd=whole(b.get("TotalFee")),
                transferred_at=iso_to_vn(b["CODTransferDate"]) if b.get("CODTransferDate") else "")


def fold(events: list[dict]) -> dict:
    """Gộp các webhook của một vận đơn thành một dòng cod_shipments."""
    last = events[-1]
    row = dict(tracking_no=last["tracking_no"], order_id=last["order_id"], cod_amount_vnd=last["cod_amount_vnd"],
               carrier_fee_vnd=last["carrier_fee_vnd"], picked_at="", delivered_at="", remitted_at="",
               remittance_status="pending")
    for e in events:
        if e["type"] == "switch_status" and e["status"] in ("picked", "delivered"):
            row[f"{e['status']}_at"] = e["at"]
        if e["type"] == "cod" and e["transferred_at"]:
            row |= dict(remitted_at=e["transferred_at"], remittance_status="remitted")
    return row
