"""Dịch vụ duyệt: áp state machine, lưu, phát sự kiện audit, gửi ra ngoài qua PartnerGateway."""
from __future__ import annotations

from datetime import datetime

from .. import events as ev
from .. import repository as repo
from ..audit.log import VN_TZ
from ..ingest.pii import redact
from ..ports import PartnerGateway
from .fsm import Actor, DomainError, allowed_events, apply

EXTERNAL_KIND = {
    "CLAIM_CARRIER": ("carrier", "cod_claim"),
    "CLAIM_PROVIDER": ("provider", "fee_claim"),
    "PROVIDER_REQUEST": ("provider", "payout_request"),
    "REFUND": ("provider", "refund_request"),
    "LEDGER_FIX": ("accounting", "journal_proposal"),
    "LINK_CORRECTION": ("accounting", "link_correction"),
}


def now() -> str:
    return datetime.now(VN_TZ).isoformat(timespec="seconds")


def minimal_payload(a: dict, f: dict) -> dict:
    """Dữ liệu gửi bên thứ ba tối thiểu: mã chứng từ, số tiền, ngày. Không có thông tin người mua."""
    return dict(reference=a["action_id"], order_ref=f["order_id"], amount_vnd=a["amount_vnd"],
                expected_payout_date=f["expected_payout_date"], grace_end_date=f["grace_end_date"],
                evidence_refs=[r for r in a["evidence_refs"] if not r.startswith("TCK-")],
                root_cause_code=f["root_cause_code"])


class ApprovalService:
    def __init__(self, conn, bus: ev.EventBus, partners: PartnerGateway):
        self.conn, self.bus, self.partners = conn, bus, partners

    def get(self, merchant_id: str, action_id: str) -> dict:
        a = repo.action(self.conn, merchant_id, action_id)
        if not a:
            raise DomainError("not_found", f"Không có hành động {action_id} trong merchant của phiên.", 404)
        return a

    def view(self, a: dict, actor: Actor) -> dict:
        return a | {"allowed_events": allowed_events(a, actor)}

    def transition(self, merchant_id: str, action_id: str, event: str, actor: Actor, comment: str = "") -> dict:
        a = self.get(merchant_id, action_id)
        comment = redact(comment)  # bình luận lưu vào hành động và audit: không được chứa PII người mua
        try:
            before, after = apply(a, event, actor)
        except DomainError as e:
            self.bus.publish(ev.ACCESS_DENIED, actor=actor.user_id, merchant_id=merchant_id, subject_id=action_id,
                             payload=dict(reason=e.code, event=event, status=a["status"], role=actor.role))
            raise
        stamp = dict(user_id=actor.user_id, name=actor.name, role=actor.role, at=now(), comment=comment)
        if event == "submit":
            a["maker"] = actor.user_id
            a["maker_info"] = stamp
        elif event == "approve" and before == "SUBMITTED":
            a["approver1"] = actor.user_id
            a["approver1_info"] = stamp
        elif event == "approve" and before == "PENDING_SECOND":
            a["approver2"] = actor.user_id
            a["approver2_info"] = stamp
        elif event == "reject":
            a["rejected_info"] = stamp
        a["status"] = after
        a.setdefault("history", []).append(dict(event=event, before=before, after=after) | stamp)

        if event == "send":
            f = repo.finding(self.conn, merchant_id, a["finding_id"])
            partner, kind = EXTERNAL_KIND.get(a["action_type"], ("accounting", "other"))
            payload = minimal_payload(a, f)
            receipt = self.partners.submit(partner=a.get("recipient") or partner, kind=kind, payload=payload)
            a["external_receipt"] = receipt
            self.bus.publish(ev.EXTERNAL_SUBMITTED, actor=actor.user_id, merchant_id=merchant_id, subject_id=action_id,
                             payload=dict(partner=a.get("recipient") or partner, kind=kind,
                                          fields_sent=sorted(payload.keys()), receipt_id=receipt.get("receipt_id")))
        repo.save_action(self.conn, a)
        self.conn.commit()

        if event == "submit":
            self.bus.publish(ev.APPROVAL_REQUESTED, actor=actor.user_id, merchant_id=merchant_id, subject_id=action_id,
                             payload=dict(action_id=action_id, maker=actor.user_id, amount_vnd=a["amount_vnd"],
                                          required_approvals=a["required_approvals"], reason=a["label"]))
        if event in ("approve", "reject"):
            self.bus.publish(ev.APPROVAL_COMPLETED, actor=actor.user_id, merchant_id=merchant_id, subject_id=action_id,
                             payload=dict(decision=event, level=1 if before == "SUBMITTED" else 2,
                                          approver=actor.user_id, comment=comment))
        self.bus.publish(ev.ACTION_STATUS_CHANGED, actor=actor.user_id, merchant_id=merchant_id, subject_id=action_id,
                         payload=dict(before=before, after=after, owner=a["owner"]))
        return self.view(a, actor)
