"""Hàm tra cứu cho chatbot. Mỗi hàm chỉ đọc, chỉ trong merchant của phiên, và tự liệt kê trường trả ra.

AI chọn hàm và tham số; mọi phép cộng, lọc, xếp hạng do code này làm.
Quy ước tên trường (checks.py dựa vào): số tiền kết thúc bằng `_vnd`, tỷ lệ bằng `_pct`, ngày là ISO.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable

from .. import db
from .. import repository as repo
from ..approvals import fsm
from ..approvals.service import finding_status
from ..rules import calendar as cal
from ..rules.channels import PROVIDER_NAMES as PARTNERS
from ..rules.routing import PRIORITY_ORDER
from ..services.fees import effective_contracts
from ..services.reconciliation import source_data

CHANNELS = {"WEB": "Website", "POS": "Tại quầy", "SHOPEE": "Shopee", "TIKTOK": "TikTok Shop"}
STATUS = {"MATCHED": "Đã khớp", "WAIT": "Tiền đang về, chưa quá hạn", "OPEN": "Cần xử lý",
          "NEEDS_REVIEW": "Cần kiểm tra", "DATA_MISSING": "Thiếu dữ liệu"}
ACTION_STATUS = {"PROPOSED": "Chờ duyệt lần 1", "REVIEWED": "Chờ duyệt lần 2", "APPROVED": "Đã duyệt, chờ người làm",
                 "REJECTED": "Đã từ chối", "CANCELLED": "Đã hủy", "COMPLETED_EXTERNALLY": "Đã làm, chờ kết quả",
                 "PARTLY_RECOVERED": "Đã thu một phần", "CLOSED": "Hoàn tất"}
NEXT_STEP = {"PROPOSED": "đang chờ duyệt lần 1", "REVIEWED": "đang chờ duyệt lần 2", "APPROVED": "đã duyệt, chờ người làm",
             "COMPLETED_EXTERNALLY": "đã làm, chờ kết quả", "PARTLY_RECOVERED": "đã thu một phần, theo dõi phần còn lại"}
STATUS_FILTER = {"can_xu_ly": ("OPEN", "NEEDS_REVIEW", "DATA_MISSING"), "dang_ve": ("WAIT",), "da_khop": ("MATCHED",)}
MAX_ROWS = 20
CUSTOMER_MONEY = ("DUPLICATE_CAPTURE", "CANCEL_NOT_REFUNDED")  # shop đang giữ tiền của khách: xử lý trước (đề 6.2)


@dataclass
class ToolContext:
    conn: object
    merchant_id: str
    approvals: object
    order_scope: set[str] | None = None  # None: mọi đơn của shop
    _findings: list[dict] | None = field(default=None, repr=False)

    def findings(self) -> list[dict]:
        if self._findings is None:
            raw = repo.findings(self.conn, self.merchant_id)
            self._findings = [self._with_result(f, g) for f, g in zip(raw, self.approvals.settled(self.merchant_id, raw))
                              if self.order_scope is None or f["order_id"] in self.order_scope]
        return self._findings

    @staticmethod
    def _with_result(raw: dict, now: dict) -> dict:
        """Ghi thêm phần đã xử lý xong trong app. Hết tiền thiếu thì không còn là đơn trễ hạn."""
        done = abs(raw["open_exposure_vnd"]) - abs(now["open_exposure_vnd"])
        if not done:
            return now
        return now | dict(settled_vnd=done) | (dict(days_overdue=0) if not now["open_exposure_vnd"] else {})

    def open_tasks(self, order_id: str) -> list[dict]:
        """Việc đã lập của đơn mà chưa xong."""
        return [a for a in repo.actions(self.conn, self.merchant_id, order_id) if a["status"] in NEXT_STEP and not fsm.finished(a)]

    def handled(self) -> set[str]:
        return self.approvals.handled_orders(self.merchant_id, self.findings())

    def finding(self, order_id: str) -> dict | None:
        return next((f for f in self.findings() if f["order_id"] == order_id), None)

    def causes(self) -> dict[str, dict]:
        return {r["code"]: r for r in db.reference(self.conn, "root_causes")}


@dataclass(frozen=True)
class Tool:
    name: str
    source: str
    description: str
    properties: dict
    required: tuple[str, ...]
    run: Callable[[ToolContext, dict], dict]

    def schema(self) -> dict:
        return dict(name=self.name, description=self.description, strict=True,
                    input_schema=dict(type="object", properties=self.properties, required=list(self.required),
                                      additionalProperties=False))


TOOLS: dict[str, Tool] = {}


def tool(source: str, description: str, required: tuple[str, ...] = (), **properties):
    def deco(fn):
        TOOLS[fn.__name__] = Tool(fn.__name__, source, description, properties, required, fn)
        return fn
    return deco


def tools_for(sources) -> list[Tool]:
    keys = {s.key for s in sources}
    return [t for t in TOOLS.values() if t.source in keys]


def _s(desc: str, **kw) -> dict:
    return dict(type="string", description=desc, **kw)


ORDER_ID = _s("Mã đơn, ví dụ ORD-00047")


def norm_order(v) -> str:
    """Chấp nhận "47", "ord-47", "ORD-00047"."""
    v = str(v or "").strip().upper()
    m = re.fullmatch(r"(?:ORD[- ]?)?(\d{1,5})", v)
    return f"ORD-{int(m.group(1)):05d}" if m else v


def _partner_code(v: str) -> str | None:
    key = re.sub(r"[^A-Z0-9À-Ỹ]", "", str(v).upper())
    for code, name in PARTNERS.items():
        if key in (code.replace("_", ""), re.sub(r"[^A-Z0-9À-Ỹ]", "", name.upper())):
            return code
    return None


def _label(label: str, f: dict | None) -> str:
    """Nhãn của rule ghi chung là "đối tác"; người đọc cần tên. Đề xuất lưu trước 20/12 còn ghi "provider"."""
    return re.sub(r"\bprovider\b|đối tác", PARTNERS.get(f["provider"], "đối tác") if f else "đối tác", label)


def _money(f: dict) -> dict:
    exp = f["open_exposure_vnd"]
    return dict(must_receive_vnd=f.get("entitled_net_vnd"), received_vnd=f["received_vnd"], missing_vnd=max(exp, 0),
                excess_vnd=max(-exp, 0), in_transit_vnd=f["in_transit_vnd"])


def _not_found(order_id: str) -> dict:
    # Đơn của shop khác và đơn không tồn tại trả lời như nhau.
    return dict(found=False, order_id=order_id, message="Không có đơn này trong dữ liệu của shop.")


def _approvers(needed: int, order: str) -> str:
    if order == "accountant_first":
        return "kế toán duyệt trước, chủ shop duyệt sau" if needed > 1 else "kế toán"
    return "chủ shop và một người nữa (kế toán hoặc người duyệt thay), ai duyệt trước cũng được" if needed > 1 else "kế toán hoặc chủ shop"


def _holds_customer_money(f: dict) -> bool:
    return f["root_cause_code"] in CUSTOMER_MONEY and f["open_exposure_vnd"] < 0


def _money_done(f: dict) -> bool:
    """Tiền của đơn đã xử lý xong, chỉ còn việc sổ sách: xếp sau đơn còn thiếu tiền."""
    return bool(f.get("settled_vnd")) and not f["open_exposure_vnd"]


ONLINE_HANDLING = "Đối chiếu giao dịch với cổng thanh toán. Thu lại khách hoặc ghi nhận thất thoát, đừng để sổ sách đã đóng."


def _online_false_success(f: dict) -> bool:
    return f["root_cause_code"] == "FALSE_PAYMENT_SUCCESS" and f["channel"] != "POS"


def cause_name(f: dict, causes: dict) -> str | None:
    """Tên nguyên nhân theo danh mục BTC; đơn online không có máy POS nên gọi khác."""
    if _online_false_success(f):
        return "Đơn báo đã thanh toán nhưng không có tiền"
    return (causes.get(f["root_cause_code"]) or {}).get("name_vi")


def brief(ctx: ToolContext, f: dict, causes: dict) -> dict:
    tasks = [dict(action_id=a["action_id"], label=_label(a["label"], f), amount_vnd=a["amount_vnd"], step=NEXT_STEP[a["status"]]) for a in ctx.open_tasks(f["order_id"])]
    return dict(order_id=f["order_id"], status=finding_status(f), status_label=STATUS[finding_status(f)],
                partner=PARTNERS.get(f["provider"], f["provider"]), channel=CHANNELS.get(f["channel"], f["channel"]),
                cause=cause_name(f, causes), **_money(f), customer_money_first=_holds_customer_money(f),
                refund_to_customer_vnd=(f.get("extra") or {}).get("refund_amount"), due_date=f.get("expected_payout_date"),
                days_overdue=f.get("days_overdue") or 0, settled_vnd=f.get("settled_vnd", 0), open_tasks=tasks)


# ------------------------------------------------------------------ đơn hàng
@tool("orders", "Lấy toàn bộ kết quả đối soát của một đơn: tiền phải về, đã về, còn thiếu, hạn trả, ân hạn, nguyên nhân, "
                "cách tính và việc hệ thống đề xuất. Gọi khi câu hỏi nhắc tới một mã đơn cụ thể.",
      required=("order_id",), order_id=ORDER_ID)
def get_order(ctx: ToolContext, a: dict) -> dict:
    oid = norm_order(a.get("order_id"))
    f = ctx.finding(oid)
    if not f:
        return _not_found(oid)
    causes = ctx.causes()
    c, nb, ex = causes.get(f["root_cause_code"]) or {}, f.get("net_breakdown") or {}, f.get("extra") or {}
    related = sorted({x for m in ex.get("mapping", []) for x in m[1:]} - {oid})
    return dict(
        found=True, **brief(ctx, f, causes), cause_code=f["root_cause_code"], cause_meaning=c.get("description"),
        suggested_handling=ONLINE_HANDLING if _online_false_success(f) else c.get("default_action_vi"), order_date=(f.get("order_time") or "")[:10], gmv_vnd=f["gmv_vnd"],
        calculation=dict(customer_paid_vnd=nb.get("customer_paid"), platform_subsidy_vnd=nb.get("platform_subsidy"),
                         processing_fee_vnd=nb.get("processing_fee"), commission_vnd=nb.get("commission"),
                         withholding_vnd=nb.get("withholding"), shipping_paid_by_shop_vnd=nb.get("shipping_merchant"),
                         partner_must_pay_vnd=nb.get("contractual_net")),
        grace_end_date=f.get("grace_end_date"), recheck_date=f.get("recheck_date"),
        how_calculated=f.get("reasoning") or [], how_due_date_calculated=f.get("date_reasoning") or [],
        related_orders=related,
        wrong_links=[dict(payment_id=pid, shop_recorded_it_for_order=claimed, money_really_belongs_to_order=actual)
                     for pid, claimed, actual in ex.get("mapping", [])],
        proposals=[dict(action_type=r["action_type"], label=_label(r["label"], f), amount_vnd=r["amount_vnd"],
                        approvals_needed=r["required_approvals"], who_approves=_approvers(r["required_approvals"], ctx.approvals.order(ctx.merchant_id))) for r in ctx.approvals.recommendations(f)])


@tool("orders", "Lọc và xếp hạng đơn của shop, kèm số đơn và tổng tiền đã cộng sẵn theo đối tác và theo nguyên nhân. "
                "Gọi cho câu hỏi về nhiều đơn: bên nào chưa chuyển bao nhiêu, đơn nào quá hạn lâu nhất, tiền nào sắp về. "
                "Không truyền tham số nào thì lấy mọi đơn.",
      status=_s("can_xu_ly: đơn lệch tiền hoặc lệch sổ; dang_ve: tiền chưa tới hạn; da_khop: đã đủ",
                enum=list(STATUS_FILTER)),
      partner=_s("Đối tác", enum=list(PARTNERS.values())),
      channel=_s("Kênh bán", enum=list(CHANNELS.values())),
      overdue_only=dict(type="boolean", description="Chỉ lấy đơn đã quá hạn trả tiền (sau ngày ân hạn)"),
      due_from=_s("Hạn trả tiền từ ngày, YYYY-MM-DD"), due_to=_s("Hạn trả tiền đến hết ngày, YYYY-MM-DD"),
      sort=_s("priority (mặc định): tiền của khách trước, rồi theo mức ưu tiên và số tiền; missing: thiếu nhiều nhất trước; overdue: quá hạn lâu nhất trước; due: sắp tới hạn trước; newest: mới nhất",
              enum=["priority", "missing", "overdue", "due", "newest"]),
      limit=dict(type="integer", description=f"Số đơn liệt kê, tối đa {MAX_ROWS}. Tổng tiền luôn tính trên mọi đơn khớp điều kiện"))
def search_orders(ctx: ToolContext, a: dict) -> dict:
    fs = ctx.findings()
    if a.get("status"):
        handled = ctx.handled() if a["status"] == "can_xu_ly" else ()  # làm xong rồi thì không kể là cần xử lý nữa
        fs = [f for f in fs if finding_status(f) in STATUS_FILTER.get(a["status"], ()) and f["order_id"] not in handled]
    if a.get("partner"):
        code = _partner_code(a["partner"])
        fs = [f for f in fs if f["provider"] == code]
    if a.get("channel"):
        fs = [f for f in fs if CHANNELS.get(f["channel"]) == a["channel"]]
    if a.get("overdue_only"):
        fs = [f for f in fs if (f.get("days_overdue") or 0) > 0 and f["open_exposure_vnd"] > 0]
    if a.get("due_from"):
        fs = [f for f in fs if (f.get("expected_payout_date") or "") >= a["due_from"]]
    if a.get("due_to"):
        fs = [f for f in fs if f.get("expected_payout_date") and f["expected_payout_date"] <= a["due_to"]]
    sort = {"priority": lambda f: (not _holds_customer_money(f), _money_done(f), PRIORITY_ORDER.get(f["priority"], 4), -abs(f["open_exposure_vnd"])),
            "missing": lambda f: -abs(f["open_exposure_vnd"]), "overdue": lambda f: -(f.get("days_overdue") or 0),
            "due": lambda f: f.get("expected_payout_date") or "9999", "newest": lambda f: f.get("order_time") or ""}
    key = a.get("sort") if a.get("sort") in sort else "priority"
    rows = sorted(sorted(fs, key=lambda f: f["order_id"]), key=sort[key], reverse=key == "newest")
    limit = a.get("limit") if isinstance(a.get("limit"), int) else 10
    limit = max(1, min(MAX_ROWS, limit))
    causes = ctx.causes()
    return dict(order_count=len(fs), **_totals(fs), by_partner=_group(fs, lambda f: PARTNERS.get(f["provider"], f["provider"])),
                by_cause=_group([f for f in fs if finding_status(f) != "MATCHED"],
                                lambda f: cause_name(f, causes) or "Chưa rõ"),
                orders=[brief(ctx, f, causes) for f in rows[:limit]], not_listed_count=max(0, len(rows) - limit))


def _totals(fs: list[dict]) -> dict:
    return dict(total_missing_vnd=sum(max(f["open_exposure_vnd"], 0) for f in fs),
                total_excess_vnd=sum(max(-f["open_exposure_vnd"], 0) for f in fs),
                total_in_transit_vnd=sum(f["in_transit_vnd"] for f in fs),
                overdue_count=sum(1 for f in fs if (f.get("days_overdue") or 0) > 0 and f["open_exposure_vnd"] > 0))


def _group(fs: list[dict], name) -> list[dict]:
    g: dict[str, list[dict]] = defaultdict(list)
    for f in fs:
        g[name(f)].append(f)
    out = [dict(name=k, order_count=len(v), orders_with_missing_money=sum(f["open_exposure_vnd"] > 0 for f in v),
                **_totals(v)) for k, v in g.items()]
    return sorted(out, key=lambda x: (-x["total_missing_vnd"], -x["total_in_transit_vnd"], x["name"]))


# ------------------------------------------------------------------ chứng từ
@tool("documents", "Liệt kê chứng từ của một đơn (thanh toán, vận đơn COD, dòng tiền đối tác trả, dòng sao kê, hoàn tiền, bút toán) "
                   "và loại nào chưa có. Gọi khi người dùng hỏi bằng chứng, cần xem chứng từ nào, hoặc ngày giao, ngày thu tiền.",
      required=("order_id",), order_id=ORDER_ID)
def get_documents(ctx: ToolContext, a: dict) -> dict:
    oid = norm_order(a.get("order_id"))
    f = ctx.finding(oid)
    if not f:
        return _not_found(oid)
    data, refs = source_data(ctx.conn, ctx.merchant_id), set(f["evidence_refs"])
    day = lambda v: (v or "")[:10] or None  # noqa: E731

    def pick(table: str, test, **cols) -> list[dict]:
        return [{out: (col(r) if callable(col) else r.get(col)) for out, col in cols.items()}
                for r in data[table] if test(r)]

    docs = dict(
        payments=pick("payments", lambda r: r["payment_id"] in refs or r["order_id"] == oid, payment_id="payment_id",
                      recorded_for_order="order_id", gateway_order_ref="provider_order_ref", status="status",
                      amount_vnd="amount_vnd", paid_date=lambda r: day(r.get("captured_at"))),
        cod_shipments=pick("cod_shipments", lambda r: r["order_id"] == oid, shipment_id="shipment_id",
                           carrier=lambda r: PARTNERS.get(r["carrier"], r["carrier"]), collected_vnd="cod_amount_vnd",
                           carrier_fee_vnd="carrier_fee_vnd", delivered_date=lambda r: day(r.get("delivered_at")),
                           remit_status="remit_status", remitted_date=lambda r: day(r.get("remitted_at"))),
        partner_payouts=pick("settlement_lines", lambda r: r["line_id"] in refs, line_id="line_id", gross_vnd="gross_vnd",
                             fee_vnd="fee_vnd", net_vnd="net_vnd", line_status="line_status"),
        bank_credits=pick("bank_statement", lambda r: r["bank_line_id"] in refs, bank_line_id="bank_line_id",
                          value_date="value_date", batch_amount_vnd="amount_vnd"),
        refunds=pick("refunds", lambda r: r["order_id"] == oid, refund_id="refund_id", amount_vnd="amount_vnd",
                     status="status", refunded_date=lambda r: day(r.get("refunded_at"))),
        book_entries=pick("gl_journal", lambda r: r["order_id"] == oid, journal_id="journal_id",
                          account_code="account_code", side="side", amount_vnd="amount_vnd"))
    need = ["payments", "partner_payouts", "bank_credits", "book_entries"] + (["cod_shipments"] if f["method"] == "COD" else [])
    if f["root_cause_code"] in ("DUPLICATE_CAPTURE", "CANCEL_NOT_REFUNDED"):
        need.append("refunds")
    if f["method"] in ("CASH", "TRANSFER"):  # không qua đối tác trả tiền
        need = [x for x in need if x != "partner_payouts"]
    label = dict(payments="giao dịch thanh toán", cod_shipments="vận đơn COD", partner_payouts="dòng tiền đối tác trả",
                 bank_credits="dòng tiền về ngân hàng", refunds="bản ghi hoàn tiền", book_entries="bút toán sổ kế toán")
    return dict(found=True, order_id=oid, **docs, missing_documents=[label[k] for k in need if not docs[k]],
                note="batch_amount_vnd là số tiền cả lần chuyển, có thể gồm nhiều đơn.")


# ------------------------------------------------------------------ việc xử lý
@tool("actions", "Liệt kê đề xuất xử lý đã lập (đề nghị thanh toán, hoàn tiền, sửa sổ), trạng thái duyệt và kết quả. "
                 "Gọi khi hỏi việc nào đang chờ duyệt hoặc đơn này đã xử lý tới đâu.",
      order_id=_s("Mã đơn; bỏ trống để lấy mọi đơn"),
      waiting_only=dict(type="boolean", description="Chỉ lấy việc đang chờ duyệt"))
def list_actions(ctx: ToolContext, a: dict) -> dict:
    oid = norm_order(a["order_id"]) if a.get("order_id") else None
    acts = [x for x in repo.actions(ctx.conn, ctx.merchant_id, oid)
            if ctx.order_scope is None or x["order_id"] in ctx.order_scope]
    if a.get("waiting_only"):
        acts = [x for x in acts if x["status"] in ("PROPOSED", "REVIEWED")]
    acts.sort(key=lambda x: (-x["amount_vnd"], x["action_id"]))
    by: dict[str, int] = defaultdict(int)
    for x in acts:
        by[ACTION_STATUS[x["status"]]] += 1
    return dict(action_count=len(acts), count_by_status=dict(by), actions=[
        dict(action_id=x["action_id"], order_id=x["order_id"], action_type=x["action_type"],
             label=_label(x["label"], ctx.finding(x["order_id"])),
             amount_vnd=x["amount_vnd"], action_status=x["status"], status_label=ACTION_STATUS[x["status"]],
             approvals_needed=x["required_approvals"], who_approves=_approvers(x["required_approvals"], ctx.approvals.order(ctx.merchant_id))) for x in acts[:MAX_ROWS]],
        note="Chưa có việc nào được lập thì xem đề xuất trong get_order." if not acts else None)


# ------------------------------------------------------------------ tổng quan, kênh, biểu phí
@tool("actions", "Chuẩn bị một việc xử lý cho một đơn để người dùng bấm nút Gửi đi duyệt. Gọi khi người dùng nhờ tạo việc, lập đề xuất, "
                 "đề nghị đối tác thanh toán, hoàn tiền hoặc sửa sổ cho một đơn. Hàm này chưa tạo gì: việc chỉ được lưu khi người dùng bấm nút.",
      required=("order_id",), order_id=ORDER_ID)
def prepare_task(ctx: ToolContext, a: dict) -> dict:
    oid = norm_order(a.get("order_id"))
    f = ctx.finding(oid)
    if not f:
        return _not_found(oid)
    status = finding_status(f)
    if status in ("MATCHED", "WAIT"):
        return dict(ready=False, order_id=oid, reason=f"{STATUS[status]}: đơn này chưa có việc gì phải làm.")
    if oid in ctx.handled():
        return dict(ready=False, order_id=oid, reason="Mọi việc của đơn này đã làm xong.")
    live = {x["action_type"]: x for x in repo.actions(ctx.conn, ctx.merchant_id, oid) if x["status"] not in ("REJECTED", "CANCELLED")}
    recs = ctx.approvals.recommendations(f)
    todo = [r for r in recs if r["action_type"] not in live]
    if not todo:
        have = [dict(label=_label(x["label"], f), status=ACTION_STATUS.get(x["status"], x["status"])) for x in live.values()]
        return dict(ready=False, order_id=oid, existing=have,
                    reason="Việc cho đơn này đã được lập." if have else "Hệ thống chưa có việc đề xuất cho đơn này, cần người xem chứng từ.")
    r = todo[0]
    return dict(ready=True, order_id=oid, action_type=r["action_type"], label=_label(r["label"], f), amount_vnd=r["amount_vnd"],
                partner=PARTNERS.get(f["provider"], f["provider"]), approvals_needed=r["required_approvals"], who_approves=_approvers(r["required_approvals"], ctx.approvals.order(ctx.merchant_id)),
                note="Chưa tạo. Người dùng bấm nút Gửi đi duyệt dưới câu trả lời thì việc mới được lưu và chờ duyệt.")


@tool("summary", "Số liệu chung của cả shop: số đơn, tỷ lệ khớp, tiền đã về, đang về, còn thiếu, thu thừa của khách.")
def shop_summary(ctx: ToolContext, a: dict) -> dict:
    s = repo.analysis(ctx.conn, ctx.merchant_id)["summary"]
    n, done = s["status_counts"], len(ctx.handled())
    left = _totals(ctx.approvals.settled(ctx.merchant_id, repo.findings(ctx.conn, ctx.merchant_id)))  # đã trừ phần thu được
    return dict(data_until=cal.CUTOFF_DATE.isoformat(), order_count=s["orders"], matched_count=n["MATCHED"],
                waiting_count=n["WAIT"], handled_count=done,  # đã làm xong mọi việc, chờ dữ liệu mới xác nhận
                need_action_count=n["OPEN"] + n["NEEDS_REVIEW"] + n["DATA_MISSING"] - done,
                match_rate_pct=round(100 * s["match_rate"], 1) if s["match_rate"] is not None else None,
                gmv_vnd=s["gmv_vnd"], received_vnd=s["received_vnd"], in_transit_vnd=s["in_transit_vnd"],
                total_missing_vnd=left["total_missing_vnd"], total_excess_vnd=left["total_excess_vnd"],
                books_only_count=s["bookkeeping_only"])


@tool("channels", "So sánh các kênh bán và đối tác: số đơn, doanh thu, tỷ lệ phí thực tế, số ngày trả tiền, tiền quá hạn.")
def channel_stats(ctx: ToolContext, a: dict) -> dict:
    return dict(channels=[dict(
        channel=CHANNELS.get(x["channel"], x["channel"]), partner=PARTNERS.get(x["provider"], x["provider"]),
        order_count=x["orders"], gmv_vnd=x["gmv_vnd"], fee_pct=x["effective_fee_pct"],
        match_rate_pct=round(100 * x["match_rate"], 1) if x["match_rate"] is not None else None,
        payout_working_days=x["sla_business_days"], need_action_count=x["exceptions"],
        overdue_vnd=x["overdue_exposure_vnd"], in_transit_vnd=x["in_transit_vnd"])
        for x in repo.analysis(ctx.conn, ctx.merchant_id)["channels"]])


@tool("channels", "Đề xuất về kênh thu tiền của shop (giữ, đổi, thêm) kèm lý do, dịch vụ VPBank gần nhất và điều kiện để dịch vụ đó tốt "
                  "hơn. Gọi khi hỏi kênh nào tốt nhất, có nên đổi cổng, thêm cách thu tiền, hoặc hỏi về dịch vụ VPBank.")
def channel_advice(ctx: ToolContext, a: dict) -> dict:
    r = repo.analysis(ctx.conn, ctx.merchant_id)["recommendation"]
    decision = {"KEEP": "Giữ", "CHANGE": "Xem xét đổi", "ADD": "Giữ và thử thêm cách thu"}
    return dict(advice=[dict(channel=CHANNELS.get(x["channel"], x["channel"]), decision=decision[x["decision"]], headline=x["headline"],
                             reason=x["reason"], nearest_vpbank_service=x["vpbank_product"],
                             vpbank_better_when=x["vpbank_condition"]) for x in r["advice"]],
                vpbank_fee_known=False, vpbank_note="Chưa có phí và thời gian tiền về chính thức của VPBank nên chưa so sánh được hai điểm này.",
                basis="Đề xuất theo quy tắc của hệ thống, cần chạy thử để kiểm chứng.")


@tool("fees", "Biểu phí và thời hạn trả tiền theo hợp đồng với từng đối tác, gồm cả biểu cũ và ngày áp dụng.",
      partner=_s("Đối tác; bỏ trống để lấy tất cả", enum=list(PARTNERS.values())))
def partner_fees(ctx: ToolContext, a: dict) -> dict:
    code = _partner_code(a["partner"]) if a.get("partner") else None
    pct = lambda r, k: round(int(r.get(k) or 0) / 100, 2)  # noqa: E731
    used, waiting = effective_contracts(ctx.conn, ctx.merchant_id)
    row = lambda r: dict(  # noqa: E731
        contract_id=r["contract_id"], partner=PARTNERS.get(r["provider"], r["provider"]), card_type=r.get("rail") or None,
        fee_pct=pct(r, "percent_bps"), fixed_fee_vnd=int(r.get("fixed_fee_vnd") or 0),
        commission_pct=pct(r, "commission_bps"), payment_fee_pct=pct(r, "payment_fee_bps"),
        withholding_pct=pct(r, "withholding_bps"), payout_working_days=int(r.get("sla_business_days") or 0),
        effective_from=r["effective_from"], effective_to=r.get("effective_to") or None, entered_by_shop="fee_version_id" in r)
    out = dict(note="Biểu phí giả lập của bộ dữ liệu cuộc thi, không phải biểu phí chính thức.",
               contracts=[row(r) for r in used if code is None or r["provider"] == code])
    waiting = [row(r) for r in waiting if code is None or r["provider"] == code]
    return out | (dict(not_used_yet=waiting, not_used_yet_reason="Chờ chủ shop xác nhận hoặc chờ đối soát lại") if waiting else {})
