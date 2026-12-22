"""Kế toán chấm câu trả lời và bản nháp của AI bằng bốn câu hỏi có/không. Kết quả cho biết AI đúng bao nhiêu khi dùng thật."""
from __future__ import annotations

import uuid

from .. import db
from .. import events as ev
from .. import repository as repo
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import now
from ..ingest.pii import redact

QUESTIONS = {
    "amounts_ok": "Số tiền và ngày có khớp với chứng từ không?",
    "cause_ok": "Nguyên nhân lệch tiền có đúng không?",
    "evidence_ok": "Chứng từ nêu ra có đủ để kết luận không?",
    "action_ok": "Việc đề xuất làm tiếp có hợp lý không?",
}


class ReviewService:
    def __init__(self, conn, bus: ev.EventBus):
        self.conn, self.bus = conn, bus

    def save(self, merchant_id: str, actor: Actor, kind: str, subject_id: str, answers: dict[str, bool], note: str) -> dict:
        with db.transaction(self.conn):
            if kind == "chat":
                s = repo.chat_turn(self.conn, merchant_id, subject_id)
                ok = bool(s and s.get("answer"))
            else:
                s = repo.action(self.conn, merchant_id, subject_id)
                ok = bool(s and (s["source"] == "ai" or (s.get("draft") or {}).get("written_by") == "ai"))
            if not ok:
                raise DomainError("not_found", "Không có câu trả lời hoặc bản nháp AI này.", 404)
            old = next((r for r in repo.shop_rows(self.conn, "ai_reviews", merchant_id)
                        if r["subject_id"] == subject_id and r["reviewed_by"] == actor.user_id), {})
            r = dict(review_id=old.get("review_id") or f"REV-{uuid.uuid4().hex[:8]}", merchant_id=merchant_id, subject_type=kind,
                     subject_id=subject_id, order_id=s.get("order_id"), **{k: bool(answers[k]) for k in QUESTIONS},
                     note=redact(note.strip()), reviewed_by=actor.user_id, created_at=now())
            repo.save_shop(self.conn, "ai_reviews", r)
            self.bus.publish(ev.AI_REVIEWED, actor=actor.user_id, merchant_id=merchant_id, subject_id=subject_id, payload=dict(
                subject_type=kind, order_id=r["order_id"], passed=all(r[k] for k in QUESTIONS),
                wrong=[k for k in QUESTIONS if not r[k]]))
        return r

    def summary(self, merchant_id: str) -> dict:
        rows = sorted(repo.shop_rows(self.conn, "ai_reviews", merchant_id), key=lambda r: r["created_at"], reverse=True)
        good = [r for r in rows if all(r[k] for k in QUESTIONS)]
        return dict(questions=[dict(key=k, question=q, yes=sum(bool(r[k]) for r in rows), total=len(rows)) for k, q in QUESTIONS.items()],
                    reviewed=len(rows), passed=len(good), not_passed=[r for r in rows if r not in good][:20])
