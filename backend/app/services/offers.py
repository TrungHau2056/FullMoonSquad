"""Đề xuất dịch vụ: cán bộ VPBank gửi, chủ shop thấy ở chuông thông báo trong ứng dụng rồi trả lời.

Chỉ gửi được khi shop còn đồng ý RM_VIEW (Gate kiểm trước). Có giới hạn để không làm phiền: mỗi dịch vụ một đề xuất đang chờ,
mỗi shop tối đa DAILY đề xuất một ngày, và shop đã từ chối thì QUIET_DAYS ngày sau mới được gửi lại (ngưỡng giả định [A]).
Chủ shop trả lời thì tiến độ tư vấn (bank_leads) đổi theo. Không đăng ký dịch vụ thay shop.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from .. import db
from .. import events as ev
from .. import repository as repo
from ..approvals import consent as consent_svc
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import now
from ..ingest.pii import redact

DAILY, QUIET_DAYS = 3, 30
OPEN = ("SENT", "READ")


class Offers:
    def __init__(self, conn, bus: ev.EventBus, bank):
        self.conn, self.bus, self.bank = conn, bus, bank

    # ---------------------------------------------------------------- cán bộ VPBank
    def _check(self, merchant_id: str, product: str) -> None:
        mine = repo.shop_rows(self.conn, "service_offers", merchant_id)
        same = [o for o in mine if o["product"] == product]
        if any(o["status"] in OPEN for o in same):
            raise DomainError("offer_pending", "Shop chưa trả lời đề xuất trước của dịch vụ này.", 409)
        limit = datetime.fromisoformat(now()) - timedelta(days=QUIET_DAYS)
        if any(o["status"] == "DECLINED" and datetime.fromisoformat(o["answered_at"]) > limit for o in same):
            raise DomainError("offer_declined", f"Shop đã từ chối dịch vụ này trong {QUIET_DAYS} ngày qua.", 409)
        if sum(o["sent_at"][:10] == now()[:10] for o in mine) >= DAILY:
            raise DomainError("offer_limit", f"Hôm nay đã gửi đủ {DAILY} đề xuất cho shop này.", 409)

    def create(self, merchant_id: str, actor: Actor, product: str, message: str) -> dict:
        if consent_svc.is_sample(consent_svc.require(self.conn, merchant_id, "RM_VIEW")):
            raise DomainError("sample_shop", "Shop mẫu không có tài khoản nên không nhận được đề xuất.", 409)
        lead = next((o for o in self.bank.detail(merchant_id)["offers"] if o["product"] == product), None)
        if not lead:
            raise DomainError("offer_unknown", "Dịch vụ này không có trong gợi ý cho shop.", 404)
        message = " ".join(redact(message).split())
        if len(message) < 10:
            raise DomainError("message_required", "Nhập nội dung đề xuất, ít nhất 10 ký tự.", 422)
        with db.transaction(self.conn):
            self._check(merchant_id, product)
            o = dict(offer_id=f"OFR-{uuid.uuid4().hex[:10]}", merchant_id=merchant_id, product=product, message=message, status="SENT",
                     sent_by=actor.user_id, sent_by_name=actor.name, sent_at=now(), answered_by=None, answered_at=None)
            repo.save_shop(self.conn, "service_offers", o)
            if lead["stage"] == "NEW":
                self._stage(o, "CONTACTED", actor)
            self.bus.publish(ev.OFFER_SENT, actor=actor.user_id, merchant_id=merchant_id, subject_id=o["offer_id"], payload=dict(product=product))
        return o

    def _stage(self, o: dict, stage: str, actor: Actor) -> None:
        repo.save_shop(self.conn, "bank_leads", dict(merchant_id=o["merchant_id"], product=o["product"], stage=stage,
                                                     updated_by=actor.user_id, updated_at=now()))

    # ---------------------------------------------------------------- chủ shop
    def inbox(self, merchant_id: str) -> dict:
        rows = sorted(repo.shop_rows(self.conn, "service_offers", merchant_id), key=lambda o: (o["sent_at"], o["offer_id"]), reverse=True)
        return dict(data=rows, unread=sum(o["status"] == "SENT" for o in rows))

    def read(self, merchant_id: str) -> dict:
        with db.transaction(self.conn):
            for o in repo.shop_rows(self.conn, "service_offers", merchant_id):
                if o["status"] == "SENT":
                    repo.save_shop(self.conn, "service_offers", o | dict(status="READ"))
        return self.inbox(merchant_id)

    def answer(self, merchant_id: str, actor: Actor, offer_id: str, answer: str) -> dict:
        with db.transaction(self.conn):
            o = next((x for x in repo.shop_rows(self.conn, "service_offers", merchant_id) if x["offer_id"] == offer_id), None)
            if not o:
                raise DomainError("not_found", "Không có đề xuất này.", 404)
            if o["status"] not in OPEN:
                raise DomainError("wrong_state", "Đề xuất này đã được trả lời.", 409)
            o |= dict(status=answer, answered_by=actor.user_id, answered_at=now())
            repo.save_shop(self.conn, "service_offers", o)
            self._stage(o, answer, actor)
            self.bus.publish(ev.OFFER_ANSWERED, actor=actor.user_id, merchant_id=merchant_id, subject_id=offer_id,
                             payload=dict(product=o["product"], answer=answer))
        return o
