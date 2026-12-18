"""State machine của một hành động đề xuất (maker-checker).

  NEEDS_INVESTIGATION ─ai hợp lệ→ PROPOSED ─submit (maker)→ SUBMITTED ─duyệt cấp 1→ APPROVED ─gửi→ SENT_EXTERNAL
        └─ai trượt validator→ NEEDS_REVIEW ─submit (người chịu trách nhiệm)┘     └─(cần 2 người)→ PENDING_SECOND ─duyệt cấp 2→ APPROVED
  WAITING: không cần người, không thực thi gì.
  Bất kỳ bước duyệt nào cũng có thể → REJECTED.

Agent không bao giờ là maker hay approver. Hệ thống không bao giờ tự thực thi:
SENT_EXTERNAL chỉ xảy ra khi một người bấm Gửi sau khi đủ chữ ký.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..rules.routing import LEDGER_TYPES


class DomainError(Exception):
    def __init__(self, code: str, message: str, http: int = 409):
        super().__init__(message)
        self.code, self.message, self.http = code, message, http


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str  # owner | accountant | approver2 | rm | agent | system
    name: str = ""


HUMAN_MAKERS = {"owner", "accountant"}
L1_APPROVERS = {"owner", "accountant"}
L2_APPROVERS = {"approver2"}


def _not_agent(a: dict, actor: Actor) -> None:
    if actor.role in ("agent", "system"):
        raise DomainError("agent_cannot_approve", "Tài khoản agent hoặc hệ thống không được lập hay duyệt hành động.", 403)


def _guard_submit(a: dict, actor: Actor) -> None:
    _not_agent(a, actor)
    if actor.role not in HUMAN_MAKERS:
        raise DomainError("role_forbidden", "Vai trò này không được lập đề xuất.", 403)
    if a["action_type"] in LEDGER_TYPES and actor.role != "accountant":
        raise DomainError("role_forbidden", "Đề xuất sửa sổ phải do kế toán lập.", 403)


def _guard_l1(a: dict, actor: Actor) -> None:
    _not_agent(a, actor)
    if actor.role not in L1_APPROVERS:
        raise DomainError("role_forbidden", "Vai trò này không được duyệt cấp 1.", 403)
    if actor.user_id == a["maker"]:
        raise DomainError("self_approval", "Người duyệt phải khác người lập đề xuất.", 403)


def _guard_l2(a: dict, actor: Actor) -> None:
    _not_agent(a, actor)
    if actor.role not in L2_APPROVERS:
        raise DomainError("role_forbidden", "Chỉ người duyệt cấp 2 được ký chữ ký thứ hai.", 403)
    if actor.user_id in (a["maker"], a["approver1"]):
        raise DomainError("self_approval", "Người duyệt cấp 2 phải khác người lập và người duyệt cấp 1.", 403)


def _guard_send(a: dict, actor: Actor) -> None:
    _not_agent(a, actor)
    if actor.role not in HUMAN_MAKERS:
        raise DomainError("role_forbidden", "Vai trò này không được gửi hồ sơ ra ngoài.", 403)


def _guard_reject(a: dict, actor: Actor) -> None:
    _not_agent(a, actor)
    if actor.role not in L1_APPROVERS | L2_APPROVERS:
        raise DomainError("role_forbidden", "Vai trò này không được từ chối.", 403)
    # Từ chối cũng là một quyết định duyệt: phải do người khác người lập (maker-checker).
    if actor.user_id == a["maker"]:
        raise DomainError("self_approval", "Người lập không được tự quyết định (duyệt hay từ chối) đề xuất của mình.", 403)
    # Cấp 2 chỉ do người duyệt cấp 2 quyết định; người duyệt cấp 1 không tự rút lại chữ ký bằng từ chối.
    if a["status"] == "PENDING_SECOND" and actor.role not in L2_APPROVERS:
        raise DomainError("role_forbidden", "Ở bước chờ duyệt cấp 2, chỉ người duyệt cấp 2 được từ chối.", 403)
    # Ma trận 9.4: người duyệt cấp 2 chỉ quyết định ở cấp 2, không thay người duyệt cấp 1.
    if a["status"] == "SUBMITTED" and actor.role not in L1_APPROVERS:
        raise DomainError("role_forbidden", "Ở bước duyệt cấp 1, chỉ chủ shop hoặc kế toán được từ chối.", 403)


# (trạng thái hiện tại, sự kiện) → (guard, hàm tính trạng thái mới)
Transition = tuple[Callable[[dict, Actor], None], Callable[[dict], str]]
TRANSITIONS: dict[tuple[str, str], Transition] = {
    ("PROPOSED", "submit"): (_guard_submit, lambda a: "SUBMITTED"),
    ("NEEDS_REVIEW", "submit"): (_guard_submit, lambda a: "SUBMITTED"),
    ("SUBMITTED", "approve"): (_guard_l1, lambda a: "APPROVED" if a["required_approvals"] <= 1 else "PENDING_SECOND"),
    ("PENDING_SECOND", "approve"): (_guard_l2, lambda a: "APPROVED"),
    ("SUBMITTED", "reject"): (_guard_reject, lambda a: "REJECTED"),
    ("PENDING_SECOND", "reject"): (_guard_reject, lambda a: "REJECTED"),
    ("APPROVED", "send"): (_guard_send, lambda a: "SENT_EXTERNAL"),
}


def apply(a: dict, event: str, actor: Actor) -> tuple[str, str]:
    """Kiểm guard và trả (trạng thái cũ, trạng thái mới). Không tự ghi; service lo lưu + audit."""
    _not_agent(a, actor)  # agent bị chặn trước cả kiểm trạng thái
    key = (a["status"], event)
    if key not in TRANSITIONS:
        if event == "send" and a["status"] in ("SUBMITTED", "PENDING_SECOND", "PROPOSED"):
            raise DomainError("approver_missing", "Chưa đủ chữ ký duyệt, không thể gửi ra ngoài.")
        raise DomainError("wrong_state", f"Không thể '{event}' khi hành động đang ở trạng thái {a['status']}.")
    guard, nxt = TRANSITIONS[key]
    guard(a, actor)
    return a["status"], nxt(a)


def allowed_events(a: dict, actor: Actor) -> list[str]:
    out = []
    for (state, event), (guard, _) in TRANSITIONS.items():
        if state != a["status"]:
            continue
        try:
            guard(a, actor)
            out.append(event)
        except DomainError:
            pass
    return out
