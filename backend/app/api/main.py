"""REST API (driving adapter). Tên endpoint theo BRD mục 14, thêm vài GET tiện cho UI.

Chạy:  uvicorn app.api.main:app --reload --port 8000   (từ thư mục backend/)
"""
from __future__ import annotations

import csv
from contextlib import asynccontextmanager
from datetime import date
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import config, container, db
from .. import events as ev
from .. import repository as repo
from .. import scenarios as scenarios_svc
from ..adapters.llm.faulty import MODES as FAULT_MODES
from ..agents.specs import AGENTS
from ..approvals import consent as consent_svc
from ..approvals.fsm import DomainError, allowed_events
from ..audit import log as audit
from ..rules import calendar as cal
from ..rules.channels import recommend
from ..rules.evaluate import evaluate_merchant
from ..rules.metrics import by_channel, merchant_summary, sort_queue
from .security import ROLE_LABELS, USERS, Gate, Principal, Sessions, bearer, x_merchant

STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    c = container.build(reset=True)
    STATE["c"] = c
    STATE["gate"] = Gate(Sessions(), c)
    yield
    c.conn.close()


app = FastAPI(title="Full Moon Squad – Revenue Assurance Agent API", version="0.1.0", lifespan=lifespan)


@app.exception_handler(DomainError)
async def domain_error(_: Request, e: DomainError):
    return JSONResponse(status_code=e.http, content={"detail": {"code": e.code, "message": e.message}})


# Đường không cần đăng nhập (chọn user mẫu, thông tin hệ thống, bảng phân tích tổng của đội).
PUBLIC_PATHS = {"/api/auth/users", "/api/auth/login", "/api/system", "/api/dataset/root-causes"}


def _token(request: Request) -> str | None:
    return (request.headers.get("authorization") or "").removeprefix("Bearer ").strip() or None


@app.middleware("http")
async def authenticate_first(request: Request, call_next):
    """Bước 1 của gateway chạy TRƯỚC kiểm đầu vào: request chưa xác thực bị 401 (và ghi audit) trước khi
    body được đọc. Nhờ vậy thứ tự thật là 1 xác thực → 5 schema → 3 RBAC → 2 cô lập → 6 tần suất."""
    path = request.url.path
    if path.startswith("/api/") and path not in PUBLIC_PATHS and "gate" in STATE:
        if not STATE["gate"].sessions.resolve(_token(request)):
            C().bus.publish(ev.ACCESS_DENIED, actor="anonymous", merchant_id=None, subject_id=path,
                            payload=dict(reason="unauthenticated", path=path, method=request.method))
            return JSONResponse(status_code=401, content={"detail": {
                "code": "unauthenticated", "message": "Phiên đăng nhập không hợp lệ hoặc đã hết hạn."}})
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, e: RequestValidationError):
    """Bước 5: đầu vào sai schema → 422 cùng dạng lỗi với các lỗi khác, có ghi audit (không ghi giá trị đã gửi)."""
    uid = STATE["gate"].sessions.resolve(_token(request)) if "gate" in STATE else None
    fields = [".".join(str(x) for x in err.get("loc", ())) for err in e.errors()]
    C().bus.publish(ev.REQUEST_REJECTED, actor=uid or "anonymous",
                    merchant_id=USERS[uid]["merchant_id"] if uid else None, subject_id=request.url.path,
                    payload=dict(reason="invalid_input", path=request.url.path, method=request.method, fields=fields))
    return JSONResponse(status_code=422, content={"detail": {
        "code": "invalid_input", "message": "Dữ liệu gửi lên không đúng định dạng: " + ", ".join(fields),
        "fields": fields}})


def C():
    return STATE["c"]


def gate():
    return STATE["gate"]


# ------------------------------------------------------------------ models (bước 5: kiểm đầu vào)
class LoginIn(BaseModel):
    user_id: str = Field(max_length=40)


class ReconcileMerchantIn(BaseModel):
    merchant_id: str | None = Field(default=None, pattern=r"^MCH-\d{3}$")
    cutoff: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ReconcileOrderIn(BaseModel):
    merchant_id: str | None = Field(default=None, pattern=r"^MCH-\d{3}$")
    order_id: str = Field(pattern=r"^ORD-[A-Z0-9]{4,6}$")


class ActionIn(BaseModel):
    comment: str = Field(default="", max_length=500)
    approver_id: str | None = None
    decision: Literal["approve", "reject"] | None = None


class AIRunIn(BaseModel):
    order_id: str = Field(pattern=r"^ORD-[A-Z0-9]{4,6}$")
    action_id: str | None = None
    simulate: str | None = None


class ConsentIn(BaseModel):
    merchant_id: str | None = Field(default=None, pattern=r"^MCH-\d{3}$")
    purpose: Literal["FINANCING", "RM_VIEW"]
    scope: str = Field(default="Chỉ số doanh thu đã xác minh 90 ngày gần nhất", max_length=200)
    days: int = Field(default=180, ge=1, le=365)


class ChannelsIn(BaseModel):
    merchant_id: str | None = Field(default=None, pattern=r"^MCH-\d{3}$")


# ------------------------------------------------------------------ auth
@app.get("/api/auth/users")
async def list_users():
    """Chỉ cho prototype: danh sách user mẫu để chọn vai trò khi đăng nhập giả lập."""
    return [dict(user_id=k, name=v["name"], role=v["role"], role_label=ROLE_LABELS[v["role"]],
                 merchant_id=v["merchant_id"]) for k, v in USERS.items()]


@app.post("/api/auth/login")
async def login(body: LoginIn):
    tok = gate().sessions.login(body.user_id)
    u = USERS[body.user_id]
    return dict(token=tok, user_id=body.user_id, name=u["name"], role=u["role"], role_label=ROLE_LABELS[u["role"]],
                merchant_id=u["merchant_id"])


@app.get("/api/me")
async def me(authorization=Depends(bearer)):
    uid = gate().sessions.resolve((authorization or "").removeprefix("Bearer ").strip())
    if not uid:
        raise HTTPException(401, detail=dict(code="unauthenticated", message="Chưa đăng nhập."))
    u = USERS[uid]
    return dict(user_id=uid, name=u["name"], role=u["role"], role_label=ROLE_LABELS[u["role"]], merchant_id=u["merchant_id"])


@app.get("/api/system")
async def system():
    c = C()
    return dict(rule_version=config.RULE_VERSION, demo_mode=config.DEMO_MODE, data_dir=str(config.DATA_DIR.name),
                data_label="Fixture tự dựng (chưa phải dataset của đề)" if config.DATA_DIR.name == "fixture" else "Dataset",
                ingest=c.ingest_report,
                # API công khai: chỉ đếm theo mã lỗi + bảng, không lộ mã bản ghi hay merchant.
                ingest_issues=db.rows(c.conn, "SELECT code, source_table, COUNT(*) AS rows FROM ingest_issues "
                                               "GROUP BY code, source_table ORDER BY code, source_table"),
                llm=c.gateway.provider_info, fault_modes=FAULT_MODES,
                agents={k: dict(prompt_version=v.prompt_version, external_output=v.external_output,
                                allowed_fields={s: list(f) for s, f in v.allowed_fields.items()},
                                reads_free_text=v.allow_untrusted_text) for k, v in AGENTS.items()})


# ------------------------------------------------------------------ RM: merchant đã đồng ý chia sẻ
@app.get("/api/rm/merchants")
async def rm_merchants(request: Request, authorization=Depends(bearer)):
    uid = gate().sessions.resolve((authorization or "").removeprefix("Bearer ").strip())
    if not uid:
        raise HTTPException(401, detail=dict(code="unauthenticated", message="Chưa đăng nhập."))
    if USERS[uid]["role"] != "rm":
        u = USERS[uid]
        raise gate()._deny(403, "role_forbidden", "Chỉ RM dùng API này.",
                           Principal(user_id=uid, name=u["name"], role=u["role"], home_merchant=u["merchant_id"]), request)
    c = C()
    out = []
    for m in db.rows(c.conn, "SELECT merchant_id, trade_name, business_type FROM merchants ORDER BY merchant_id"):
        out.append(m | dict(shared=bool(consent_svc.active(c.conn, m["merchant_id"], "RM_VIEW"))))
    return out


# ------------------------------------------------------------------ reconcile
@app.post("/api/reconcile/merchant")
async def reconcile_merchant(body: ReconcileMerchantIn, request: Request, authorization=Depends(bearer),
                             xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_aggregate", body.merchant_id, xm)
    c = C()
    a = repo.analysis(c.conn, p.merchant_id)
    findings = None
    if body.cutoff:
        try:
            cutoff = date.fromisoformat(body.cutoff)
        except ValueError:
            raise HTTPException(422, detail=dict(code="invalid_input", message="cutoff không phải ngày hợp lệ.",
                                                 fields=["body.cutoff"]))
        if cutoff != cal.CUTOFF_DATE:
            # Tính lại theo ngày chốt khác: hàm thuần, chỉ đọc, KHÔNG ghi finding/hành động/audit.
            a, findings = _analysis_at(c.conn, p.merchant_id, cutoff)
    if p.role == "rm":  # RM chỉ thấy chỉ số tổng hợp + đề xuất kênh
        return dict(merchant=a["merchant"], summary={k: v for k, v in a["summary"].items() if k != "non_revenue"},
                    channels=a["channels"], recommendation=a["recommendation"], cutoff_date=a["cutoff_date"],
                    queue=None, view="aggregate")
    scope = _approver2_scope(c.conn, p)
    queue = [f for f in sort_queue(findings if findings is not None else repo.findings(c.conn, p.merchant_id))
             if scope is None or f["order_id"] in scope]
    acts = [x for x in repo.actions(c.conn, p.merchant_id) if scope is None or x["order_id"] in scope]
    return a | dict(queue=[_light(f) for f in queue], view="full" if scope is None else "second_approval",
                    pending_actions=sum(1 for x in acts if x["status"] in ("PROPOSED", "SUBMITTED", "PENDING_SECOND", "NEEDS_REVIEW")))


def _analysis_at(conn, merchant_id: str, cutoff: date) -> tuple[dict, list[dict]]:
    data = db.MerchantScope(conn, merchant_id).load_all()
    r = evaluate_merchant(data, cutoff)
    channels = by_channel(r["findings"])
    merchant = data["merchants"][0]
    a = dict(merchant=merchant, summary=merchant_summary(r["findings"], r["non_revenue"], r["batch_checks"]),
             channels=channels, recommendation=recommend(merchant, channels), batch_checks=r["batch_checks"],
             cutoff_date=cutoff.isoformat(), rule_version=config.RULE_VERSION, what_if=True)
    return a, r["findings"]


def _approver2_scope(conn, p) -> set[str] | None:
    """RBAC 9.4: người duyệt cấp 2 chỉ xem các ca cần duyệt 2 cấp. None = không giới hạn."""
    if p.role != "approver2":
        return None
    return {a["order_id"] for a in repo.actions(conn, p.merchant_id) if a["required_approvals"] >= 2}


def _check_order_access(c, p, request: Request, order_or_finding_id: str) -> dict:
    """Tra finding trong merchant của phiên. Đơn của merchant khác → 403 cross_merchant + audit (mục 12:
    "truy cập chéo → 403 + audit"); chấp nhận việc 403/404 cho biết mã có tồn tại ở nơi khác hay không,
    vì đó chỉ là mã đơn, không có dữ liệu. Ngoài phạm vi người duyệt cấp 2 → 403 role_forbidden."""
    f = repo.finding(c.conn, p.merchant_id, order_or_finding_id)
    if not f:
        owner = repo.finding_owner(c.conn, order_or_finding_id)
        if owner and owner != p.merchant_id:
            raise gate()._deny(403, "cross_merchant", "Không được truy cập dữ liệu của merchant khác.", p, request, owner)
        raise HTTPException(404, detail=dict(code="not_found", message=f"Không có đơn {order_or_finding_id}."))
    scope = _approver2_scope(c.conn, p)
    if scope is not None and f["order_id"] not in scope:
        raise gate()._deny(403, "role_forbidden", "Người duyệt cấp 2 chỉ xem các ca cần duyệt 2 cấp.", p, request,
                           p.merchant_id)
    return f


def _light(f: dict) -> dict:
    keys = ("finding_id", "order_id", "channel", "method", "provider", "order_time", "gmv_vnd", "contractual_net_vnd",
            "expected_payout_date", "grace_end_date", "received_vnd", "open_exposure_vnd", "in_transit_vnd",
            "root_cause_code", "category", "priority", "money_state", "is_exception", "needs_ai", "days_overdue", "owner")
    return {k: f.get(k) for k in keys}


@app.get("/api/orders")
async def orders(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    scope = _approver2_scope(C().conn, p)
    return [_light(f) for f in repo.findings(C().conn, p.merchant_id) if scope is None or f["order_id"] in scope]


@app.post("/api/reconcile/order")
async def reconcile_order(body: ReconcileOrderIn, request: Request, authorization=Depends(bearer),
                          xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_orders", body.merchant_id, xm)
    c = C()
    f = _check_order_access(c, p, request, body.order_id)
    scope = db.MerchantScope(c.conn, p.merchant_id)
    refs = set(f["evidence_refs"])
    order_ids = {f["order_id"]} | {x for m in f["extra"].get("mapping", []) for x in m[1:]}
    records = {
        "sales_orders": [_mask(o) for o in scope.table("sales_orders") if o["order_id"] in order_ids],
        "payments": [x for x in scope.table("payments") if x["payment_id"] in refs],
        "cod_shipments": [x for x in scope.table("cod_shipments") if x["shipment_id"] in refs],
        "settlement_lines": [x for x in scope.table("settlement_lines") if x["line_id"] in refs],
        "settlements": [x for x in scope.table("settlements") if x["settlement_id"] in refs],
        "bank_statement": [_mask_account(x) for x in scope.table("bank_statement") if x["bank_line_id"] in refs],
        "gl_journal": [x for x in scope.table("gl_journal") if x["journal_id"] in refs],
        "merchant_provider_contracts": [x for x in scope.table("merchant_provider_contracts") if x["contract_id"] in refs],
        "ops_tickets": [x for x in scope.table("ops_tickets") if x["ticket_id"] in refs],
    }
    acts = [a | {"allowed_events": allowed_events(a, p.actor)} for a in repo.actions(c.conn, p.merchant_id, f["order_id"])]
    subjects = [f["finding_id"]] + [a["action_id"] for a in acts]
    trail = [e for e in audit.events(c.conn, p.merchant_id, limit=500) if e["subject_id"] in subjects]
    return dict(finding=f, actions=acts, records=records, ai_runs=repo.ai_runs(c.conn, p.merchant_id, f["order_id"]),
                audit=trail)


def _mask(o: dict) -> dict:
    return {k: ("Đã che" if k.startswith("buyer_") else v) for k, v in o.items()}


def _mask_account(b: dict) -> dict:
    """Tài khoản đối ứng của chuyển khoản có thể là tài khoản người mua: UI chỉ hiện 4 ký tự cuối."""
    acc = b.get("counterparty_account") or ""
    return b | {"counterparty_account": ("••••" + acc[-4:]) if acc else acc}


@app.get("/api/findings/{finding_id}")
async def get_finding(finding_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    return _check_order_access(C(), p, request, finding_id)


# ------------------------------------------------------------------ actions
@app.get("/api/actions")
async def list_actions(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_actions", x_merchant=xm)
    from ..rules.routing import PRIORITY_ORDER
    scope = _approver2_scope(C().conn, p)
    acts = [a for a in repo.actions(C().conn, p.merchant_id) if scope is None or a["order_id"] in scope]
    acts.sort(key=lambda a: (PRIORITY_ORDER.get(a["priority"], 9), a["action_id"]))
    return [a | {"allowed_events": allowed_events(a, p.actor)} for a in acts]


@app.post("/api/actions/{action_id}/{event}")
async def act(action_id: str, event: Literal["submit", "approve", "reject", "send"], body: ActionIn,
              request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "act", x_merchant=xm)
    c = C()
    owner = repo.action_owner(c.conn, action_id)
    if owner and p.merchant_id and owner != p.merchant_id:
        raise gate()._deny(403, "cross_merchant", "Không được thao tác hành động của merchant khác.", p, request, owner)
    if p.merchant_id is None:
        p.merchant_id = owner
    if body.approver_id and body.approver_id != p.user_id:
        raise gate()._deny(403, "approver_mismatch", "approver_id phải là người đang đăng nhập.", p, request, p.merchant_id)
    if event == "approve" and body.decision == "reject":
        event = "reject"
    return c.approvals.transition(p.merchant_id, action_id, event, p.actor, body.comment)


# ------------------------------------------------------------------ AI
@app.post("/api/ai/{agent}/run")
async def run_agent(agent: Literal["investigator", "advisor"], body: AIRunIn, request: Request,
                    authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "run_ai", x_merchant=xm)
    if body.simulate and (not config.DEMO_MODE or body.simulate not in FAULT_MODES):
        raise HTTPException(422, detail=dict(code="bad_request", message="Chế độ mô phỏng không hợp lệ."))
    c = C()
    _check_order_access(c, p, request, body.order_id)
    return c.runner.run(agent, p.merchant_id, body.order_id, p.user_id, action_id=body.action_id, simulate=body.simulate)


# ------------------------------------------------------------------ consent
@app.get("/api/consent")
async def list_consent(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "consent", x_merchant=xm)
    return [x | {"active": consent_svc.is_active(x)} for x in repo.consents(C().conn, p.merchant_id)]


@app.post("/api/consent")
async def grant_consent(body: ConsentIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "consent", body.merchant_id, xm)
    c = C()
    return consent_svc.grant(c.conn, c.bus, p.merchant_id, body.purpose, body.scope, p.actor, body.days)


@app.post("/api/consent/{consent_id}/revoke")
async def revoke_consent(consent_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "consent", x_merchant=xm)
    c = C()
    return consent_svc.revoke(c.conn, c.bus, p.merchant_id, consent_id, p.actor)


@app.get("/api/financing/verified-revenue")
async def verified_revenue(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Dùng doanh thu đã xác minh cho tài trợ vốn: bắt buộc consent FINANCING (roadmap, không thuộc MVP)."""
    p = gate().check(request, authorization, "financing", x_merchant=xm)
    c = C()
    cs = consent_svc.require(c.conn, p.merchant_id, "FINANCING")
    s = repo.analysis(c.conn, p.merchant_id)["summary"]
    return dict(merchant_id=p.merchant_id, consent_id=cs["consent_id"], verified_received_vnd=s["received_vnd"],
                in_transit_vnd=s["in_transit_vnd"], open_shortage_vnd=s["shortage_vnd"],
                note="Chỉ số tổng hợp; không có dữ liệu người mua.")


# ------------------------------------------------------------------ channels
@app.post("/api/channels/recommend")
async def channels(body: ChannelsIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "channels", body.merchant_id, xm)
    return repo.analysis(C().conn, p.merchant_id)["recommendation"]


# ------------------------------------------------------------------ audit
@app.get("/api/audit")
async def get_audit(request: Request, subject: str | None = None, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "audit", x_merchant=xm)
    evs = audit.events(C().conn, p.merchant_id, subject, limit=300)
    scope = _approver2_scope(C().conn, p)
    if scope is not None:
        keep = tuple(f"FND-{o}" for o in scope) + tuple(f"ACT-{o}-" for o in scope)
        evs = [e for e in evs if (e["subject_id"] or "").startswith(keep)]
    return evs


@app.get("/api/audit/verify")
async def verify_audit(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    gate().check(request, authorization, "audit", x_merchant=xm)
    return audit.verify(C().conn)


@app.post("/api/demo/audit/tamper")
async def tamper(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "audit", x_merchant=xm)
    if not config.DEMO_MODE:
        raise HTTPException(404)
    c = C()
    ev_ = audit.events(c.conn, p.merchant_id, limit=1000)
    if not ev_:
        raise HTTPException(409, detail=dict(code="empty", message="Chưa có sự kiện."))
    target = ev_[len(ev_) // 2]["seq"]
    audit.tamper_for_demo(c.conn, target)
    return dict(tampered_seq=target, verify=audit.verify(c.conn))


@app.get("/api/mock/inbox")
async def inbox(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_actions", x_merchant=xm)
    scope = _approver2_scope(C().conn, p)
    acts = {a["action_id"] for a in repo.actions(C().conn, p.merchant_id) if scope is None or a["order_id"] in scope}
    return [x for x in C().partners.inbox if x["payload"]["reference"] in acts]


# ------------------------------------------------------------------ kịch bản kiểm thử (đáp án tính tay)
@app.get("/api/scenarios")
async def run_scenarios(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """So kết quả rule engine với data/scenarios/kich_ban_kiem_thu.csv, chỉ cho merchant của phiên."""
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    res = scenarios_svc.run_merchant(C().conn, p.merchant_id)
    scope = _approver2_scope(C().conn, p)
    if scope is not None:
        res = [r for r in res if r["order_id"] in scope]
    return dict(results=res, summary=scenarios_svc.summary(res), fixture=scenarios_svc.is_fixture(),
                rule_version=config.RULE_VERSION, cutoff_date=cal.CUTOFF_DATE.isoformat())


# ------------------------------------------------------------------ toàn bộ dataset (bảng phân tích của đội)
@app.get("/api/dataset/root-causes")
async def dataset_root_causes():
    path = config.ANALYSIS_DIR / "A2_3_RootCause.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        for k in ("orders", "exposure_net", "shortage", "excess"):
            r[k] = int(r[k])
        r["share_abs"] = float(str(r["share_abs"]).replace(",", "."))
    return rows
