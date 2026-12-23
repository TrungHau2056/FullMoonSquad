"""Vòng đời hành động: lập đề xuất → duyệt → kiểm lại bằng rule → làm ngoài app → theo dõi → đóng.

Sequence Diagram V1, sơ đồ 3, 4 và 5. App chỉ đổi trạng thái và ghi audit: không chuyển tiền,
không ghi sổ, không gửi gì cho đối tác. Việc thật do người làm ở ngoài và nhập lại mã tham chiếu.
"""
from __future__ import annotations

from datetime import datetime

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..agents.runner import Steps, drive
from ..audit.log import VN_TZ
from ..ingest.pii import redact
from ..rules.context import REFUND_DONE, vnd
from ..rules.routing import MANUAL_TYPES, action_label, recommended_actions, required_approvals
from ..validator.validator import internal_codes
from . import fsm
from .fsm import Actor, DomainError

# Bằng chứng nào đóng được hành động nào (sơ đồ 5): đòi tiền đóng khi tiền về ngân hàng,
# hoàn tiền đóng khi có bản ghi hoàn, sửa sổ đóng khi bút toán đã vào sổ.
EVIDENCE_KIND = {
    "CLAIM_CARRIER": "bank_credit", "CLAIM_PROVIDER": "bank_credit", "PROVIDER_REQUEST": "bank_credit",
    "REFUND": "refund", "COLLECT_BALANCE": "bank_credit", "CASH_SHORTAGE_REVIEW": "journal",
    "LEDGER_FIX": "journal", "LINK_CORRECTION": "journal", "RECEIPT_ENTRY": "journal",
}
EVIDENCE_LABEL = {"bank_credit": "báo có ngân hàng", "refund": "bản ghi hoàn tiền", "journal": "bút toán trong sổ"}
SYSTEM_MAKER = "system:rule-engine"


# Việc cần nhắn đối tác: AI soạn được tin. Tin cho khách hay cửa hàng thì UI có mẫu sẵn, không gọi AI.
MESSAGE_TYPES = ("CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST")


def now() -> str:
    return datetime.now(VN_TZ).isoformat(timespec="seconds")


def finding_status(f: dict) -> str:
    """Trạng thái finding theo Sequence Diagram: MATCHED, WAIT, OPEN, NEEDS_REVIEW, DATA_MISSING.

    Rule engine ghi sẵn trường `status` thì dùng luôn (cùng định nghĩa với bộ số báo cáo); không có thì suy ra.
    """
    if f.get("status"):
        return f["status"]
    code = f.get("root_cause_code")
    if code is None:
        missing = {"missing_contract", "missing_contract_effective_date", "unsupported_card_rail", "missing_source"}
        return "DATA_MISSING" if missing & set(f.get("data_issues") or []) else "NEEDS_REVIEW"
    if code == "IN_TRANSIT" or f.get("money_state") in ("NOT_COLLECTED", "IN_TRANSIT"):
        return "WAIT"
    if not f.get("is_exception"):
        return "MATCHED"
    return "OPEN"


def _stamp(actor: Actor, comment: str = "") -> dict:
    return dict(user_id=actor.user_id, name=actor.name, role=actor.role, at=now(), comment=redact(comment or ""))


OUTGOING_TYPES = {"CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST", "REFUND", "COLLECT_BALANCE"}  # có tin gửi đối tác hoặc khách


class ApprovalService:
    def __init__(self, conn, bus: ev.EventBus, runner=None, staff: dict[str, dict] | None = None):
        """staff: mã người dùng → role, merchant_id. Không truyền thì coi như shop nào cũng có kế toán."""
        self.conn, self.bus, self.runner, self.staff = conn, bus, runner, staff

    def _accountant_available(self, a: dict) -> bool:
        return self.staff is None or any(
            u["role"] == "accountant" and u["merchant_id"] == a["merchant_id"] and uid != a["maker"]
            for uid, u in self.staff.items())

    # ------------------------------------------------------------ đọc
    def get(self, merchant_id: str, action_id: str) -> dict:
        a = repo.action(self.conn, merchant_id, action_id)
        if not a:
            raise DomainError("not_found", f"Không có hành động {action_id} trong merchant của phiên.", 404)
        return a

    def order(self, merchant_id: str) -> str:
        return repo.approval_order(self.conn, merchant_id)

    def view(self, a: dict, actor: Actor, order: str | None = None) -> dict:
        """order: thứ tự duyệt của shop. Dựng cả danh sách thì đọc một lần rồi truyền vào."""
        return a | dict(allowed_decisions=fsm.allowed_decisions(a, actor, self._accountant_available(a), order or self.order(a["merchant_id"])),
                        allowed_outcomes=fsm.allowed_outcomes(a, actor))

    def _finding(self, merchant_id: str, finding_id: str) -> dict:
        f = repo.finding(self.conn, merchant_id, finding_id)
        if not f:
            raise DomainError("not_found", f"Không có finding {finding_id} trong merchant của phiên.", 404)
        return f

    def _new_id(self, merchant_id: str, order_id: str, preferred: str | None = None) -> str:
        """Hành động rule đề xuất giữ mã của đề xuất (ACT-<đơn>-<thứ tự>); hành động khác lấy số kế tiếp."""
        used = {a["action_id"] for a in repo.actions(self.conn, merchant_id, order_id)}
        if preferred and preferred not in used:
            return preferred
        f = repo.finding(self.conn, merchant_id, order_id)
        n = max([len(recommended_actions(f)) if f else 0] + [int(x.rsplit("-", 1)[1]) for x in used]) + 1
        while f"ACT-{order_id}-{n}" in used:
            n += 1
        return f"ACT-{order_id}-{n}"

    def _live_same_type(self, merchant_id: str, order_id: str, action_type: str) -> dict | None:
        return next((x for x in repo.actions(self.conn, merchant_id, order_id)
                     if x["action_type"] == action_type and x["status"] not in fsm.TERMINAL), None)

    def _save(self, a: dict, actor_id: str, before: str | None, event: str, **extra) -> None:
        a["updated_at"] = now()
        a.setdefault("history", []).append(dict(event=event, before=before, after=a["status"], by=actor_id,
                                                at=a["updated_at"]))
        with db.transaction(self.conn):
            repo.save_action(self.conn, a)
            self.bus.publish(ev.ACTION_STATUS_CHANGED, actor=actor_id, merchant_id=a["merchant_id"],
                             subject_id=a["action_id"],
                             payload=dict(event=event, before=before, after=a["status"], owner=a.get("owner"),
                                          action_type=a["action_type"], label=a["label"], amount_vnd=a["amount_vnd"],
                                          required_approvals=a["required_approvals"],
                                          external_ref=(a.get("outcome") or {}).get("external_ref"), **extra))

    def _base(self, f: dict, rec: dict, source: str, maker: str, maker_info: dict) -> dict:
        return dict(
            action_id=self._new_id(f["merchant_id"], f["order_id"], rec.get("action_id")), finding_id=f["finding_id"],
            merchant_id=f["merchant_id"], order_id=f["order_id"], action_type=rec["action_type"],
            label=rec.get("label") or action_label(rec["action_type"], f.get("root_cause_code"), f.get("method")), amount_vnd=int(rec["amount_vnd"]), currency="VND",
            owner=rec.get("owner") or f.get("owner") or "", recipient=rec.get("recipient"),
            required_approvals=self._approvals_needed(f["merchant_id"], rec["action_type"], int(rec["amount_vnd"])),
            priority=f["priority"], status=fsm.PROPOSED, source=source, maker=maker, maker_info=maker_info,
            draft=None, ai_run_id=None, approval_1=None, approval_2=None, rejection=None, cancel_reason=None,
            info_requests=[], outcome=None, replies=[], recovered_vnd=0, write_off_for=None,
            evidence_refs=list(f["evidence_refs"]), recheck_date=f.get("recheck_date"), created_at=now())

    def _approvals_needed(self, merchant_id: str, action_type: str, amount: int) -> int:
        return required_approvals(action_type, amount, repo.approval_limit(self.conn, merchant_id))

    # ------------------------------------------------------------ sơ đồ 3: lập đề xuất
    def recommendations(self, f: dict, limit: int | None = None) -> list[dict]:
        """limit: hạn mức một người duyệt của shop. Dựng cả danh sách đơn thì đọc một lần rồi truyền vào."""
        if finding_status(f) not in ("OPEN", "NEEDS_REVIEW", "DATA_MISSING"):
            return []
        return recommended_actions(f, repo.approval_limit(self.conn, f["merchant_id"]) if limit is None else limit)

    def handled_orders(self, merchant_id: str, findings: list[dict]) -> set[str]:
        """Đơn còn lệch trong dữ liệu nguồn nhưng mọi việc đề xuất đều đã làm xong, ít nhất một việc không bị từ chối.

        Kết quả đối soát không đổi theo thao tác trong app; đơn chỉ thành "đã khớp" khi nguồn có dữ liệu mới. Tổng quan và
        trợ lý AI cần số này để không báo "cần xử lý" cho đơn người dùng đã xử lý xong."""
        done: dict[str, list[dict]] = {}
        for a in repo.actions(self.conn, merchant_id):
            done.setdefault(a["order_id"], []).append(a)
        limit = repo.approval_limit(self.conn, merchant_id) if done else 0
        return {f["order_id"] for f in findings if (acts := done.get(f["order_id"])) and all(map(fsm.finished, acts))
                and any(a["status"] != fsm.REJECTED for a in acts) and finding_status(f) not in ("MATCHED", "WAIT")
                and {r["action_type"] for r in self.recommendations(f, limit)} <= {a["action_type"] for a in acts}}

    def settled(self, merchant_id: str, findings: list[dict]) -> list[dict]:
        """Trừ phần tiền đã thu, đã ghi lỗ hoặc đã hoàn xong khỏi số còn thiếu/thừa của từng đơn, để số tổng khớp với thẻ việc."""
        back: dict[str, int] = {}
        for a in repo.actions(self.conn, merchant_id):
            if a["action_type"] == "REFUND" and a["status"] == fsm.CLOSED or (a.get("cancel_reason") or {}).get("code") == "money_arrived":
                now_ = a["amount_vnd"]
            else:
                # phần thấy qua sao kê đã nhập thì kết quả đối soát trừ rồi, không trừ lần nữa
                now_ = 0 if a["action_type"] in fsm.BOOK_WORK | {"REFUND"} else \
                    (a.get("recovered_vnd") or 0) - (a.get("recovered_in_source_vnd") or 0) + (a.get("written_off_vnd") or 0)
            back[a["order_id"]] = back.get(a["order_id"], 0) + now_

        def left(f: dict) -> dict:
            exp, got = f["open_exposure_vnd"], back.get(f["order_id"], 0)
            return f | dict(open_exposure_vnd=max(exp - got, 0) if exp > 0 else min(exp + got, 0)) if got and exp else f
        return [left(f) for f in findings]

    def draft(self, *args, **kw) -> dict:
        return drive(self.draft_steps(*args, **kw))

    def draft_steps(self, merchant_id: str, finding_id: str, actor: Actor, *, action_type: str | None = None,
                    manual: dict | None = None, rule_text: str | None = None, simulate: str | None = None) -> Steps:
        """AI viết bản nháp cho hành động rule đề xuất, hoặc lưu hành động người tự viết. Kết quả: PROPOSED.

        `rule_text` khác None: lưu nguyên đề xuất của rule (loại, số tiền do rule định), không gọi AI. Người lập là hệ thống,
        nên kế toán duyệt lượt 1 được mà không phải tự duyệt việc mình lập.

        AI trượt kiểm tra hoặc không trả lời: không tạo hành động, trạng thái và ưu tiên của rule giữ nguyên.
        """
        f = self._finding(merchant_id, finding_id)
        status = finding_status(f)
        if status in ("MATCHED", "WAIT"):
            raise DomainError("no_action_needed", "Đơn này khớp hoặc tiền còn trong hạn về: không cần hành động.")
        if actor.role not in ("owner", "accountant"):
            raise DomainError("role_forbidden", "Chỉ kế toán hoặc chủ shop lập đề xuất.", 403)
        recs = self.recommendations(f)

        if manual is not None:
            atype = manual["action_type"]
            if atype not in MANUAL_TYPES:
                raise DomainError("bad_request", f"Không lập tay được loại hành động {atype}.", 422)
            rec = next((r for r in recs if r["action_type"] == atype), None) or dict(action_type=atype, owner=f.get("owner"))
            self._check_outgoing(atype, manual.get("text"))
            rec = {k: v for k, v in rec.items() if k != "amount_vnd"} | dict(amount_vnd=int(manual["amount_vnd"]))
            run, source, maker, info = None, "manual", actor.user_id, _stamp(actor)
            content = dict(draft=dict(text=redact(manual.get("text") or ""), evidence_refs=list(f["evidence_refs"]),
                                      written_by="human"))
        elif rule_text is not None:
            rec = next((r for r in recs if r["action_type"] == action_type), None)
            if rec is None:
                raise DomainError("no_recommendation", "Rule không đề xuất loại hành động này cho đơn.", 409)
            self._check_outgoing(action_type, rule_text)
            run, source, maker = None, "system", SYSTEM_MAKER
            info = dict(user_id=SYSTEM_MAKER, name="Rule engine", role="system", at=now(), requested_by=actor.user_id)
            content = dict(draft=dict(text=redact(rule_text), evidence_refs=list(f["evidence_refs"]), written_by="rule"))
        else:
            if not recs:
                raise DomainError("no_recommendation", "Rule chưa có hành động đề xuất cho ca này; hãy lập tay.", 409)
            rec = next((r for r in recs if r["action_type"] == action_type), None) if action_type else \
                next((r for r in recs if not self._live_same_type(merchant_id, f["order_id"], r["action_type"])), None)
            if rec is None:
                raise DomainError("duplicate_action", "Các hành động rule đề xuất cho ca này đã được lập.", 409)
            self._no_duplicate(f, rec["action_type"])
            if self.runner is None:
                raise DomainError("llm_unavailable", "Chưa cấu hình AI.", 503)
            candidate = rec | dict(action_id=self._new_id(merchant_id, f["order_id"], rec["action_id"]),
                                   recheck_date=f.get("recheck_date"))
            inv = None
            if status == "NEEDS_REVIEW" or f.get("needs_ai"):  # chứng từ mâu thuẫn: Investigator gợi ý nguyên nhân trước
                inv = yield from self.runner.steps("investigator", merchant_id, f["order_id"], actor.user_id, simulate=simulate,
                                                   budget_s=config.AI_INVESTIGATE_BUDGET_S)
            run = yield from self.runner.steps("advisor", merchant_id, f["order_id"], actor.user_id, action=candidate,
                                               investigation=inv, simulate=simulate, budget_s=config.AI_DRAFT_BUDGET_S)
            if run["status"] != "VALID":
                return dict(action=None, ai_run=run, investigation=inv, finding_status=status,
                            message="Chưa có bản nháp AI. Kết quả rule giữ nguyên; thử lại hoặc tự viết hành động.")
            out = run["output"]
            rec, source, maker = candidate, "ai", "agent:advisor"
            info = dict(user_id="agent:advisor", name="Agent Advisor", role="agent", at=now(), requested_by=actor.user_id)
            found = (inv or {}).get("output")
            content = dict(ai_run_id=run["run_id"], draft=dict(
                text=out["text"], kind=out["kind"], evidence_refs=out["evidence_refs"],
                assumptions=out.get("assumptions", []), written_by="ai",
                suggested_cause=(found or {}).get("root_cause_code"),
                # Người duyệt đọc phần này; Advisor chỉ nhận mã và ID (runner.handoff).
                investigation={k: found[k] for k in ("status", "confidence", "summary", "hypotheses", "next_record_to_check",
                                                     "proposed_link", "notes")} if found else None))
        with db.transaction(self.conn):
            # Kiểm ngay lúc ghi: AI viết mất vài giây, trong lúc đó người khác có thể đã lập hành động cùng loại.
            self._no_duplicate(f, rec["action_type"])
            if rec["action_type"] == "REFUND":
                self._check_refund(f, int(rec["amount_vnd"]))
            a = self._base(f, rec, source, maker, info) | content
            self._save(a, a["maker"], None, "draft")
            self.bus.publish(ev.APPROVAL_REQUESTED, actor=a["maker"], merchant_id=merchant_id, subject_id=a["action_id"],
                             payload=dict(action_id=a["action_id"], maker=a["maker"], amount_vnd=a["amount_vnd"],
                                          required_approvals=a["required_approvals"], reason=a["label"],
                                          source=a["source"]))
        return dict(action=a, ai_run=run, finding_status=status, message=None)

    def message(self, *args, **kw) -> dict:
        return drive(self.message_steps(*args, **kw))

    def _message_open(self, merchant_id: str, action_id: str, actor: Actor) -> dict:
        a = self.get(merchant_id, action_id)
        fsm.guard_outcome(a, actor, "executed")  # chỉ kế toán, chủ shop; việc đã tạo xong và chưa làm
        return a

    def message_steps(self, merchant_id: str, action_id: str, actor: Actor, *, text: str | None = None,
                      simulate: str | None = None) -> Steps:
        """Tin nhắn của một việc đã tạo, tách khỏi bước tạo việc. Có `text`: lưu chữ người viết, không gọi AI.
        Không có: Advisor soạn mẫu gửi đối tác. Chỉ đổi lời nhắn, không đổi số tiền, trạng thái hay lượt duyệt."""
        a, run = self._message_open(merchant_id, action_id, actor), None
        self._check_outgoing(a["action_type"], text)
        if text is None:
            if a["action_type"] not in MESSAGE_TYPES:
                raise DomainError("no_message", "Việc này không cần AI soạn tin.", 409)
            if self.runner is None:
                raise DomainError("llm_unavailable", "Chưa cấu hình AI.", 503)
            run = yield from self.runner.steps("advisor", merchant_id, a["order_id"], actor.user_id, action_id=action_id,
                                               simulate=simulate, budget_s=config.AI_DRAFT_BUDGET_S)
            if run["status"] != "VALID" or run["output"]["kind"] != "claim_draft":
                return dict(action=None, ai_run=run, message="AI chưa soạn được tin. Tự viết hoặc thử lại sau.")
        with db.transaction(self.conn):
            a = self._message_open(merchant_id, action_id, actor)  # AI viết mất vài giây: việc có thể đã làm xong
            if run:
                out = run["output"]
                a["ai_run_id"] = run["run_id"]
                a["draft"] = dict(text=out["text"], kind=out["kind"], evidence_refs=out["evidence_refs"],
                                  assumptions=out.get("assumptions", []), written_by="ai")
            else:
                old = a.get("draft") or {}
                a["draft"] = old | dict(text=redact(text), edited_by=actor.user_id,
                                        written_by="ai" if old.get("written_by") == "ai" else "human")
            self._save(a, actor.user_id, a["status"], "message")
        return dict(action=a, ai_run=run, message=None)

    def _check_refund(self, f: dict, amount: int) -> None:
        """Không hoàn quá số khách đã trả cho đơn, trừ phần đã hoàn và phần đang chờ hoàn ở đề xuất khác."""
        scope = db.MerchantScope(self.conn, f["merchant_id"])
        paid = sum(int(p["amount_vnd"] or 0) for p in scope.table("payments", order_id=f["order_id"])
                   if p["status"] in ("CAPTURED", "PARTIAL"))
        paid += sum(int(x["cod_amount_vnd"] or 0) for x in scope.table("cod_shipments", order_id=f["order_id"])
                    if x["cod_collected"] == "Y")
        done = sum(int(r["amount_vnd"] or 0) for r in scope.table("refunds", order_id=f["order_id"])
                   if (r["status"] or "").upper() in REFUND_DONE)
        others = sum(x["amount_vnd"] for x in repo.actions(self.conn, f["merchant_id"], f["order_id"])
                     if x["action_type"] == "REFUND" and x["status"] not in (fsm.REJECTED, fsm.CANCELLED))
        left = max(0, paid - done - others)
        if amount <= 0:
            raise DomainError("refund_amount_required", "Số tiền hoàn phải lớn hơn 0.", 422)
        if amount > left:
            raise DomainError("refund_over_limit", f"Đơn này chỉ còn hoàn được tối đa {vnd(left)}: khách đã trả {vnd(paid)}, "
                              f"đã hoàn hoặc đang chờ hoàn {vnd(done + others)}.", 422)

    @staticmethod
    def _check_outgoing(atype: str, text: str | None) -> None:
        """Tin người dùng tự viết hoặc sửa cũng không được mang mã nội bộ ra ngoài."""
        found = internal_codes(text or "", outgoing=True) if atype in OUTGOING_TYPES else []
        if found:
            raise DomainError("internal_code_in_message", f"Tin gửi đi còn mã hoặc chữ nội bộ: {', '.join(found)}. "
                              "Xóa rồi thử lại.", 422)

    def _no_duplicate(self, f: dict, atype: str) -> None:
        dup = self._live_same_type(f["merchant_id"], f["order_id"], atype)
        if dup:
            raise DomainError("duplicate_action", f"Ca này đã có hành động {dup['action_id']} cùng loại đang xử lý.")

    # ------------------------------------------------------------ sơ đồ 4: duyệt
    def decide(self, merchant_id: str, action_id: str, actor: Actor, decision: str, comment: str = "",
               text: str | None = None, task: dict | None = None) -> dict:
        """Đọc trạng thái, kiểm quyền và ghi nằm chung một giao dịch: hai người bấm cùng lúc thì người sau thấy kết quả
        của người trước và bị từ chối (wrong_state)."""
        denied = None
        with db.transaction(self.conn):
            a = self.get(merchant_id, action_id)
            try:
                lv = fsm.guard_decision(a, actor, decision, self._accountant_available(a), self.order(merchant_id))
            except DomainError as e:
                denied = e
            else:
                if decision == "approve":
                    self._check_outgoing(a["action_type"], text)
                if decision == "approve" and text is not None and text != (a.get("draft") or {}).get("text"):
                    a["draft"] = (a.get("draft") or {}) | dict(text=redact(text), edited_by=actor.user_id)
                if decision == "approve" and task:
                    a["task"] = task | dict(title=redact(task.get("title") or ""), channel=redact(task.get("channel") or ""))
                self._apply_decision(a, actor, lv, decision, comment)
        if denied:  # ghi ngoài giao dịch, vì lỗi ném ra trong giao dịch sẽ xóa luôn dòng nhật ký này
            self.bus.publish(ev.ACCESS_DENIED, actor=actor.user_id, merchant_id=merchant_id, subject_id=action_id,
                             payload=dict(reason=denied.code, decision=decision, status=a["status"], role=actor.role))
            raise denied
        return self.view(a, actor)

    def _apply_decision(self, a: dict, actor: Actor, lv: int, decision: str, comment: str) -> None:
        if decision in ("reject", "request_info") and not (comment or "").strip():
            raise DomainError("reason_required", "Từ chối hoặc yêu cầu bổ sung phải có lý do.", 422)
        before = a["status"]
        stamp = _stamp(actor, comment) | dict(level=lv, decision=decision)
        if decision == "approve":
            a[f"approval_{lv}"] = stamp
            nxt = fsm.after_approve(a, lv)
            if nxt == fsm.REVIEWED:
                a["status"] = fsm.REVIEWED
            else:
                reason = self._recheck(a)
                a["status"] = fsm.CANCELLED if reason else fsm.APPROVED
                a["cancel_reason"] = reason
                # Mốc để biết tiền nào về sau khi duyệt: số đã duyệt là phần còn thiếu tại thời điểm này.
                a["received_base_vnd"] = (repo.finding(self.conn, a["merchant_id"], a["finding_id"]) or {}).get("received_vnd") or 0
        elif decision == "reject":
            a["status"], a["rejection"] = fsm.REJECTED, stamp
        else:  # request_info: quay về người lập, các lượt duyệt đã có bị xóa
            a["info_requests"].append(stamp)
            a["status"], a["approval_1"], a["approval_2"] = fsm.PROPOSED, None, None
        self.bus.publish(ev.APPROVAL_COMPLETED, actor=actor.user_id, merchant_id=a["merchant_id"],
                         subject_id=a["action_id"],
                         payload=dict(decision=decision, level=lv, approver=actor.user_id, comment=stamp["comment"]))
        self._save(a, actor.user_id, before, decision)
        repo.save_decision(self.conn, a["action_id"], stamp)
        if a["action_type"] == "WRITE_OFF" and a["status"] == fsm.APPROVED:
            self._close_write_off(a, actor)

    def _recheck(self, a: dict) -> dict | None:
        """Kiểm lại bằng rule sau lượt duyệt cuối. Trả về lý do hủy, hoặc None nếu vẫn cần làm."""
        others = [x for x in repo.actions(self.conn, a["merchant_id"], a["order_id"])
                  if x["action_id"] != a["action_id"] and x["action_type"] == a["action_type"]
                  and x["status"] in fsm.LIVE_APPROVED and x["action_type"] not in ("WRITE_OFF", "RECEIPT_ENTRY")]
        if others:
            return dict(code="duplicate_action", message=f"Đã có hành động {others[0]['action_id']} cùng loại được duyệt.")
        f = repo.finding(self.conn, a["merchant_id"], a["finding_id"])
        if a["action_type"] == "WRITE_OFF" and not self._still_owed(a, f):
            return dict(code="resolved", message="Tiền đã về trong lúc chờ duyệt: số ghi lỗ này không còn đúng.")
        if a["action_type"] not in ("WRITE_OFF", "RECEIPT_ENTRY") and (not f or finding_status(f) in ("MATCHED", "WAIT")):
            return dict(code="resolved", message="Rule chạy lại: đơn đã khớp hoặc tiền đang trong hạn về.")
        kind = EVIDENCE_KIND.get(a["action_type"])
        if kind and kind != "journal" and self._evidence_total(a, kind) >= a["amount_vnd"] > 0:
            return dict(code="money_arrived", message=f"Đã thấy {EVIDENCE_LABEL[kind]} đủ số tiền trước khi làm.")
        return None

    def _still_owed(self, w: dict, f: dict | None) -> bool:
        """Khoản ghi lỗ còn nằm trong phần chưa thu được của yêu cầu đòi tiền không."""
        parent = repo.action(self.conn, w["merchant_id"], w["write_off_for"]) if w.get("write_off_for") else None
        if not f or finding_status(f) in ("MATCHED", "WAIT"):
            return False
        return not parent or (parent["status"] not in fsm.TERMINAL and w["amount_vnd"] <= parent["amount_vnd"] - parent["recovered_vnd"])

    def _drop_stale_write_offs(self, claim: dict, actor_id: str) -> None:
        f = repo.finding(self.conn, claim["merchant_id"], claim["finding_id"])
        for w in repo.actions(self.conn, claim["merchant_id"], claim["order_id"]):
            if w["write_off_for"] == claim["action_id"] and w["status"] in fsm.PENDING_APPROVAL and not self._still_owed(w, f):
                before = w["status"]
                w |= dict(status=fsm.CANCELLED, cancel_reason=dict(code="resolved", message="Tiền đã về trong lúc chờ duyệt."))
                self._save(w, actor_id, before, "recalculated")

    def recalculated(self, merchant_id: str, order_ids: set[str], actor: Actor) -> int:
        """Đơn vừa đối soát lại ra số khác: đề xuất còn chờ duyệt phải theo số mới. Đã gửi đi thì giữ nguyên và theo dõi tiền về.

        Rule không còn đề xuất việc đó thì hủy; số tiền đổi thì xóa chữ ký và lời nhắn cũ, duyệt lại từ lượt 1."""
        n = 0
        for a in repo.actions(self.conn, merchant_id):
            if a["order_id"] in order_ids and a["status"] in fsm.TRACKING:  # sao kê vừa nhập có thể chính là tiền đang chờ
                was = a["recovered_vnd"]
                n += self.track(a, SYSTEM_MAKER)["recovered_vnd"] != was
                continue
            if a["order_id"] in order_ids and a["status"] == fsm.APPROVED and EVIDENCE_KIND.get(a["action_type"]) == "bank_credit" \
                    and self._evidence_total(a, "bank_credit") >= a["amount_vnd"] > 0:  # chưa gửi đối tác thì thôi không gửi nữa
                a |= dict(status=fsm.CANCELLED, cancel_reason=dict(code="money_arrived", message="Tiền đã về đủ trước khi gửi yêu cầu."))
                self._save(a, SYSTEM_MAKER, fsm.APPROVED, "recalculated")
                n += 1
                continue
            # Đã duyệt nhưng chưa gửi mà tiền về một phần: số đã duyệt lớn hơn phần còn thiếu, phải duyệt lại theo số mới.
            unsent = a["status"] == fsm.APPROVED and self._from_statement(a, EVIDENCE_KIND.get(a["action_type"])) > 0
            if a["order_id"] not in order_ids or not (a["status"] in fsm.PENDING_APPROVAL or unsent) or a["source"] == "manual" \
                    or a["action_type"] in ("WRITE_OFF", "RECEIPT_ENTRY"):
                continue
            rec = next((r for r in self.recommendations(self._finding(merchant_id, a["finding_id"]))
                        if r["action_type"] == a["action_type"]), None)
            before = a["status"]
            if rec and rec["amount_vnd"] == a["amount_vnd"]:
                continue
            if rec:
                a |= dict(status=fsm.PROPOSED, amount_vnd=rec["amount_vnd"], required_approvals=rec["required_approvals"],
                          draft=None, approval_1=None, approval_2=None)
                repo.void_approvals(self.conn, a["action_id"], now())
            else:
                a |= dict(status=fsm.CANCELLED, cancel_reason=dict(
                    code="resolved", message="Đối soát lại theo biểu phí mới: đơn không còn cần việc này."))
            self._save(a, actor.user_id, before, "recalculated")
            n += 1
        return n

    # ------------------------------------------------------------ sơ đồ 5: làm ngoài app, theo dõi, đóng
    def outcome(self, merchant_id: str, action_id: str, actor: Actor, kind: str, *, note: str = "",
                external_ref: str = "", reply: str | None = None, amount_vnd: int | None = None,
                remind_on: str | None = None) -> dict:
        with db.transaction(self.conn):  # đọc trạng thái và ghi chung một giao dịch, như decide()
            return self._outcome(merchant_id, action_id, actor, kind, note, external_ref, reply, amount_vnd, remind_on)

    def _outcome(self, merchant_id: str, action_id: str, actor: Actor, kind: str, note: str, external_ref: str,
                 reply: str | None, amount_vnd: int | None, remind_on: str | None) -> dict:
        a = self.get(merchant_id, action_id)
        fsm.guard_outcome(a, actor, kind)
        before = a["status"]
        if kind == "executed":
            if not external_ref.strip():
                raise DomainError("reference_required", "Nhập mã tham chiếu của việc đã làm ngoài app.", 422)
            if amount_vnd is not None and amount_vnd > a["amount_vnd"]:
                raise DomainError("amount_over_action", f"Số tiền đã làm không được quá {vnd(a['amount_vnd'])} đã duyệt.", 422)
            if amount_vnd not in (None, a["amount_vnd"]) and a["action_type"] in fsm.BOOK_WORK:
                raise DomainError("amount_must_match", f"Bút toán phải ghi đủ {vnd(a['amount_vnd'])} đã duyệt.", 422)
            a["outcome"] = _stamp(actor, note) | dict(external_ref=redact(external_ref.strip()), remind_on=remind_on,
                                                       amount_vnd=a["amount_vnd"] if amount_vnd is None else amount_vnd)
            a["status"] = fsm.COMPLETED_EXTERNALLY
            self._save(a, actor.user_id, before, "executed")
            self.track(a, actor.user_id)
        elif kind == "partner_reply":
            # Phản hồi của đối tác chỉ được ghi lại: không tự đóng ca (sơ đồ 5).
            a["replies"].append(_stamp(actor, note) | dict(reply=reply or "pending"))
            self._save(a, actor.user_id, before, "partner_reply")
            self.track(a, actor.user_id)
        else:  # write_off: lập hành động xóa nợ cho phần chưa thu, cần hai người duyệt
            if not note.strip():
                raise DomainError("reason_required", "Đề xuất xóa nợ phải có lý do.", 422)
            remaining = a["amount_vnd"] - a["recovered_vnd"]
            if remaining <= 0 or finding_status(self._finding(merchant_id, a["finding_id"])) == "MATCHED":
                raise DomainError("nothing_to_write_off", "Đã thu đủ, không còn gì để xóa.")
            if any(x["write_off_for"] == a["action_id"] and x["status"] not in fsm.TERMINAL
                   for x in repo.actions(self.conn, merchant_id, a["order_id"])):
                raise DomainError("duplicate_action", "Đã có đề xuất xóa nợ cho hành động này.")
            f = self._finding(merchant_id, a["finding_id"])
            w = self._base(f, dict(action_type="WRITE_OFF", amount_vnd=remaining, owner=a["owner"]), "manual",
                           actor.user_id, _stamp(actor, note))
            w["write_off_for"] = a["action_id"]
            w["draft"] = dict(text=redact(note), evidence_refs=w["evidence_refs"], written_by="human")
            self._save(w, actor.user_id, None, "draft")
            self.bus.publish(ev.APPROVAL_REQUESTED, actor=actor.user_id, merchant_id=merchant_id,
                             subject_id=w["action_id"],
                             payload=dict(action_id=w["action_id"], maker=actor.user_id, amount_vnd=remaining,
                                          required_approvals=2, reason=w["label"], source="manual"))
            return dict(action=self.view(a, actor), write_off=self.view(w, actor))
        return dict(action=self.view(a, actor), write_off=None)

    def _from_statement(self, a: dict, kind: str) -> int:
        """Tiền về theo sao kê nhập sau khi duyệt. Số này đã nằm sẵn trong kết quả đối soát của đơn."""
        base = a.get("received_base_vnd")  # đề xuất duyệt từ trước khi có mốc này thì không suy đoán
        if kind != "bank_credit" or base is None:
            return 0
        f = repo.finding(self.conn, a["merchant_id"], a["finding_id"]) or {}
        return max(0, (f.get("received_vnd") or 0) - base)

    def _evidence_total(self, a: dict, kind: str) -> int:
        return self._from_statement(a, kind) + sum(
            r["amount_vnd"] for r in repo.demo_receipts(self.conn, a["merchant_id"], a["order_id"]) if r["kind"] == kind)

    def track(self, a: dict, actor_id: str) -> dict:
        """Tìm bằng chứng (báo có, bản ghi hoàn, bút toán) cho hành động đang theo dõi; đổi trạng thái nếu thấy."""
        if a["status"] not in fsm.TRACKING:
            return a
        kind = EVIDENCE_KIND.get(a["action_type"])
        if not kind:
            return a
        found = self._evidence_total(a, kind)
        newly = found - a["recovered_vnd"]
        if newly <= 0:
            return a
        before = a["status"]
        a |= dict(recovered_vnd=found, recovered_in_source_vnd=self._from_statement(a, kind))
        if found >= a["amount_vnd"]:
            a["status"] = fsm.CLOSED
        else:
            a["status"] = fsm.PARTLY_RECOVERED
        with db.transaction(self.conn):
            # Mỗi lần thấy tiền là một dòng nhật ký, kể cả khi trạng thái giữ nguyên (thu một phần lần hai).
            self._save(a, actor_id, before, "evidence_found", newly_vnd=newly, recovered_vnd=found)
            if kind == "bank_credit":
                self._propose_receipt_entry(a, newly)
                self._drop_stale_write_offs(a, actor_id)
        return a

    def _propose_receipt_entry(self, claim: dict, amount: int) -> None:
        """Tiền đối tác trả đã về ngân hàng: hệ thống soạn bút toán Nợ 112 / Có 131 để kế toán và chủ shop duyệt."""
        f = repo.finding(self.conn, claim["merchant_id"], claim["finding_id"])
        e = self._base(f, dict(action_type="RECEIPT_ENTRY", amount_vnd=amount, owner="merchant_finance"), "system",
                       SYSTEM_MAKER, dict(user_id=SYSTEM_MAKER, name="Rule engine", role="system", at=now()))
        e["write_off_for"] = None
        e["receipt_for"] = claim["action_id"]
        e["journal_lines"] = [dict(account_code="112", debit_vnd=amount, credit_vnd=0),
                              dict(account_code="131", debit_vnd=0, credit_vnd=amount)]
        e["draft"] = dict(text=f"Ghi nhận {amount:,} ₫ tiền về cho {claim['action_id']}: Nợ 112 / Có 131.".replace(",", "."),
                          evidence_refs=e["evidence_refs"], written_by="rule")
        self._save(e, SYSTEM_MAKER, None, "draft")

    def _close_write_off(self, w: dict, actor: Actor) -> None:
        w_before = w["status"]
        w["status"] = fsm.CLOSED
        self._save(w, actor.user_id, w_before, "write_off_approved")
        parent = repo.action(self.conn, w["merchant_id"], w["write_off_for"]) if w.get("write_off_for") else None
        if parent and parent["status"] not in fsm.TERMINAL:
            before = parent["status"]
            parent["status"] = fsm.CLOSED
            parent["written_off_vnd"] = w["amount_vnd"]
            self._save(parent, actor.user_id, before, "written_off")

    def add_receipt(self, merchant_id: str, order_id: str, kind: str, amount_vnd: int, actor: Actor) -> list[dict]:
        """Chỉ cho demo: giả lập một báo có / bản ghi hoàn / bút toán mới về, rồi theo dõi lại các hành động."""
        changed = []
        with db.transaction(self.conn):
            repo.save_demo_receipt(self.conn, dict(merchant_id=merchant_id, order_id=order_id, kind=kind,
                                                   amount_vnd=amount_vnd, created_at=now(), by=actor.user_id))
            for a in repo.actions(self.conn, merchant_id, order_id):
                if a["status"] in fsm.TRACKING:
                    before = a["status"]
                    a = self.track(a, actor.user_id)
                    changed.append(dict(action_id=a["action_id"], before=before, after=a["status"],
                                        recovered_vnd=a["recovered_vnd"]))
        return changed

    def reset_demo(self, merchant_id: str, actor: Actor) -> int:
        """Chỉ cho demo: xóa đề xuất, chữ ký, tiền giả lập và consent của một shop để làm lại từ đầu. Nhật ký giữ nguyên."""
        with db.transaction(self.conn):
            n = repo.clear_demo(self.conn, merchant_id)
            self.bus.publish(ev.DEMO_RESET, actor=actor.user_id, merchant_id=merchant_id, subject_id=merchant_id,
                             payload=dict(actions=n))
        return n
