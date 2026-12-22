"""Máy trạng thái của một hành động đề xuất (Sequence Diagram V1, sơ đồ 4 và 5).

  PROPOSED ─duyệt lượt 1─┬─(cần 1 người)──────────────► kiểm lại bằng rule ─┬─► APPROVED
                         └─(cần 2 người)─► REVIEWED ─duyệt lượt 2─────────────┘   └─► CANCELLED (tiền đã về / trùng)
  PROPOSED, REVIEWED ─từ chối─► REJECTED
  PROPOSED, REVIEWED ─yêu cầu bổ sung─► PROPOSED (xóa các lượt duyệt, duyệt lại từ lượt 1)
  APPROVED ─ghi đã làm ngoài app─► COMPLETED_EXTERNALLY ─rule thấy đủ tiền─► CLOSED
                                                        └─thấy một phần─► PARTLY_RECOVERED ─thấy đủ─► CLOSED
  Không thu hồi được: lập hành động WRITE_OFF (chủ shop và một người nữa duyệt); duyệt xong thì cả hai CLOSED.

Chính sách duyệt (đề 6.4). Shop chọn thứ tự khi thiết lập, sửa được trong Cài đặt:
- ANY (mặc định): kế toán hoặc chủ shop duyệt đều được, một người là đủ với khoản trong hạn mức. Việc cần hai người thì
  phải có chủ shop và một người nữa (kế toán hoặc người duyệt thay), ai ký trước cũng được.
- ACCOUNTANT_FIRST: kế toán ký lượt 1, chủ shop hoặc người duyệt thứ hai ký lượt 2. Chủ shop chỉ ký lượt 1 khi shop không còn
  kế toán nào khác người lập. Ghi lỗ: kế toán rồi chủ shop, không ai thay được.
- Chủ shop luôn được từ chối hoặc yêu cầu bổ sung ngay ở lượt 1.
- Mỗi lượt là một người có tên, khác người lập và khác người duyệt lượt trước. Riêng ghi lỗ (WRITE_OFF) người lập được ký một
  lượt, vì luôn cần đủ hai vai khác nhau.
- Agent và tài khoản hệ thống không bao giờ duyệt, không bao giờ thực thi.
- Duyệt chỉ đổi trạng thái. App không chuyển tiền, không ghi sổ, không gửi gì ra ngoài.
"""
from __future__ import annotations

from dataclasses import dataclass

PROPOSED, REVIEWED, APPROVED, REJECTED, CANCELLED = "PROPOSED", "REVIEWED", "APPROVED", "REJECTED", "CANCELLED"
COMPLETED_EXTERNALLY, PARTLY_RECOVERED, CLOSED = "COMPLETED_EXTERNALLY", "PARTLY_RECOVERED", "CLOSED"
STATUSES = (PROPOSED, REVIEWED, APPROVED, REJECTED, CANCELLED, COMPLETED_EXTERNALLY, PARTLY_RECOVERED, CLOSED)
TERMINAL = {REJECTED, CANCELLED, CLOSED}
PENDING_APPROVAL = {PROPOSED, REVIEWED}
TRACKING = {COMPLETED_EXTERNALLY, PARTLY_RECOVERED}
# Hành động đã được duyệt và còn hiệu lực: dùng để phát hiện hành động trùng khi kiểm lại.
LIVE_APPROVED = {APPROVED, COMPLETED_EXTERNALLY, PARTLY_RECOVERED, CLOSED}
# Việc ghi sổ: người làm xong là xong, không phải chờ đối tác trả tiền như đòi nợ hay hoàn khách.
BOOK_WORK = {"LEDGER_FIX", "LINK_CORRECTION", "RECEIPT_ENTRY", "WRITE_OFF"}


def finished(a: dict) -> bool:
    return a["status"] in TERMINAL or (a["status"] == COMPLETED_EXTERNALLY and a["action_type"] in BOOK_WORK)

ANY, ACCOUNTANT_FIRST = "any", "accountant_first"  # thứ tự duyệt shop chọn
L1_ROLES = {"accountant", "owner"}
L2_ROLES = {"owner", "approver2"}
OUTCOME_ROLES = {"accountant", "owner"}
DECISIONS = ("approve", "reject", "request_info")


class DomainError(Exception):
    def __init__(self, code: str, message: str, http: int = 409):
        super().__init__(message)
        self.code, self.message, self.http = code, message, http


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str  # owner | accountant | approver2 | rm | agent | system
    name: str = ""


def _human(actor: Actor) -> None:
    if actor.role in ("agent", "system"):
        raise DomainError("agent_cannot_approve", "Tài khoản agent hoặc hệ thống không được duyệt hay ghi kết quả.", 403)


def level(a: dict) -> int:
    """Lượt duyệt đang chờ: 1 khi PROPOSED, 2 khi REVIEWED."""
    if a["status"] == PROPOSED:
        return 1
    if a["status"] == REVIEWED:
        return 2
    raise DomainError("wrong_state", f"Hành động đang ở trạng thái {a['status']}, không chờ duyệt.")


def guard_decision(a: dict, actor: Actor, decision: str, accountant_available: bool = True, order: str = ANY) -> int:
    """Kiểm người này có được ra quyết định ở lượt hiện tại không. Trả về lượt (1 hoặc 2).

    accountant_available: shop có kế toán nào khác người lập để ký lượt 1 không.
    order: thứ tự duyệt shop chọn khi thiết lập (ANY hoặc ACCOUNTANT_FIRST)."""
    _human(actor)
    if decision not in DECISIONS:
        raise DomainError("bad_request", f"Quyết định không hợp lệ: {decision}.", 422)
    lv = level(a)
    first, write_off = a.get("approval_1") or {}, a["action_type"] == "WRITE_OFF"
    if lv == 2 and first.get("role") == "owner":  # chủ shop đã ký: người thứ hai kiểm tra chéo
        roles, who = {"accountant", "approver2"}, "kế toán hoặc người duyệt thay"
    elif write_off and order == ACCOUNTANT_FIRST:
        roles, who = (({"accountant"}, "kế toán"), ({"owner"}, "chủ shop"))[lv - 1]
    elif lv == 1:
        roles, who = L1_ROLES, "kế toán hoặc chủ shop"
    elif order == ACCOUNTANT_FIRST or (a.get("maker_info") or {}).get("role") == "owner" and not write_off:
        roles, who = L2_ROLES, "chủ shop hoặc người duyệt thứ hai"  # chủ shop tự lập thì đã đồng ý, người khác ký thay lượt 2
    else:
        roles, who = {"owner"}, "chủ shop"
    if actor.role not in roles:
        raise DomainError("role_forbidden", f"{'Ghi lỗ: lượt' if write_off else 'Lượt'} duyệt {lv} do {who} thực hiện.", 403)
    # Ghi lỗ luôn cần hai vai khác nhau nên người lập được ký một lượt.
    if actor.user_id == first.get("user_id") or (actor.user_id == a.get("maker") and not write_off):
        raise DomainError("self_approval", "Người duyệt phải khác người lập đề xuất và người duyệt lượt trước.", 403)
    if lv == 1 and decision == "approve" and actor.role == "owner" and order == ACCOUNTANT_FIRST and accountant_available:
        raise DomainError("accountant_first", "Kế toán duyệt trước, chủ shop duyệt sau.", 403)
    return lv


def after_approve(a: dict, lv: int) -> str:
    """Trạng thái sau một lượt đồng ý. "FINAL" nghĩa là đủ chữ ký, service phải kiểm lại bằng rule."""
    if lv == 1 and a["required_approvals"] >= 2:
        return REVIEWED
    return "FINAL"


def guard_outcome(a: dict, actor: Actor, kind: str) -> None:
    _human(actor)
    if actor.role not in OUTCOME_ROLES:
        raise DomainError("role_forbidden", "Chỉ kế toán hoặc chủ shop ghi kết quả xử lý.", 403)
    if a["action_type"] == "WRITE_OFF":
        raise DomainError("wrong_state", "Hành động xóa nợ đóng khi đủ hai người duyệt, không ghi kết quả.")
    if kind == "executed" and a["status"] != APPROVED:
        raise DomainError("wrong_state", f"Chỉ ghi 'đã thực hiện' khi hành động đã duyệt (đang là {a['status']}).")
    if kind in ("partner_reply", "write_off") and a["status"] not in TRACKING:
        raise DomainError("wrong_state", f"Chỉ ghi phản hồi hoặc đề xuất xóa nợ khi đang theo dõi (đang là {a['status']}).")


def allowed_decisions(a: dict, actor: Actor, accountant_available: bool = True, order: str = ANY) -> list[str]:
    """Các quyết định người này bấm được trên hành động (UI dùng để bật/tắt nút)."""
    if a["status"] not in PENDING_APPROVAL:
        return []
    out = []
    for decision in DECISIONS:
        try:
            guard_decision(a, actor, decision, accountant_available, order)
            out.append(decision)
        except DomainError:
            pass
    return out


def allowed_outcomes(a: dict, actor: Actor) -> list[str]:
    out = []
    for kind in ("executed", "partner_reply", "write_off"):
        try:
            guard_outcome(a, actor, kind)
            out.append(kind)
        except DomainError:
            pass
    return out
