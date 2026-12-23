"""Điều phối 1 lượt chạy agent: dựng gói bằng chứng → AI gateway → validator (thử lại tối đa 1 lần) → audit.

Kết quả AI chỉ là đề xuất. Investigator hợp lệ thì hành động chuyển NEEDS_INVESTIGATION → PROPOSED;
trượt validator thì → NEEDS_REVIEW (người xem thủ công). Không có đường nào để AI duyệt hay thực thi.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import uuid
from datetime import datetime
from functools import partial
from time import perf_counter
from typing import Callable, Generator

from .. import config, db
from .. import events as ev
from .. import repository as repo
from .. import telemetry
from ..ai_gateway.gateway import AIGateway, GatewayBlocked
from ..audit.log import VN_TZ
from ..rules.channels import PROVIDER_NAMES
from ..rules.routing import recommended_actions
from ..validator.meaning import from_finding
from ..validator.validator import AMOUNT_RE, CODE_RE, RECORD_RE, ValidationContext, dates_in, validate

REF_FIELDS = ("provider_order_ref", "provider_txn_id", "channel_order_ref", "end_to_end_id")


def known_refs(spec, pack: dict) -> set[str]:
    """Mã tham chiếu ngoài nằm trong các trường có cấu trúc AI được đọc."""
    out: set[str] = set()
    for section, allowed in spec.allowed_fields.items():
        data = pack.get(section) or []
        for r in (data if isinstance(data, list) else [data]):
            out |= {r[k] for k in REF_FIELDS if k in allowed and isinstance(r.get(k), str) and r.get(k)}
    return out
from .specs import AGENTS

MAX_ATTEMPTS = 2  # 1 lần gọi + tối đa 1 lần thử lại
MIN_RETRY_S = 5  # còn ít hơn chừng này thì không viết lại nữa
# Kiểm tra mà chi tiết chỉ gồm giá trị do chính AI viết ra (số, ngày, mã, câu) nên gửi lại được.
# records_belong_to_merchant chỉ gửi tên: chi tiết của nó có thể gợi ý record thuộc merchant khác.
FEEDBACK_DETAIL_OK = {"schema", "amounts_match_rules", "dates_match_rules", "root_cause_in_catalog", "no_executed_claims",
                      "no_internal_codes", "plain_for_reader",
                      "meaning_matches_rules"}


def feedback(vr) -> dict:
    return {"failed_checks": vr.errors,
            "details": [f"{c.name}: {c.detail}" for c in vr.checks if not c.ok and c.name in FEEDBACK_DETAIL_OK]}
AMOUNT_KEYS = ("amount_vnd", "net_vnd", "gross_vnd", "fee_vnd", "cod_amount_vnd", "carrier_fee_vnd", "gmv_vnd", "total_vnd")


def _record_ids(refs: list[str], prefix: str) -> list[str]:
    return [r for r in refs if r.startswith(prefix)]


def _partner_name(v: str | None) -> str | None:
    """Mã đối tác đứng đầu chuỗi đổi thành tên thường dùng: "JNT (hãng vận chuyển)" → "J&T (hãng vận chuyển)"."""
    return re.sub(r"^[A-Z_]+\b", lambda m: PROVIDER_NAMES.get(m[0], m[0]), v) if v else v


def build_pack(scope: db.MerchantScope, finding: dict, action: dict | None) -> dict:
    refs = finding["evidence_refs"]
    order_ids = {finding["order_id"]}
    for _, claimed, actual in finding["extra"].get("mapping", []):
        order_ids |= {claimed, actual}
    orders = [o for o in scope.table("sales_orders") if o["order_id"] in order_ids]
    payments = [p for p in scope.table("payments") if p["payment_id"] in refs or p["order_id"] in order_ids]
    lines = [ln for ln in scope.table("settlement_lines") if ln["line_id"] in refs]
    batch_refs: set[str] = set()
    if finding["extra"].get("mapping"):
        # Gắn nhầm mã: tiền nằm ở chứng từ của đơn kia, nên lần theo mã giao dịch chứ không chỉ theo evidence_refs.
        moved = {m[0] for m in finding["extra"]["mapping"]}
        txns = {(p["provider_txn_id"] or "").strip() for p in payments if p["payment_id"] in moved} - {""}
        have = {ln["line_id"] for ln in lines}
        found = [ln for ln in scope.table("settlement_lines")
                 if ln["line_id"] not in have and (ln["provider_txn_id"] or "").strip() in txns]
        lines += found
        batches = {ln["settlement_id"] for ln in found}
        batch_refs = {s["bank_reference"] for s in scope.table("settlements") if s["settlement_id"] in batches} - {None, ""}
    banks = [b for b in scope.table("bank_statement") if b["bank_line_id"] in refs or b["end_to_end_id"] in batch_refs]
    gl = [j for j in scope.table("gl_journal") if j["order_id"] in order_ids]
    ships = [s | dict(carrier=_partner_name(s["carrier"])) for s in scope.table("cod_shipments") if s["order_id"] == finding["order_id"]]
    tickets = [t for t in scope.table("ops_tickets") if t["ticket_id"] in refs]
    untrusted = [dict(source="ops_tickets.note", record_id=t["ticket_id"], text=t["note"]) for t in tickets]
    untrusted += [dict(source="bank_statement.description", record_id=b["bank_line_id"], text=b["description"])
                  for b in banks if b.get("description")]
    pack = dict(RULE_OUTPUT=finding, sales_orders=orders, payments=payments, settlement_lines=lines,
                bank_statement=banks, gl_journal=gl, cod_shipments=ships, UNTRUSTED_DATA=untrusted)
    if action:
        pack["ACTION"] = action | dict(recipient=_partner_name(action.get("recipient")))
    return pack


def handoff(run: dict | None) -> dict | None:
    """Phần kết quả Investigator được chuyển cho Advisor: chỉ mã trong danh mục và ID bản ghi, không có câu văn."""
    out = (run or {}).get("output")
    if not out:
        return None
    ids = lambda xs: [x for x in xs if isinstance(x, str) and RECORD_RE.fullmatch(x)]  # noqa: E731
    link = {k: v for k, v in (out.get("proposed_link") or {}).items()
            if k in ("record_id", "from_order", "to_order") and ids([v])}
    return dict(status=out["status"], root_cause_code=out["root_cause_code"], confidence=out["confidence"],
                secondary_causes=out["secondary_causes"], evidence_refs=ids(out["evidence_refs"]), proposed_link=link or None,
                hypotheses=[dict(code=h["code"], **{k: sorted({r for s in h[k] for r in RECORD_RE.findall(s)}) for k in ("supporting", "against")})
                            for h in out["hypotheses"]])


def known_tokens(spec, pack: dict) -> set[str]:
    """Mã viết hoa nằm trong các trường có cấu trúc AI được đọc (không lấy từ UNTRUSTED_DATA)."""
    out: set[str] = set()
    for section, allowed in spec.allowed_fields.items():
        if section == "RULE_OUTPUT":  # chỉ cách bán và cách trả tiền (vd. QR_GATEWAY); mã nguyên nhân vẫn phải thuộc danh mục
            allowed = [k for k in allowed if k in ("channel", "method", "provider", "order_status")]
        data = pack.get(section) or []
        for r in (data if isinstance(data, list) else [data]):
            for k in allowed:
                v = r.get(k)
                if isinstance(v, str):
                    out |= set(CODE_RE.findall(v))
    return out


def allowed_numbers(pack: dict) -> tuple[set[int], set[str]]:
    f = pack["RULE_OUTPUT"]
    amounts = {f["gmv_vnd"], f["received_vnd"], f["in_transit_vnd"], abs(f["open_exposure_vnd"]), f["open_exposure_vnd"]}
    for k in ("contractual_net_vnd", "entitled_net_vnd"):
        if f.get(k) is not None:
            amounts.add(f[k])
    amounts |= {v for v in (f.get("net_breakdown") or {}).values() if isinstance(v, int)}
    if pack.get("ACTION"):
        amounts.add(pack["ACTION"]["amount_vnd"])
    for section in ("payments", "settlement_lines", "bank_statement", "cod_shipments", "gl_journal", "sales_orders"):
        for r in pack.get(section, []):
            amounts |= {r[k] for k in AMOUNT_KEYS if isinstance(r.get(k), int)}
    dates = {d for d in (f.get("expected_payout_date"), f.get("grace_end_date"), f.get("recheck_date"),
                         f.get("cutoff_date"), (f.get("order_time") or "")[:10]) if d}
    # Tổng rule đã tính sẵn trong phần giải thích (vd. tổng hai lần thu) là số của rule, AI được dẫn lại.
    amounts |= {int(re.sub(r"[.,]", "", m.group(1))) for x in (f.get("reasoning") or []) for m in AMOUNT_RE.finditer(str(x))}
    # Ngày rule đã nêu trong phần giải thích (vd. "bắt đầu đếm từ 03/09/2026") cũng là kết quả của rule.
    dates |= dates_in(" ".join(str(x) for x in (f.get("reasoning") or []) + (f.get("date_reasoning") or [])))
    for r in pack.get("bank_statement", []):
        dates.add(r["value_date"])
    for r in pack.get("payments", []):
        if r.get("captured_at"):
            dates.add(r["captured_at"][:10])
    for r in pack.get("cod_shipments", []):
        if r.get("delivered_at"):
            dates.add(r["delivered_at"][:10])
    return {a for a in amounts if a is not None}, dates


Steps = Generator[Callable[[], object], object, dict]


def drive(steps: Steps) -> dict:
    """Chạy một quy trình có lời gọi AI, gọi AI ngay tại chỗ (script, test)."""
    try:
        call = next(steps)
        while True:
            try:
                res = call()
            except Exception as e:  # noqa: BLE001 - trả lỗi về đúng chỗ đang chờ để quy trình tự xử lý
                call = steps.throw(e)
            else:
                call = steps.send(res)
    except StopIteration as done:
        return done.value


async def adrive(steps: Steps) -> dict:
    """Như drive(), nhưng chờ AI ở luồng phụ: máy chủ vẫn trả lời người khác. Đọc, ghi kho vẫn ở luồng chính."""
    try:
        call = next(steps)
        while True:
            try:
                res = await asyncio.to_thread(call)
            except Exception as e:  # noqa: BLE001
                call = steps.throw(e)
            else:
                call = steps.send(res)
    except StopIteration as done:
        return done.value


class AgentRunner:
    def __init__(self, conn, bus: ev.EventBus, gateway_for, root_codes: set[str]):
        self.conn, self.bus, self.gateway_for, self.root_codes = conn, bus, gateway_for, root_codes

    def run(self, *args, **kw) -> dict:
        return drive(self.steps(*args, **kw))

    def analyze_steps(self, merchant_id: str, order_id: str, actor_id: str, *, action: dict | None = None,
                      simulate: str | None = None) -> Steps:
        """Đơn có chứng từ mâu thuẫn: Investigator điều tra, rồi Advisor tóm tắt cho chủ shop. Không lưu hành động.
        Chỉ lời của Advisor được trả ra màn hình; bài điều tra đầy đủ nằm ở lượt chạy `investigation_run_id`.
        Đã có lời nhắn cho đúng số liệu này thì trả lại luôn, không gọi AI."""
        if not simulate and (old := self.saved_analysis(merchant_id, order_id, action=action)):
            return old
        key = self._analysis_key(merchant_id, order_id, action)
        inv = yield from self.steps("investigator", merchant_id, order_id, actor_id, simulate=simulate,
                                    budget_s=config.AI_INVESTIGATE_BUDGET_S)
        note = None
        if inv.get("output"):
            note = yield from self.steps("advisor_note", merchant_id, order_id, actor_id, action=action, investigation=inv,
                                         simulate=simulate, budget_s=config.AI_DRAFT_BUDGET_S,
                                         extra=dict(analysis_key=key, investigation_run_id=inv["run_id"],
                                                    suggested_cause=inv["output"]["root_cause_code"]))
            if note.get("output"):
                return self._analysis(note)
        return dict(order_id=inv["order_id"], status="UNAVAILABLE", note=None, suggested_cause=None,
                    investigation_run_id=inv["run_id"], advisor_run_id=(note or {}).get("run_id"))

    @staticmethod
    def _analysis(note: dict) -> dict:
        return dict(order_id=note["order_id"], status="VALID",
                    note={k: note["output"][k] for k in ("summary", "next_step", "evidence_refs")},
                    suggested_cause=note["suggested_cause"], investigation_run_id=note["investigation_run_id"],
                    advisor_run_id=note["run_id"])

    def saved_analysis(self, merchant_id: str, order_id: str, *, action: dict | None = None) -> dict | None:
        """Lời nhắn đã viết cho đơn này, nếu số liệu, prompt và model chưa đổi từ lúc viết. Không gọi AI."""
        runs = [r for r in repo.ai_runs(self.conn, merchant_id, order_id)
                if r.get("analysis_key") and r.get("output") and not r.get("simulate")]
        if not runs:
            return None
        key = self._analysis_key(merchant_id, order_id, action)
        return next((self._analysis(r) for r in runs if r["analysis_key"] == key), None)

    def _analysis_key(self, merchant_id: str, order_id: str, action: dict | None) -> str:
        """Dấu vân tay của mọi thứ hai agent được đọc, cùng phiên bản prompt và model."""
        gateway = self.gateway_for(None)
        pack = self._pack(db.MerchantScope(self.conn, merchant_id), repo.finding(self.conn, merchant_id, order_id), action)
        parts = [gateway.provider_info] + [[AGENTS[a].prompt_version, gateway.build_payload(AGENTS[a], merchant_id, pack)[0]]
                                           for a in ("investigator", "advisor_note")]
        return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16]

    def _pack(self, scope: db.MerchantScope, finding: dict, action: dict | None) -> dict:
        catalog = [dict(code=r["code"], meaning=r.get("description") or "", action=r.get("default_action_vi") or "")
                   for r in db.reference(self.conn, "root_causes")]
        return build_pack(scope, finding, action) | {"ROOT_CAUSE_CODES": sorted(catalog, key=lambda r: r["code"])}

    def steps(self, agent: str, merchant_id: str, order_id: str, actor_id: str, *, action_id: str | None = None,
              action: dict | None = None, investigation: dict | None = None, simulate: str | None = None,
              budget_s: float | None = None, extra: dict | None = None) -> Steps:
        """Chạy một agent cho một đơn. Mỗi `yield` là một lời gọi AI, không đụng kho. `action`: hành động ứng viên (chưa lưu) mà Advisor viết bản nháp cho;
        `action_id`: hành động đã lưu. Không truyền gì thì Advisor viết giải thích chung cho ca.
        `investigation`: lượt chạy Investigator trước đó, chỉ phần mã và ID được gửi cho Advisor.
        `budget_s`: tổng thời gian cho mọi lần gọi của lượt này; None là không giới hạn. `extra`: thông tin lưu kèm lượt chạy."""
        spec = AGENTS[agent]
        name = "advisor" if agent == "advisor_note" else agent  # hai prompt, một Advisor: nhật ký và kho ghi cùng tên
        scope = db.MerchantScope(self.conn, merchant_id)
        finding = repo.finding(self.conn, merchant_id, order_id)
        if not finding:
            raise KeyError(order_id)
        if action is None and action_id:
            action = repo.action(self.conn, merchant_id, action_id)
            if action and action["order_id"] != finding["order_id"]:  # số tiền của đơn khác sẽ lọt vào lời giải thích
                raise KeyError(action_id)
        pack = self._pack(scope, finding, action)
        if hint := handoff(investigation):
            pack["INVESTIGATION"] = hint
        amounts, dates = allowed_numbers(pack)
        vctx = ValidationContext(merchant_id=merchant_id, allowed_amounts=amounts, allowed_dates=dates,
                                 root_codes=self.root_codes,
                                 record_owner=lambda rid: db.owner_of_record(self.conn, rid),
                                 known_tokens=known_tokens(spec, pack),
                                 # hành động ứng viên chưa lưu: mã của nó vẫn là mã hợp lệ của merchant này
                                 known_refs=known_refs(spec, pack) | ({action["action_id"]} if action else set()),
                                 online=finding["channel"] != "POS")
        if agent != "investigator":  # Investigator bàn cả giả thuyết bị loại, nên không áp luật "nói đúng kết luận"
            status = finding.get("status") or ("WAIT" if finding["root_cause_code"] == "IN_TRANSIT" else "OPEN")
            vctx.orders = {finding["order_id"]: from_finding(
                finding, status, recommended_actions(finding, repo.approval_limit(self.conn, merchant_id)) if status not in ("WAIT", "MATCHED") else [],
                repo.actions(self.conn, merchant_id, finding["order_id"]) + ([action] if action and "status" in action else []))}
            vctx.focus = finding["order_id"]
        gateway: AIGateway = self.gateway_for(simulate)
        run = dict(run_id=f"AIR-{uuid.uuid4().hex[:8]}", merchant_id=merchant_id, order_id=finding["order_id"],
                   agent=name, kind=None, created_at=datetime.now(VN_TZ).isoformat(timespec="seconds"),
                   prompt_version=spec.prompt_version, simulate=simulate, attempts=[],
                   action_id=action["action_id"] if action else None, request_id=telemetry.current_request_id()) | (extra or {})
        start = perf_counter()
        try:
            for i in range(MAX_ATTEMPTS):
                left = None if budget_s is None else budget_s - (perf_counter() - start)
                if i and left is not None and left < MIN_RETRY_S:
                    break
                # Lần thử lại gửi kèm TÊN các kiểm tra bị trượt (không kèm output cũ hay dữ liệu) để model tự sửa.
                attempt_pack = pack if i == 0 else pack | {"VALIDATION_FEEDBACK": feedback(vr)}
                res = yield partial(gateway.run, agent, merchant_id, attempt_pack, use_cache=(i == 0 and not simulate),
                                    timeout_s=left)
                vr = validate(spec, res.raw, vctx)
                run.update(provider=res.provider, model=res.model, fields_sent=res.fields_sent, cache_key=res.cache_key)
                run["attempts"].append(dict(attempt=i + 1, cached=res.cached, duration_ms=res.duration_ms,
                                            usage=res.usage, validation=vr.as_dict()))
                telemetry.log("ai_validation", run_id=run["run_id"], agent=agent, order_id=run["order_id"], attempt=i + 1,
                              ok=vr.ok, failed_checks=vr.errors or None)
                if vr.ok:
                    break
                self.bus.publish(ev.AI_VALIDATION_FAILED, actor=f"agent:{name}", merchant_id=merchant_id,
                                 subject_id=finding["finding_id"],
                                 payload=dict(attempt=i + 1, failed_checks=vr.errors, prompt_version=spec.prompt_version))
            run["output"] = vr.parsed if vr.ok else None
            run["status"] = "VALID" if vr.ok else "NEEDS_REVIEW"
            if vr.ok and agent == "investigator" and vr.parsed["status"] == "NEEDS_REVIEW":
                run["status"] = "NEEDS_REVIEW"
            run["kind"] = (vr.parsed or {}).get("kind") or {"investigator": "investigation", "advisor_note": "note"}.get(agent)
            run["blocked_output"] = None if vr.ok else "Output bị validator chặn, không hiển thị cho người dùng."
        except GatewayBlocked as e:
            if e.call:
                run["attempts"].append(dict(attempt=len(run["attempts"]) + 1, cached=False, validation=None) | e.call)
            run.update(status="BLOCKED", output=None, blocked_reason=e.reason, blocked_detail=e.detail,
                       provider=gateway.provider_info["provider"], model=gateway.provider_info["model"])
        with db.transaction(self.conn):
            repo.save_ai_run(self.conn, run)
            self.bus.publish(ev.AI_DRAFT, actor=f"agent:{name}", merchant_id=merchant_id, subject_id=finding["finding_id"],
                             payload=dict(run_id=run["run_id"], model=run.get("model"), provider=run.get("provider"),
                                          prompt_version=spec.prompt_version, input_fields=run.get("fields_sent", []),
                                          status=run["status"], source_links=finding["evidence_refs"],
                                          output=run.get("output") if run["status"] == "VALID" else None))
        return run
