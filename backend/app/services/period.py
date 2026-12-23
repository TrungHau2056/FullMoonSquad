"""Khóa kỳ đối soát: số liệu đến hết ngày khóa không đổi được nữa.

Khóa rồi thì không nhập chứng từ có ngày trong kỳ, không đổi hoặc hủy mức phí áp dụng từ trong kỳ, không đối soát lại kỳ đó.
Tiền về sau ngày khóa cho đơn cũ vẫn ghi nhận bình thường, vì chứng từ có ngày thuộc kỳ mới. Việc đòi tiền cũng vẫn làm tiếp.
Ngày khóa nằm trong bản ghi thiết lập của shop (shop_setup); lịch sử khóa, mở nằm ở nhật ký.
"""
from __future__ import annotations

from datetime import date, timedelta

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import finding_status, now
from ..rules import calendar as cal

FIELDS = ("locked_until", "locked_by", "locked_at", "lock_snapshot")


def dmy(iso: str) -> str:
    return "/".join(reversed(iso.split("-")))


def day_after(iso: str) -> str:
    return (date.fromisoformat(iso) + timedelta(days=1)).isoformat()


def locked_until(conn, merchant_id: str) -> str | None:
    return repo.shop_row(conn, "shop_setup", merchant_id).get("locked_until")


def ensure_open(conn, merchant_id: str, day: str, *, pick: bool = False) -> None:
    """Ném lỗi khi ngày này thuộc kỳ đã khóa. `pick`: người dùng đang chọn ngày, chỉ luôn ngày sớm nhất được chọn."""
    until = locked_until(conn, merchant_id)
    if until and day <= until:
        raise DomainError("period_locked", f"Kỳ đến {dmy(until)} đã khóa. " + (
            f"Chọn ngày từ {dmy(day_after(until))}." if pick else "Chủ shop cần mở khóa trước khi sửa."))


class PeriodService:
    def __init__(self, conn, bus: ev.EventBus, fees, approvals):
        self.conn, self.bus, self.fees, self.approvals = conn, bus, fees, approvals

    def view(self, merchant_id: str) -> dict:
        s = repo.shop_row(self.conn, "shop_setup", merchant_id)
        return dict(first_date=cal.FIRST_DATE.isoformat(), last_date=cal.CUTOFF_DATE.isoformat()) | {k: s.get(k) for k in FIELDS}

    def _snapshot(self, merchant_id: str, until: str) -> dict:
        """Số chốt của các đơn đặt đến hết ngày khóa."""
        rows = [f for f in self.approvals.settled(merchant_id, repo.findings(self.conn, merchant_id))
                if config.in_scope(f) and f["order_time"][:10] <= until]
        st = [finding_status(f) for f in rows]
        still = [f for f, s in zip(rows, st) if s not in ("MATCHED", "WAIT")]
        return dict(orders=len(rows), matched=st.count("MATCHED"), in_transit=st.count("WAIT"), open=len(still),
                    received_vnd=sum(f["received_vnd"] for f in rows), in_transit_vnd=sum(f["in_transit_vnd"] for f in rows),
                    missing_vnd=sum(max(0, f["open_exposure_vnd"]) for f in still))

    def _save(self, merchant_id: str, **new) -> dict:
        repo.save_shop(self.conn, "shop_setup", dict(merchant_id=merchant_id, completed_by=None, completed_at=None, fee_confirmed_by=None,
                                                     fee_confirmed_at=None) | repo.shop_row(self.conn, "shop_setup", merchant_id) | new)
        return self.view(merchant_id)

    def lock(self, merchant_id: str, actor: Actor, until: str, dry_run: bool = False) -> dict:
        first, last = cal.FIRST_DATE.isoformat(), cal.CUTOFF_DATE.isoformat()
        with self.fees.lock:
            self.fees.refresh(merchant_id)
            with db.transaction(self.conn):
                self.fees.refresh(merchant_id)
                was = locked_until(self.conn, merchant_id)
                if not first <= until <= last:
                    raise DomainError("date_range_invalid", f"Chọn ngày từ {dmy(first)} đến {dmy(last)}.", 422)
                if was and until <= was:
                    raise DomainError("period_locked", f"Kỳ đến {dmy(was)} đã khóa. Chọn ngày sau đó.")
                waiting = [v for v in repo.shop_rows(self.conn, "fee_versions", merchant_id)
                           if not v["verified_at"] and not v["voided_at"] and v["effective_from"] <= until]
                if waiting:
                    raise DomainError("fee_waiting", f"Còn {len(waiting)} mức phí trong kỳ chờ chủ shop xác nhận.")
                stale = self.fees.run(merchant_id, actor, day_after(was) if was else first, until, dry_run=True)["orders_changed"]
                if stale:
                    raise DomainError("rerun_needed", f"{stale} đơn trong kỳ cần đối soát lại trước khi khóa.")
                snap = self._snapshot(merchant_id, until)
                if dry_run:
                    return dict(until=until, snapshot=snap)
                out = self._save(merchant_id, locked_until=until, locked_by=actor.user_id, locked_at=now(), lock_snapshot=snap)
                self.bus.publish(ev.PERIOD_LOCKED, actor=actor.user_id, merchant_id=merchant_id, subject_id=merchant_id,
                                 payload=dict(before=was, until=until, snapshot=snap))
        return out

    def unlock(self, merchant_id: str, actor: Actor, reason: str) -> dict:
        with self.fees.lock, db.transaction(self.conn):
            was = locked_until(self.conn, merchant_id)
            if not was:
                raise DomainError("wrong_state", "Chưa có kỳ nào bị khóa.")
            out = self._save(merchant_id, **dict.fromkeys(FIELDS))
            self.bus.publish(ev.PERIOD_UNLOCKED, actor=actor.user_id, merchant_id=merchant_id, subject_id=merchant_id,
                             payload=dict(before=was, reason=reason))
        return out
