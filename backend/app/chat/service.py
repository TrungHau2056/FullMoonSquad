"""Một lượt hỏi đáp: giữ lượt trong hạn mức → AI chọn hàm tra cứu → kiểm câu trả lời → lưu và ghi nhật ký.

Chỉ lời gọi mạng tới nhà cung cấp AI chạy ở luồng phụ. Tra cứu và ghi kho chạy trên luồng chính vì cả app
dùng chung một kết nối SQLite. Nhờ vậy request khác không phải chờ AI trả lời.

Khi trả lời theo luồng (`emit`), chữ của AI chỉ được đưa ra theo từng câu trọn vẹn và sau khi phần đã viết qua kiểm tra.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from time import perf_counter

from .. import db
from .. import events as ev
from .. import repository as repo
from .. import telemetry
from ..ai_gateway.gateway import GatewayBlocked
from ..approvals.service import finding_status
from ..audit.log import VN_TZ
from ..ingest.pii import redact
from ..rules import calendar as cal
from ..validator.meaning import from_finding
from ..validator.validator import RECORD_RE
from . import sources as src
from .checks import Facts, check
from .tools import PARTNERS, TOOLS, ToolContext, brief, tools_for

PROMPT = (Path(__file__).parent / "prompt.md").read_text(encoding="utf-8")
PROMPT_VERSION = "chat-v8"
MAX_ROUNDS = 6  # số lần gọi AI tối đa cho một câu hỏi, tính cả lần viết lại
MAX_SECONDS = 90
HISTORY_TURNS = 6
ORDER_RE = re.compile(r"\bORD-\d{5}\b")
WORK_RE = re.compile(r"việc|xử lý|làm gì|đòi tiền|yêu cầu|đề nghị|liên hệ|hoàn tiền|sửa sổ|đề xuất|khiếu nại", re.I)
TASK_FIELDS = ("order_id", "action_type", "label", "amount_vnd", "partner", "approvals_needed")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n")


class ChatError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict | None = None, **ext):
        super().__init__(message)
        self.status, self.code, self.message, self.headers, self.ext = status, code, message, headers, ext


def daily_limit() -> int:
    return int(os.environ.get("CHAT_DAILY_LIMIT", "30"))


def usage(conn, user_id: str) -> dict:
    now = datetime.now(VN_TZ)
    reset = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    used = repo.chat_used(conn, user_id, now.date().isoformat())
    return dict(limit=daily_limit(), used=used, remaining=max(0, daily_limit() - used),
                resets_at=reset.isoformat(timespec="seconds"))


class _Live:
    """Gom chữ AI đang viết, chỉ đưa ra phần gồm các câu trọn vẹn đã qua kiểm tra."""

    def __init__(self, emit, passes):
        self.emit, self.passes, self.loop = emit, passes, asyncio.get_running_loop()
        self.buffer = self.shown = ""

    def from_thread(self, piece: str) -> None:
        self.loop.call_soon_threadsafe(self.feed, piece)  # kiểm tra có đọc kho nên phải chạy trên luồng chính

    def feed(self, piece: str) -> None:
        self.buffer += piece
        if not SENTENCE_END.search(piece) and not piece[:1].isspace():
            return  # chưa hết câu
        ends = [m.start() for m in SENTENCE_END.finditer(self.buffer)]
        ready = self.buffer[:ends[-1]].strip() if ends else ""
        if len(ready) > len(self.shown) and self.passes(ready):
            self.shown = ready
            self.emit("text", dict(text=ready))

    def drop(self) -> None:
        if self.shown:
            self.shown = ""
            self.emit("text", dict(text=""))


class ChatService:
    def __init__(self, conn, bus, gateway, approvals):
        self.conn, self.bus, self.gateway, self.approvals = conn, bus, gateway, approvals

    async def ask(self, principal, question: str, *, order_id: str | None = None, conversation_id: str | None = None,
                  order_scope: set[str] | None = None, emit=None) -> dict:
        """`emit(tên, dữ liệu)`: `status` {label} là việc đang làm, `text` {text} là toàn bộ chữ được hiện tới lúc này
        (chuỗi rỗng nghĩa là bỏ phần đã hiện)."""
        reads = src.enabled(principal.role)
        if not reads:
            raise ChatError(503, "chat_disabled", "Chatbot đang tắt.")
        start = perf_counter()
        turn = dict(turn_id=f"CHT-{uuid.uuid4().hex[:10]}", conversation_id=conversation_id or f"CNV-{uuid.uuid4().hex[:10]}",
                    user_id=principal.user_id, merchant_id=principal.merchant_id, order_id=order_id,
                    question=redact(question.strip()), answer=None, status="PENDING",
                    created_at=datetime.now(VN_TZ).isoformat(timespec="milliseconds"), prompt_version=PROMPT_VERSION, calls=[])
        history = repo.chat_history(self.conn, principal.user_id, principal.merchant_id, conversation_id,
                                    HISTORY_TURNS) if conversation_id else []
        with db.transaction(self.conn):  # đếm và giữ lượt trước khi gọi AI: gửi nhiều câu cùng lúc cũng không vượt hạn mức
            quota = usage(self.conn, principal.user_id)
            if not quota["remaining"]:
                wait = datetime.fromisoformat(quota["resets_at"]) - datetime.now(VN_TZ)
                raise ChatError(429, "daily_limit", "Bạn đã dùng hết lượt hỏi hôm nay.",
                                {"Retry-After": str(max(1, int(wait.total_seconds())))}, usage=quota)
            repo.save_chat_turn(self.conn, turn)
        if emit:
            emit("status", dict(label="Đang đọc câu hỏi"))
        ctx = ToolContext(self.conn, principal.merchant_id, self.approvals, order_scope)
        facts = Facts()
        for h in history:
            facts.merge(h.get("facts") or {})
        try:
            await self._talk(turn, ctx, facts, history, reads, start, emit)
        except BaseException as e:  # gồm cả khi người dùng đóng trang giữa chừng
            blocked = isinstance(e, GatewayBlocked)
            turn.update(status="UNAVAILABLE", error=e.reason if blocked else type(e).__name__)
            self._finish(turn, start)
            if blocked:
                raise ChatError(503, "ai_unavailable", "AI tạm ngừng. Số liệu đối soát không bị ảnh hưởng, lượt hỏi này "
                                "không bị trừ.", turn_id=turn["turn_id"], usage=usage(self.conn, principal.user_id)) from e
            raise
        if turn["status"] == "ANSWERED":
            self._attach_tasks(turn, ctx)
        turn["facts"] = facts.dump()
        self._finish(turn, start)
        return dict(turn_id=turn["turn_id"], conversation_id=turn["conversation_id"], status=turn["status"],
                    answer=turn["answer"],
                    order_ids=[o for o in dict.fromkeys(ORDER_RE.findall(turn["answer"])) if ctx.finding(o)],
                    looked_up=list(dict.fromkeys(src.SOURCES[TOOLS[c["tool"]].source].label for c in turn["calls"]
                                                 if c["tool"] in TOOLS)),
                    tasks=turn.get("tasks", []) if turn["status"] == "ANSWERED" and principal.role in ("owner", "accountant") else [],
                    provider=turn.get("provider"), model=turn.get("model"), duration_ms=turn["duration_ms"],
                    usage=usage(self.conn, principal.user_id))

    # ------------------------------------------------------------------ vòng gọi AI
    async def _talk(self, turn: dict, ctx: ToolContext, facts: Facts, history: list[dict], reads, start: float,
                    emit=None) -> None:
        tools = {t.name: t for t in tools_for(reads)}
        schemas = [t.schema() for t in tools.values()]
        facts.dates.add(cal.CUTOFF_DATE.isoformat())
        where = "Người hỏi đang xem chung cả shop."
        if turn["order_id"]:
            facts.records.add(turn["order_id"])
            where = f"Người hỏi đang xem đơn {turn['order_id']}; \"đơn này\" là đơn đó."
        messages: list[dict] = []
        for h in history:
            messages += [dict(role="user", content=h["question"]), dict(role="assistant", content=h["answer"])]
        messages.append(dict(role="user", content=(
            f"Số liệu chốt đến {cal.CUTOFF_DATE:%d/%m/%Y}; coi đây là hôm nay. {where}\n\nCâu hỏi: {turn['question']}")))
        turn.update(usage={}, rounds=0, failed_checks=[])
        rewritten = False
        while turn["rounds"] < MAX_ROUNDS and perf_counter() - start < MAX_SECONDS:
            turn["rounds"] += 1
            out = _Live(emit, lambda text: not self._check(text, ctx, facts, turn)) if emit else None
            res = await asyncio.to_thread(self.gateway.converse, agent="chat", merchant_id=turn["merchant_id"],
                                          system=PROMPT, messages=messages, tools=schemas, prompt_version=PROMPT_VERSION,
                                          on_text=out.from_thread if out else None)
            turn.update(provider=res.provider, model=res.model)
            for k, v in res.usage.items():
                if isinstance(v, int):
                    turn["usage"][k] = turn["usage"].get(k, 0) + v
            messages.append(dict(role="assistant", content=res.content))  # trả nguyên vẹn, gồm cả khối suy nghĩ
            if res.tool_calls:
                if out:
                    out.drop()  # câu dẫn trước khi tra cứu không phải câu trả lời
                    names = [tools[c["name"]].source for c in res.tool_calls if c["name"] in tools]
                    labels = dict.fromkeys(src.SOURCES[n].label.lower() for n in names)
                    emit("status", dict(label=f"Đang tra {', '.join(labels)}" if labels else "Đang tra số liệu"))
                messages.append(dict(role="user", content=[self._lookup(c, tools, ctx, facts, turn) for c in res.tool_calls]))
                continue
            errors = self._check(res.text, ctx, facts, turn)
            if not errors:
                turn.update(status="ANSWERED", answer=res.text)
                return
            if out:
                out.drop()
                emit("status", dict(label="Đang kiểm lại số liệu"))
            turn["failed_checks"] += errors
            turn.setdefault("rejected", []).append(redact(res.text))  # để soát lại bộ kiểm tra, không hiện cho người dùng
            self.bus.publish(ev.AI_VALIDATION_FAILED, actor="agent:chat", merchant_id=turn["merchant_id"],
                             subject_id=turn["turn_id"], payload=dict(failed_checks=[e["check"] for e in errors],
                                                                      prompt_version=PROMPT_VERSION))
            if rewritten or any(e["check"] == "pii" for e in errors):  # câu có PII thì không gửi đi lần nữa
                break
            rewritten = True
            messages.append(dict(role="user", content=(
                "Câu trả lời vừa rồi chưa hiện cho người dùng vì sai so với số liệu:\n"
                + "\n".join(f"- {e['detail']}" for e in errors)
                + "\nViết lại câu trả lời hoàn chỉnh cho câu hỏi ban đầu, tra cứu lại nếu cần.")))
        turn.update(status="SYSTEM_ONLY", answer=self._system_only(turn, ctx))

    @staticmethod
    def _attach_tasks(turn: dict, ctx: ToolContext) -> None:
        """Nút dưới câu trả lời do server quyết định, không chờ AI nhớ gọi prepare_task. Việc chưa lập: nút Gửi đi duyệt.
        Việc đã lập mà chưa xong: có `step`, nút Mở việc. Áp dụng cho đơn đang xem và các đơn được nêu khi nói về việc cần làm."""
        named = list(dict.fromkeys(ORDER_RE.findall(turn["answer"] or "")))
        hint = WORK_RE.search(turn["question"]) or WORK_RE.search(turn["answer"] or "")
        wanted = ([turn["order_id"]] if turn["order_id"] else []) + (named[:3] if hint else [])
        have = {x["order_id"] for x in turn.setdefault("tasks", [])}
        for oid in dict.fromkeys(wanted):
            f = ctx.finding(oid)
            if oid in have or not f:
                continue
            out = TOOLS["prepare_task"].run(ctx, {"order_id": oid})
            if out.get("ready"):
                turn["tasks"].append({k: out[k] for k in TASK_FIELDS})
            elif todo := brief(ctx, f, {})["open_tasks"]:
                turn["tasks"].append(dict(order_id=oid, partner=PARTNERS.get(f["provider"], f["provider"]), **todo[0]))

    def _lookup(self, call: dict, tools: dict, ctx: ToolContext, facts: Facts, turn: dict) -> dict:
        t = tools.get(call["name"]) or next((x for n, x in tools.items() if n.lower() == call["name"].lower()), None)
        failed = True
        if t is None:
            out = dict(error=f"Không có hàm {call['name']}. Các hàm có: {', '.join(tools)}")
        else:
            try:
                out, failed = t.run(ctx, call["input"] or {}), False
                if t.name == "prepare_task" and out.get("ready") and out["order_id"] not in [x["order_id"] for x in turn.setdefault("tasks", [])]:
                    turn["tasks"].append({k: out[k] for k in TASK_FIELDS})
                facts.add([out, call["input"]])  # mốc ngày AI dùng để lọc cũng được nhắc lại ("đến hết 06/12")
            except Exception as e:  # tham số lạ: báo lại cho AI, không làm hỏng câu hỏi
                telemetry.log("chat_lookup_failed", logging.ERROR, tool=t.name, error=type(e).__name__,
                              where=telemetry.where(e))
                out = dict(error="Không tra được với tham số này.")
        turn["calls"].append(dict(tool=t.name if t else call["name"], ok=not failed))
        return dict(type="tool_result", tool_use_id=call["id"], content=json.dumps(out, ensure_ascii=False),
                    **({"is_error": True} if failed else {}))

    def _check(self, text: str, ctx: ToolContext, facts: Facts, turn: dict) -> list[dict]:
        focus = turn["order_id"]
        if not text.strip():
            return [dict(check="empty", detail="Chưa có câu trả lời")]
        saved = repo.actions(self.conn, ctx.merchant_id)
        orders = {}
        for o in {focus, *RECORD_RE.findall(text)} - {None}:
            f = ctx.finding(o)
            if f:
                orders[o] = from_finding(f, finding_status(f), self.approvals.recommendations(f),
                                         [a for a in saved if a["order_id"] == o])
        return check(text, facts, orders, focus, saved, {f["order_id"] for f in ctx.findings()},
                     asked=set(ORDER_RE.findall(turn["question"].upper())))

    @staticmethod
    def _system_only(turn: dict, ctx: ToolContext) -> str:
        """Câu dựng sẵn từ số của hệ thống, dùng khi câu AI viết không qua kiểm tra."""
        def v(n) -> str:
            return f"{n or 0:,}".replace(",", ".") + " ₫"
        ids = [turn["order_id"]] if turn["order_id"] else ORDER_RE.findall(turn["question"].upper())
        lines = []
        for f in filter(None, map(ctx.finding, ids[:5])):
            b = brief(ctx, f, ctx.causes())
            due = f", hạn trả {'/'.join(reversed(b['due_date'].split('-')))}" if b["due_date"] else ""
            lines.append(f"- {b['order_id']}: {b['status_label']}. Phải nhận {v(b['must_receive_vnd'])}, đã nhận "
                         f"{v(b['received_vnd'])}, còn thiếu {v(b['missing_vnd'])}{due}.")
        hidden = "Câu AI viết không khớp số liệu nên đã được ẩn."
        return f"{hidden} Số của hệ thống:\n" + "\n".join(lines) if lines else \
            f"{hidden} Bạn thử hỏi lại theo một mã đơn cụ thể."

    def _finish(self, turn: dict, start: float) -> None:
        turn["duration_ms"] = telemetry.ms_since(start)
        lookups = [c["tool"] for c in turn["calls"]]
        with db.transaction(self.conn):
            repo.save_chat_turn(self.conn, turn)
            self.bus.publish(ev.AI_CHAT, actor=turn["user_id"], merchant_id=turn["merchant_id"], subject_id=turn["turn_id"],
                             payload=dict(status=turn["status"], order_id=turn["order_id"], lookups=lookups,
                                          prompt_version=PROMPT_VERSION, model=turn.get("model")))
        telemetry.log("chat_turn", turn_id=turn["turn_id"], status=turn["status"], rounds=turn.get("rounds"),
                      lookups=lookups, duration_ms=turn["duration_ms"], error=turn.get("error"),
                      failed_checks=[e["check"] for e in turn.get("failed_checks", [])] or None, **turn.get("usage", {}))
