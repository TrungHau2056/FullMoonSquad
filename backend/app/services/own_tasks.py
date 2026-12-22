"""Việc shop tự ghi: tên việc, người làm, hạn, mã đơn nếu có. Không có số tiền, không qua duyệt, không đổi kết quả đối soát."""
from __future__ import annotations

import uuid

from .. import db
from .. import events as ev
from .. import repository as repo
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import now
from ..ingest.pii import redact

MAX_TASKS = 200


class OwnTasks:
    def __init__(self, conn, bus: ev.EventBus):
        self.conn, self.bus = conn, bus

    def _log(self, event: str, actor: Actor, t: dict, **more) -> None:
        self.bus.publish(event, actor=actor.user_id, merchant_id=t["merchant_id"], subject_id=t["task_id"],
                         payload=dict(title=t["title"], order_id=t["order_id"]) | more)

    def list(self, merchant_id: str) -> list[dict]:
        return sorted(repo.shop_rows(self.conn, "own_tasks", merchant_id), key=lambda t: (t["due_on"], t["created_at"]))

    def _get(self, merchant_id: str, task_id: str) -> dict:
        t = next((x for x in repo.shop_rows(self.conn, "own_tasks", merchant_id) if x["task_id"] == task_id), None)
        if not t:
            raise DomainError("not_found", "Không có việc này. Có thể người khác vừa xóa.", 404)
        return t

    def add(self, merchant_id: str, actor: Actor, title: str, assignee: str, due_on: str, order_id: str | None) -> dict:
        title = " ".join(redact(title).split())
        if len(title) < 3:
            raise DomainError("title_required", "Nhập tên việc, ít nhất 3 ký tự.", 422)
        with db.transaction(self.conn):
            if order_id and not self.conn.execute("SELECT 1 FROM sales_orders WHERE merchant_id = ? AND order_id = ?",
                                                  (merchant_id, order_id)).fetchone():
                raise DomainError("order_unknown", "Shop không có đơn này.", 422)
            if len(repo.shop_rows(self.conn, "own_tasks", merchant_id)) >= MAX_TASKS:
                raise DomainError("too_many_tasks", f"Shop đã có {MAX_TASKS} việc tự tạo. Xóa bớt việc cũ rồi thêm.")
            t = dict(task_id=f"TSK-{uuid.uuid4().hex[:10]}", merchant_id=merchant_id, title=title, assignee=assignee, due_on=due_on,
                     order_id=order_id, status="TODO", created_by=actor.user_id, created_at=now())
            repo.save_shop(self.conn, "own_tasks", t)
            self._log(ev.TASK_ADDED, actor, t, assignee=assignee, due_on=due_on)
        return t

    def move(self, merchant_id: str, actor: Actor, task_id: str, status: str) -> dict:
        with db.transaction(self.conn):
            t = self._get(merchant_id, task_id)
            if t["status"] == status:
                return t
            new = t | dict(status=status)
            repo.save_shop(self.conn, "own_tasks", new)
            self._log(ev.TASK_MOVED, actor, new, before=t["status"], after=status)
        return new

    def remove(self, merchant_id: str, actor: Actor, task_id: str) -> dict:
        with db.transaction(self.conn):
            t = self._get(merchant_id, task_id)
            self.conn.execute("DELETE FROM own_tasks WHERE merchant_id = ? AND task_id = ?", (merchant_id, task_id))
            self._log(ev.TASK_REMOVED, actor, t)
        return dict(task_id=task_id, removed=True)
