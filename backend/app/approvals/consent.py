"""Consent của merchant trước khi dùng doanh thu đã xác minh cho mục đích khác (đề 6.4, BR-14 → P0).

Mục đích:
- FINANCING: dùng doanh thu đã xác minh để xét tài trợ vốn / ứng trước payout.
- RM_VIEW: cho RM ngân hàng xem chỉ số tổng hợp và đề xuất kênh.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..audit.log import VN_TZ
from ..ingest.pii import redact
from .fsm import Actor, DomainError

PURPOSES = {
    "FINANCING": "Dùng doanh thu đã xác minh để xét tài trợ vốn lưu động",
    "RM_VIEW": "Cho cán bộ VPBank xem số tổng hợp để tư vấn dịch vụ thu tiền",
}

# Bản demo: các shop không có tài khoản đăng nhập nên không ai bấm đồng ý được. 12 shop này coi như đã đồng ý để danh sách của cán bộ
# VPBank có dữ liệu, và luôn hiện nhãn "đồng ý mẫu". Ba shop có tài khoản (011, 015, 018) phải đồng ý thật. Tắt DEMO_MODE là hết.
SAMPLE_SHOPS = frozenset(f"MCH-{n:03}" for n in (3, 5, 8, 12, 16, 20, 24, 25, 28, 30, 32, 36))
SAMPLE_BY = "demo-sample"


def _now() -> datetime:
    return datetime.now(VN_TZ)


def is_active(c: dict, at: datetime | None = None) -> bool:
    at = at or _now()
    return not c.get("revoked_at") and datetime.fromisoformat(c["expires_at"]) > at


def _sample(merchant_id: str, purpose: str) -> dict | None:
    if not config.DEMO_MODE or purpose != "RM_VIEW" or merchant_id not in SAMPLE_SHOPS:
        return None
    t = _now()
    return dict(consent_id=f"SAMPLE-{merchant_id}", merchant_id=merchant_id, purpose=purpose, scope="Đồng ý mẫu cho bản demo", granted_by=SAMPLE_BY,
                granted_at=t.isoformat(timespec="seconds"), expires_at=(t + timedelta(days=180)).isoformat(timespec="seconds"), revoked_at=None)


def is_sample(c: dict) -> bool:
    return c["granted_by"] == SAMPLE_BY


def active(conn, merchant_id: str, purpose: str) -> dict | None:
    return next((c for c in repo.consents(conn, merchant_id) if c["purpose"] == purpose and is_active(c)), None) or _sample(merchant_id, purpose)


def active_shops(conn, purpose: str) -> dict[str, dict]:
    """Shop đang đồng ý cho một mục đích, đọc bằng một câu lệnh."""
    out = {m: c for m in SAMPLE_SHOPS if (c := _sample(m, purpose))}
    return out | {c["merchant_id"]: c for c in repo.consents(conn) if c["purpose"] == purpose and is_active(c)}


def require(conn, merchant_id: str, purpose: str) -> dict:
    c = active(conn, merchant_id, purpose)
    if not c:
        raise DomainError("consent_missing",
                          f"Merchant chưa đồng ý cho mục đích {purpose}: {PURPOSES.get(purpose, '')}.", 409)
    return c


def grant(conn, bus: ev.EventBus, merchant_id: str, purpose: str, scope: str, actor: Actor, days: int = 180) -> dict:
    if purpose not in PURPOSES:
        raise DomainError("bad_request", f"Mục đích không hợp lệ: {purpose}", 422)
    if actor.role != "owner":
        raise DomainError("role_forbidden", "Chỉ chủ merchant được ghi consent.", 403)
    scope = redact(scope)
    t = _now()
    c = dict(consent_id=f"CNS-{uuid.uuid4().hex[:8]}", merchant_id=merchant_id, purpose=purpose, scope=scope,
             granted_by=actor.user_id, granted_at=t.isoformat(timespec="seconds"),
             expires_at=(t + timedelta(days=days)).isoformat(timespec="seconds"), revoked_at=None)
    with db.transaction(conn):
        repo.save_consent(conn, c)
        bus.publish(ev.CONSENT_RECORDED, actor=actor.user_id, merchant_id=merchant_id, subject_id=c["consent_id"],
                    payload=dict(purpose=purpose, scope=scope, expires_at=c["expires_at"], state="granted"))
    return c


def revoke(conn, bus: ev.EventBus, merchant_id: str, consent_id: str, actor: Actor) -> dict:
    if actor.role != "owner":
        raise DomainError("role_forbidden", "Chỉ chủ merchant được thu hồi consent.", 403)
    with db.transaction(conn):
        c = next((x for x in repo.consents(conn, merchant_id) if x["consent_id"] == consent_id), None)
        if not c:
            raise DomainError("not_found", "Không có consent này trong merchant của phiên.", 404)
        if c.get("revoked_at"):
            # Giữ nguyên thời điểm thu hồi đầu tiên; không ghi đè bản ghi consent.
            raise DomainError("wrong_state", "Consent này đã bị thu hồi trước đó.", 409)
        c["revoked_at"] = _now().isoformat(timespec="seconds")
        for x in repo.consents(conn, merchant_id):  # bấm đồng ý nhiều lần thì có nhiều bản: thu hồi là thu hồi cả mục đích
            if x["purpose"] == c["purpose"] and not x.get("revoked_at"):
                repo.save_consent(conn, x | dict(revoked_at=c["revoked_at"]))
        bus.publish(ev.CONSENT_RECORDED, actor=actor.user_id, merchant_id=merchant_id, subject_id=consent_id,
                    payload=dict(purpose=c["purpose"], state="revoked"))
    return c
