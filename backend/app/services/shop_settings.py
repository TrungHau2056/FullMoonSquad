"""Cài đặt của shop: hạn mức duyệt, kênh bán, nhân viên, nguồn dữ liệu, tiến độ thiết lập.

Mỗi lần đổi ghi một dòng nhật ký cùng giao dịch. Số điện thoại và email nhân viên chỉ lưu mã thay thế và bản đã che.
Bản demo không gửi lời mời ra ngoài và chưa gọi API của phần mềm bán hàng hay đối tác: chỉ ghi lại lựa chọn của shop.
"""
from __future__ import annotations

import uuid

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..approvals import fsm
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import now
from ..ingest.pii import EMAIL_RE, PHONE_RE, token_for

STAFF_ROLES = {"accountant": "Kế toán", "approver2": "Người duyệt thay", "viewer": "Người xem"}


def mask_contact(contact: str) -> str:
    """lan.phuong@shop.vn → la•••@shop.vn; 0912345218 → 09•••218"""
    name, at, domain = contact.partition("@")
    return f"{name[:2]}•••@{domain}" if at else f"{contact[:2]}•••{contact[-3:]}"


class ShopSettings:
    def __init__(self, conn, bus: ev.EventBus):
        self.conn, self.bus = conn, bus

    def _log(self, event: str, actor: Actor, merchant_id: str, subject: str, **payload) -> None:
        self.bus.publish(event, actor=actor.user_id, merchant_id=merchant_id, subject_id=subject, payload=payload)

    def view(self, merchant_id: str) -> dict:
        rows = lambda t, key: sorted(repo.shop_rows(self.conn, t, merchant_id), key=lambda r: r[key])  # noqa: E731
        return dict(merchant_id=merchant_id, approval=self.approval(merchant_id), channels=rows("merchant_channels", "created_at"),
                    staff=rows("staff_invitations", "created_at"), sources=rows("source_connections", "source_type"),
                    setup=repo.shop_row(self.conn, "shop_setup", merchant_id), last_run_id=repo.latest_run_id(self.conn, merchant_id))

    # ------------------------------------------------------------ duyệt
    def approval(self, merchant_id: str) -> dict:
        return dict(single_approver_limit_vnd=config.TWO_APPROVER_THRESHOLD_VND, second_approver_invite_id=None,
                    approval_order=fsm.ANY, updated_by=None, updated_at=None) | repo.shop_row(self.conn, "approval_settings", merchant_id)

    def set_approval(self, merchant_id: str, actor: Actor, limit: int, second: str | None, order: str | None = None) -> dict:
        """order bỏ trống thì giữ thứ tự duyệt đang dùng."""
        with db.transaction(self.conn):
            old = self.approval(merchant_id)
            invite = next((x for x in repo.shop_rows(self.conn, "staff_invitations", merchant_id) if x["invitation_id"] == second), None)
            if second and (not invite or invite["role"] != "approver2"):
                raise DomainError("second_approver_invalid", "Chỉ chỉ định được người đã mời với vai trò người duyệt thay.", 422)
            new = dict(merchant_id=merchant_id, single_approver_limit_vnd=limit, second_approver_invite_id=second,
                       approval_order=order or old["approval_order"],
                       updated_by=actor.user_id, updated_at=now())
            changed = {k: dict(before=old[k], after=new[k]) for k in ("single_approver_limit_vnd", "second_approver_invite_id", "approval_order")
                       if old[k] != new[k]}
            if not changed:
                return old
            repo.save_shop(self.conn, "approval_settings", new)
            self._log(ev.APPROVAL_SETTING_CHANGED, actor, merchant_id, merchant_id, changes=changed,
                      second_approver_name=invite["display_name"] if invite else None)
        return new

    # ------------------------------------------------------------ kênh, nhân viên
    def add_channel(self, merchant_id: str, actor: Actor, channel: str, data_source: str) -> dict:
        with db.transaction(self.conn):
            base = self.conn.execute("SELECT 1 FROM sales_orders WHERE merchant_id = ? AND channel = ? LIMIT 1", (merchant_id, channel)).fetchone()
            if base or any(x["channel"] == channel for x in repo.shop_rows(self.conn, "merchant_channels", merchant_id)):
                raise DomainError("channel_exists", "Shop đã có kênh này.")
            c = dict(merchant_id=merchant_id, channel=channel, data_source=data_source, created_by=actor.user_id, created_at=now())
            repo.save_shop(self.conn, "merchant_channels", c)
            self._log(ev.CHANNEL_ADDED, actor, merchant_id, channel, channel=channel, data_source=data_source)
        return c

    def invite(self, merchant_id: str, actor: Actor, name: str, contact: str, role: str) -> dict:
        contact = contact.strip().lower() if "@" in contact else "".join(ch for ch in contact if ch.isdigit())
        if "@" not in contact:
            contact = "0" + contact[2:] if contact.startswith("84") and len(contact) == 11 else contact  # +84 912… và 0912… là một người
            if not (contact.startswith("0") and len(contact) in (10, 11)):
                raise DomainError("contact_invalid", "Số điện thoại chưa đúng. Nhập dạng 0912345678.", 422)
        if PHONE_RE.search(name) or EMAIL_RE.search(name):
            raise DomainError("name_invalid", "Tên không được chứa số điện thoại hoặc email.", 422)
        with db.transaction(self.conn):
            staff, token = repo.shop_rows(self.conn, "staff_invitations", merchant_id), token_for(contact, "staff")
            if any(x["contact_token"] == token for x in staff):
                raise DomainError("already_invited", "Số điện thoại hoặc email này đã được mời.")
            if len(staff) >= 50:
                raise DomainError("too_many_invitations", "Shop đã mời đủ 50 người.")
            i = dict(invitation_id=f"INV-{uuid.uuid4().hex[:8]}", merchant_id=merchant_id, display_name=" ".join(name.split()),
                     contact_token=token, contact_masked=mask_contact(contact), role=role, invited_by=actor.user_id, created_at=now())
            repo.save_shop(self.conn, "staff_invitations", i)
            self._log(ev.STAFF_INVITED, actor, merchant_id, i["invitation_id"], name=i["display_name"], role=role)
        return i

    # ------------------------------------------------------------ nguồn dữ liệu, thiết lập lần đầu
    def set_sources(self, merchant_id: str, actor: Actor, sources: list[dict]) -> list[dict]:
        out = []
        with db.transaction(self.conn):
            old = {x["source_type"]: x for x in repo.shop_rows(self.conn, "source_connections", merchant_id)}
            for s in sources:
                was = old.get(s["source_type"], {})
                if all(was.get(k) == s[k] for k in ("mode", "partner_names", "status")):
                    out.append(was)
                    continue
                at = now()
                fresh = s["mode"] == "api" and s["status"] == "ACTIVE" and s["partner_names"] != was.get("partner_names")
                row = dict(merchant_id=merchant_id, **s, last_synced_at=at if fresh else was.get("last_synced_at"),
                           updated_by=actor.user_id, updated_at=at)
                repo.save_shop(self.conn, "source_connections", row)
                self._log(ev.SOURCE_CHANGED, actor, merchant_id, s["source_type"], status_before=was.get("status"), **s)
                out.append(row)
        return out

    def touch_file(self, merchant_id: str, actor: Actor, source: str) -> None:
        """Shop vừa tải file cho một nguồn chưa nối API: ghi nhận nguồn đó lấy từ file. Nguồn đã nối API giữ nguyên."""
        s = next((x for x in repo.shop_rows(self.conn, "source_connections", merchant_id) if x["source_type"] == source), {})
        if s.get("mode") != "api":
            self.set_sources(merchant_id, actor, [dict(source_type=source, mode="file", partner_names=[], status="ACTIVE")])

    def complete_setup(self, merchant_id: str, actor: Actor) -> dict:
        with db.transaction(self.conn):
            setup = dict(merchant_id=merchant_id, fee_confirmed_by=None, fee_confirmed_at=None) | repo.shop_row(
                self.conn, "shop_setup", merchant_id)
            if not setup.get("completed_at"):
                setup |= dict(completed_by=actor.user_id, completed_at=now())
                repo.save_shop(self.conn, "shop_setup", setup)
                self._log(ev.SETUP_COMPLETED, actor, merchant_id, merchant_id)
        return setup
