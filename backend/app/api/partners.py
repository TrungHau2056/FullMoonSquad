"""Webhook của đối tác và nút mô phỏng. Chỉ gắn vào app khi PARTNER_SIM=1 (mặc định tắt, không bật trên Vercel)."""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import config, db
from .. import repository as repo
from ..partners.common import VN_TZ
from ..partners.simulator import Keys, PartnerSimulator, bank_accounts
from ..services.partner_inbox import MAX_BODY, PartnerInbox, events_of
from .http import ProblemError
from .openapi import NOT_FOUND, PARTNER, doc
from .security import bearer, x_merchant

HOOKS = "/webhooks"


class SendIn(BaseModel):
    event: Literal["sepay_credit", "ghn_cod_transferred", "vnpay_ipn"] = Field(examples=["sepay_credit"])
    order_id: str = Field(pattern=r"^ORD-[A-Z0-9]{4,6}$", examples=["ORD-00047"])
    amount_vnd: int | None = Field(default=None, gt=0, le=10_000_000_000, examples=[418460],
                                   description="Chỉ dùng cho `sepay_credit`")
    tamper: bool = Field(default=False, description="Sửa nội dung sau khi ký, để thấy hệ thống từ chối")
    times: int = Field(default=1, ge=1, le=3, description="Gửi cùng một tin mấy lần, để thấy chỉ có tác dụng một lần")


def build_router(prefix: str, container, gate, demo_only, check_order) -> APIRouter:
    """Nhận các hàm của main.py qua tham số để không import vòng."""
    r = APIRouter(prefix=prefix)
    keys = Keys()
    sim = PartnerSimulator(keys, bank_accounts(config.DATA_DIR))

    def inbox() -> PartnerInbox:
        c = container()
        return PartnerInbox(c.conn, c.bus, c.approvals, keys)

    async def body_of(request: Request) -> bytes:
        raw = b""
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > MAX_BODY:
                raise ProblemError(413, "too_large", "Nội dung webhook quá lớn.")
        return raw

    def answer(x) -> JSONResponse:
        return JSONResponse(x.body, status_code=x.status)

    @r.post(f"{HOOKS}/sepay", **doc(PARTNER, "Ngân hàng báo tiền vào (định dạng SePay)", auth=False, validates=False))
    async def hook_sepay(request: Request):
        """Ký HMAC-SHA256 ở `X-SePay-Signature`. Trả đúng `{"success": true}` thì SePay mới coi là đã nhận."""
        return answer(inbox().sepay(request.headers, await body_of(request)))

    @r.get(f"{HOOKS}/vnpay", **doc(PARTNER, "Cổng báo kết quả thanh toán (VNPAY IPN)", auth=False, validates=False))
    async def hook_vnpay(request: Request):
        """Ký HMAC-SHA512 ở `vnp_SecureHash`. Luôn trả HTTP 200 kèm `RspCode`, đúng quy ước của VNPAY."""
        return answer(inbox().vnpay(dict(request.query_params)))

    @r.post(f"{HOOKS}/ghn", **doc(PARTNER, "Hãng giao báo trạng thái và COD (GHN)", auth=False, validates=False))
    async def hook_ghn(request: Request):
        """GHN không ký tin: xác thực bằng header bí mật. Báo "đã chuyển COD" chỉ được ghi nhận, không tự đóng ca."""
        return answer(inbox().ghn(request.headers, await body_of(request)))

    # ------------------------------------------------------------ đóng vai đối tác
    def rows(table: str, mid: str, order_id: str, **where) -> dict:
        found = db.MerchantScope(container().conn, mid).table(table, order_id=order_id, **where)
        if not found:
            raise ProblemError(409, "no_partner_record", "Đơn này không đi qua đối tác đã chọn.")
        return found[0]

    def build(body: SendIn, mid: str) -> tuple[str, str, dict, bytes, dict]:
        """→ (method, đường dẫn, header, nội dung, tham số query)"""
        at = datetime.now(VN_TZ)
        if body.event == "sepay_credit":
            if not body.amount_vnd:
                raise ProblemError(422, "invalid_input", "Nhập số tiền về.")
            bank, account = sim.accounts[mid]
            content = f"TT {body.order_id.replace('-', '')}"
            headers, raw = sim.sepay(id=10**9 + secrets.randbelow(10**9), bank=bank, account=account,
                                     at=at.strftime("%Y-%m-%d %H:%M:%S"), amount=body.amount_vnd, content=content,
                                     ref=f"FT{at:%y%j}{secrets.randbelow(10**6):06d}")
            return "POST", f"{prefix}{HOOKS}/sepay", headers, raw, {}
        if body.event == "ghn_cod_transferred":
            s = rows("cod_shipments", mid, body.order_id, carrier="GHN")
            headers, raw = sim.ghn(merchant_id=mid, tracking_no=s["tracking_no"], order_id=s["order_id"], type="cod",
                                   status="delivered", at=at.isoformat(), cod=int(s["cod_amount_vnd"]),
                                   fee=int(s["carrier_fee_vnd"]), transferred_at=at.isoformat())
            return "POST", f"{prefix}{HOOKS}/ghn", headers, raw, {}
        p = rows("payments", mid, body.order_id, provider="VNPAY")
        params = sim.vnpay(merchant_id=mid, payment_id=p["payment_id"], txn_no=int(p["provider_txn_id"].split("-")[1]),
                           amount=int(p["amount_vnd"]), status="success", info="Thanh toan " + body.order_id,
                           paid_at=at.isoformat())
        return "GET", f"{prefix}{HOOKS}/vnpay", {}, b"", params

    def deliver(event: str, headers: dict, raw: bytes, params: dict):
        box = inbox()
        return box.vnpay(params) if event == "vnpay_ipn" else \
            (box.sepay if event == "sepay_credit" else box.ghn)(headers, raw)

    def state(mid: str, order_id: str) -> list[dict]:
        return [dict(action_id=a["action_id"], label=a["label"], status=a["status"], amount_vnd=a["amount_vnd"],
                     recovered_vnd=a["recovered_vnd"]) for a in repo.actions(container().conn, mid, order_id)]

    @r.post("/demo/partners/send", **doc(PARTNER, "Đóng vai đối tác gửi một tin", {
        404: NOT_FOUND, 409: "Đơn không đi qua đối tác đã chọn (`no_partner_record`)"}))
    async def send(body: SendIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
        """Dựng tin đúng định dạng và chữ ký của đối tác rồi đưa vào đúng phần xử lý của webhook."""
        p = gate().check(request, authorization, "act", x_merchant=xm)
        demo_only()
        check_order(container(), p, request, body.order_id)
        method, path, headers, raw, params = build(body, p.merchant_id)
        if body.tamper:  # kẻ xấu đổi nội dung nhưng không có khóa để ký lại
            if params:
                params = params | dict(vnp_Amount=params["vnp_Amount"] + "0")
            elif body.event == "sepay_credit":
                field = f'"transferAmount": {body.amount_vnd}'.encode()
                raw = raw.replace(field, field + b"0")
            else:  # GHN không ký nội dung nên chỉ giả được người gửi không có token
                headers = {k: ("sai-token" if k.startswith("x-") else v) for k, v in headers.items()}
        before = state(p.merchant_id, body.order_id)
        replies = [deliver(body.event, headers, raw, params) for _ in range(body.times)]
        shown = {k: ("(bí mật)" if k == "x-fms-webhook-token" else v) for k, v in headers.items()}
        text = raw.decode()
        if body.event == "sepay_credit":  # chỉ che ở bản đem hiển thị, sau khi đã gửi và kiểm chữ ký xong
            account = sim.accounts[p.merchant_id][1]
            text = text.replace(account, "****" + account[-4:])
        return dict(request=dict(method=method, path=path + ("?" + urlencode(params) if params else ""), headers=shown,
                                 body=text or None),
                    replies=[dict(status=x.status, body=x.body, outcome=x.outcome) for x in replies],
                    before=before, after=state(p.merchant_id, body.order_id))

    @r.get("/demo/partners/events", **doc(PARTNER, "Các tin đối tác đã nhận"))
    async def received(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
        p = gate().check(request, authorization, "act", x_merchant=xm)
        demo_only()
        return events_of(container().conn, p.merchant_id)

    return r
