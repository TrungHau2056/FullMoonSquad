"""Tiền về chưa rõ của đơn nào: gợi ý đơn đang thiếu đúng số tiền đó để người dùng chọn.

Chỉ xét dòng sao kê shop tự nhập mà nội dung không có mã đơn. Hệ thống không tự gắn: cùng số tiền chưa đủ để kết luận.
Kế toán hoặc chủ shop gắn thì ghi tên người gắn, rồi đối soát lại như khi nội dung có mã đơn.
"""
from __future__ import annotations

import re

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import finding_status, now
from ..rules.channels import PROVIDER_NAMES
from .file_reader import plain
from .period import ensure_open

NOT_SALES = re.compile(r"\b(lai tien gui|lai nhap goc|lai suat|tra lai tk|interest|nop tien mat|hoan phi)\b")
MAX_SHOWN = 3


def line_id(row: dict) -> str:
    return f"{row['import_id']}-{row['line_no']}"  # cùng mã với rules/imported.py


class CreditService:
    def __init__(self, conn, bus: ev.EventBus, fees, approvals):
        self.conn, self.bus, self.fees, self.approvals = conn, bus, fees, approvals

    def _rows(self, merchant_id: str) -> list[dict]:
        return [r for r in repo.imported_bank_rows(self.conn, merchant_id) if (r["amount_vnd"] or 0) > 0]

    def _open(self, merchant_id: str) -> list[dict]:
        """Đơn còn thiếu hoặc đang chờ tiền, kèm số tiền còn chờ. Tiền mặt không đi qua ngân hàng nên không xét."""
        out = []
        for f in self.approvals.settled(merchant_id, repo.findings(self.conn, merchant_id)):
            if not config.in_scope(f) or f.get("method") == "CASH":
                continue
            wait = finding_status(f) == "WAIT"
            left = f["in_transit_vnd"] if wait else f["open_exposure_vnd"]
            if left > 0:
                out.append(dict(f=f, left=left, wait=wait))
        return out

    @staticmethod
    def _candidates(row: dict, waiting: list[dict]) -> list[dict]:
        text = plain(row["description"] or "")
        if NOT_SALES.search(text):
            return []
        words, out = set(text.split()), []
        for x in waiting:
            f = x["f"]
            if x["left"] != row["amount_vnd"] or f["order_time"][:10] > row["record_date"]:
                continue
            names = {plain(f["provider"] or ""), plain(PROVIDER_NAMES.get(f["provider"], f["provider"] or ""))} - {""}
            partner = any(set(n.split()) <= words or n.replace(" ", "") in words for n in names)
            out.append(dict(order_id=f["order_id"], provider=f["provider"], channel=f["channel"], order_date=f["order_time"][:10],
                            amount_vnd=x["left"], in_transit=x["wait"], partner_in_text=partner))
        # đối tác có tên trong nội dung trước, rồi tới đơn đặt gần ngày tiền về nhất
        return sorted(out, key=lambda c: (not c["partner_in_text"], -int(c["order_date"].replace("-", "")), c["order_id"]))

    def view(self, merchant_id: str) -> dict:
        rows = self._rows(merchant_id)
        if not rows:
            return dict(unknown=[], linked=[])
        loose = {x["bank_line_id"] for x in repo.analysis(self.conn, merchant_id)["summary"]["non_revenue"]}
        waiting, unknown, linked = self._open(merchant_id), [], []
        for r in rows:
            base = dict(line_id=line_id(r), value_date=r["record_date"], amount_vnd=r["amount_vnd"], description=r["description"])
            if r.get("linked_by"):
                linked.append(base | dict(order_id=r["order_id"], linked_by=r["linked_by"], linked_at=r["linked_at"],
                                          can_unlink=not repo.actions(self.conn, merchant_id, r["order_id"])))
            elif not r["order_id"] and line_id(r) in loose:
                c = self._candidates(r, waiting)
                unknown.append(base | dict(candidates=c[:MAX_SHOWN], candidates_total=len(c)))
        return dict(unknown=sorted(unknown, key=lambda x: (not x["candidates"], x["value_date"], x["line_id"])), linked=linked)

    def _row(self, merchant_id: str, lid: str) -> dict:
        r = next((x for x in self._rows(merchant_id) if line_id(x) == lid), None)
        if not r:
            raise DomainError("not_found", f"Không có khoản tiền {lid}.", 404)
        return r

    def _save(self, merchant_id: str, actor: Actor, row: dict, event: str, order_id: str) -> dict:
        repo.save_shop(self.conn, "import_rows", row)
        self.bus.publish(event, actor=actor.user_id, merchant_id=merchant_id, subject_id=f"FND-{order_id}", payload=dict(
            line_id=line_id(row), order_id=order_id, amount_vnd=row["amount_vnd"], value_date=row["record_date"]))
        return self.fees.run_all(merchant_id, actor, line_id(row))

    def link(self, merchant_id: str, actor: Actor, lid: str, order_id: str) -> dict:
        with self.fees.lock, self.fees.dirty_on_error(merchant_id):
            self.fees.refresh(merchant_id)
            with db.transaction(self.conn):
                self.fees.refresh(merchant_id)
                r = self._row(merchant_id, lid)
                if r["order_id"]:
                    raise DomainError("already_linked", f"Khoản này đã gắn vào {r['order_id']}.")
                ensure_open(self.conn, merchant_id, r["record_date"])
                if order_id not in {c["order_id"] for c in self._candidates(r, self._open(merchant_id))}:
                    raise DomainError("amount_mismatch", f"{order_id} không còn thiếu đúng số tiền này. Tải lại trang rồi kiểm tra.")
                run = self._save(merchant_id, actor, r | dict(order_id=order_id, linked_by=actor.user_id, linked_at=now()),
                                 ev.CREDIT_LINKED, order_id)
        return dict(line_id=lid, order_id=order_id, amount_vnd=r["amount_vnd"], run=run)

    def unlink(self, merchant_id: str, actor: Actor, lid: str) -> dict:
        """Gỡ khi gắn nhầm. Đơn đã có việc xử lý thì việc đó đã tính theo khoản tiền này, nên không gỡ được."""
        with self.fees.lock, self.fees.dirty_on_error(merchant_id), db.transaction(self.conn):
            r = self._row(merchant_id, lid)
            if not r.get("linked_by"):
                raise DomainError("wrong_state", "Khoản này không phải do người dùng gắn.")
            ensure_open(self.conn, merchant_id, r["record_date"])
            order_id = r["order_id"]
            if repo.actions(self.conn, merchant_id, order_id):
                raise DomainError("link_in_use", f"{order_id} đã có việc xử lý nên không gỡ được.")
            run = self._save(merchant_id, actor, {k: v for k, v in r.items() if k not in ("linked_by", "linked_at")} | dict(order_id=None),
                             ev.CREDIT_UNLINKED, order_id)
        return dict(line_id=lid, order_id=order_id, amount_vnd=r["amount_vnd"], run=run)
