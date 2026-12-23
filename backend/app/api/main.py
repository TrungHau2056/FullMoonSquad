"""REST API v1 (driving adapter). Endpoint theo docs/tech/Sequence_Diagram.md, mục "API used".

Chạy:  uvicorn app.api.main:app --reload --port 8000   (từ thư mục backend/)
Tài liệu OpenAPI: /api/v1/docs. Quy ước lỗi, Idempotency-Key, phân trang: xem app/api/http.py.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import csv
import logging
import threading
import uuid
from time import perf_counter
from pathlib import Path
from urllib.parse import unquote
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, Path as PathParam, Query, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import config, container, db
from .. import events as ev
from .. import repository as repo
from .. import scenarios as scenarios_svc
from .. import telemetry
from ..adapters.llm.faulty import MODES as FAULT_MODES
from ..agents.runner import adrive
from ..agents.specs import AGENTS
from ..approvals import consent as consent_svc
from ..approvals.fsm import DomainError, PENDING_APPROVAL
from ..approvals.service import finding_status
from ..audit import log as audit
from ..audit.log import VN_TZ
from ..chat import service as chat_svc
from ..chat import sources as chat_sources
from ..ingest.pii import EMAIL_RE, PHONE_RE, redact
from ..rules import calendar as cal
from ..rules.fees import fee_checks
from ..rules.metrics import merchant_summary, overview, sort_queue
from ..rules.routing import PRIORITY_ORDER
from ..services.fees import effective_contracts
from ..services.reconciliation import source_data
from ..services.trace import order_trace
from .openapi import (AI, APPROVAL, BAD_CURSOR, CASE, CHANNEL, CHAT_DOWN, CHAT_LIMITED, DEMO, DESCRIPTION, IMPORT, NEED_MERCHANT, NOT_FOUND,
                      PARTNER_TAG, RATE_LIMITED, SESSION, SETTINGS, TAGS, TRACE, add_problem_schema, doc)
from .http import ProblemError, cursor_seq, idempotent, paginate, problem, request_id
from . import sse
from .security import ROLE_LABELS, USERS, Gate, Principal, Sessions, bearer, bearer_scheme, x_merchant

PREFIX = "/api/v1"
STATE: dict = {}


_INIT = threading.Lock()


def _ensure_state() -> None:
    """Dựng container một lần. Chạy từ lifespan, hoặc ở request đầu tiên khi nền tảng (Vercel) không gọi lifespan."""
    with _INIT:
        if "gate" not in STATE:
            start = perf_counter()
            try:
                c = container.build(reset=True)
            except Exception as e:
                telemetry.log("startup_failed", logging.ERROR, error=type(e).__name__, where=telemetry.where(e))
                raise
            telemetry.log("startup", duration_ms=telemetry.ms_since(start),
                          findings=c.conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0], rule_version=config.RULE_VERSION, **c.gateway.provider_info)
            STATE["c"] = c
            STATE["gate"] = Gate(Sessions(), c)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_state()
    yield
    STATE.pop("gate", None)
    STATE.pop("c").conn.close()


app = FastAPI(title="Full Moon Squad – Revenue Assurance Agent API", version="1.0.0", lifespan=lifespan,
              docs_url=f"{PREFIX}/docs", openapi_url=f"{PREFIX}/openapi.json", redoc_url=None, openapi_tags=TAGS,
              description=DESCRIPTION,
              swagger_ui_parameters=dict(displayRequestDuration=True, defaultModelsExpandDepth=-1))
r = APIRouter(prefix=PREFIX)


def C():
    return STATE["c"]


def gate() -> Gate:
    return STATE["gate"]


# ------------------------------------------------------------------ lỗi → RFC 9457
@app.exception_handler(DomainError)
async def _domain_error(request: Request, e: DomainError):
    return problem(request, e.http, e.code, e.message, **getattr(e, "extensions", {}))


@app.exception_handler(ProblemError)
async def _problem_error(request: Request, e: ProblemError):
    return problem(request, e.status, e.code, e.detail, e.headers, **e.extensions)


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, e: StarletteHTTPException):
    d = e.detail if isinstance(e.detail, dict) else dict(code="not_found" if e.status_code == 404 else "error",
                                                         message=str(e.detail))
    ext = {k: v for k, v in d.items() if k not in ("code", "message")}
    return problem(request, e.status_code, d.get("code", "error"), d.get("message", ""), e.headers, **ext)


@app.exception_handler(RequestValidationError)
async def _invalid_input(request: Request, e: RequestValidationError):
    """Bước 5: đầu vào sai schema → 422, có ghi audit (không ghi giá trị đã gửi)."""
    uid = gate().sessions.resolve(_token(request)) if "gate" in STATE else None
    fields = [".".join(str(x) for x in err.get("loc", ())) for err in e.errors()]
    fields = [redact(x[:120]) for x in fields[:20]]  # tên trường cũng do người gửi đặt
    C().bus.publish(ev.REQUEST_REJECTED, actor=uid or "anonymous",
                    merchant_id=USERS[uid]["merchant_id"] if uid else None, subject_id=request.url.path,
                    payload=dict(reason="invalid_input", path=request.url.path, method=request.method, fields=fields))
    return problem(request, 422, "invalid_input", "Dữ liệu gửi lên không đúng định dạng: " + ", ".join(fields),
                   fields=fields)


# ------------------------------------------------------------------ middleware
PUBLIC_PATHS = {f"{PREFIX}/auth/users", f"{PREFIX}/auth/login", f"{PREFIX}/system", f"{PREFIX}/dataset/root-causes",
                f"{PREFIX}/docs", f"{PREFIX}/openapi.json", f"{PREFIX}/health", "/api/feedback"}


def _token(request: Request) -> str | None:
    return (request.headers.get("authorization") or "").removeprefix("Bearer ").strip() or None


@app.middleware("http")
async def authenticate_first(request: Request, call_next):
    """Xác thực chạy TRƯỚC kiểm đầu vào: request chưa xác thực bị 401 (có audit) trước khi body được đọc.
    Thứ tự: 1 xác thực → 5 schema → 3 RBAC → 2 cô lập merchant → 6 tần suất. Mọi response mang X-Request-ID."""
    rid = request_id(request)
    start = perf_counter()
    cold = "gate" not in STATE
    if cold:  # nằm ngoài request_scope: nhật ký đối soát lúc khởi động không thuộc request này
        await asyncio.to_thread(_ensure_state)
    with telemetry.request_scope(rid):
        try:
            resp = await _handle(request, call_next)
        except Exception as e:  # noqa: BLE001 - lỗi chưa lường: trả request_id để tra log, không lộ lời lỗi
            telemetry.log("unhandled_error", logging.ERROR, path=_log_path(request), error=type(e).__name__,
                          where=telemetry.where(e))
            resp = problem(request, 500, "internal_error", "Lỗi máy chủ. Gửi kèm request_id khi báo lỗi.")
        _log_request(request, resp.status_code, telemetry.ms_since(start), cold)
    resp.headers["X-Request-ID"] = rid
    if request.headers.get("traceparent"):
        resp.headers["traceparent"] = request.headers["traceparent"]
    return resp


def _log_path(request: Request) -> str:
    """Đường dẫn do người gọi gõ: có dạng số điện thoại hay email thì không ghi."""
    path = request.url.path[:200]
    return "(đã che)" if PHONE_RE.search(path) or EMAIL_RE.search(path) else path


def _log_request(request: Request, status: int, ms: int, cold: bool) -> None:
    path = request.url.path
    if status < 400 and not cold and (not path.startswith("/api/") or path == f"{PREFIX}/health"):
        return  # file tĩnh và health check chạy ổn thì không ghi
    s = request.state
    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
    telemetry.log("request", level, method=request.method, path=_log_path(request), status=status, duration_ms=ms,
                  code=getattr(s, "error_code", None), user_id=getattr(s, "user_id", None),
                  merchant_id=getattr(s, "merchant_id", None), cold_start=cold or None,
                  traceparent=(request.headers.get("traceparent") or "")[:64] or None)


async def _handle(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in PUBLIC_PATHS:
        if not gate().sessions.resolve(_token(request)):
            C().bus.publish(ev.ACCESS_DENIED, actor="anonymous", merchant_id=None, subject_id=path,
                            payload=dict(reason="unauthenticated", path=path, method=request.method))
            return problem(request, 401, "unauthenticated", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
                           {"WWW-Authenticate": "Bearer"})
    # Ký tự NUL không lưu được vào Postgres: chặn ở đây thay vì lỗi 500 lúc ghi.
    raw = await request.body() if path.startswith("/api/") and request.method in ("POST", "PUT", "PATCH") else b""
    if path.startswith("/api/") and ("\x00" in unquote(f"{path}?{request.url.query}") or b"\\u0000" in raw or b"\x00" in raw):
        return problem(request, 422, "invalid_input", "Dữ liệu gửi lên có ký tự không hợp lệ.")
    return await call_next(request)


# ------------------------------------------------------------------ models (bước 5: kiểm đầu vào)
MERCHANT = r"^MCH-\d{3}$"
ORDER = r"^ORD-[A-Z0-9]{4,6}$"


def _example(**body) -> ConfigDict:
    """Nội dung mẫu điền sẵn trong Swagger."""
    return ConfigDict(json_schema_extra={"examples": [body]})


FindingId = Annotated[str, PathParam(description="Mã đơn `ORD-…` hoặc mã ca `FND-ORD-…`",
                                     openapi_examples={"don": dict(summary="Đơn COD quá hạn", value="ORD-00047")})]
ActionId = Annotated[str, PathParam(description="Mã đề xuất, lấy từ `GET /actions`",
                                    openapi_examples={"dx": dict(summary="Đề xuất 1 của ORD-00047",
                                                                 value="ACT-ORD-00047-1")})]


class LoginIn(BaseModel):
    model_config = _example(user_id="u-018-owner")
    user_id: str = Field(max_length=40)


class ImportIn(BaseModel):
    model_config = _example()
    merchant_id: str | None = Field(default=None, pattern=MERCHANT)


class ReconcileMerchantIn(BaseModel):
    model_config = _example()
    merchant_id: str | None = Field(default=None, pattern=MERCHANT)
    cut_off: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$",
                                validation_alias=AliasChoices("cut_off", "cutoff"))


class ReconcileOrderIn(BaseModel):
    model_config = _example(order_id="ORD-00047")
    merchant_id: str | None = Field(default=None, pattern=MERCHANT)
    order_id: str = Field(pattern=ORDER)


class ManualActionIn(BaseModel):
    action_type: Literal["REFUND", "LEDGER_FIX", "CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST",
                         "LINK_CORRECTION", "COLLECT_BALANCE", "CASH_SHORTAGE_REVIEW"]
    amount_vnd: int = Field(ge=0, le=10_000_000_000)
    text: str = Field(default="", max_length=2000)


class DraftIn(BaseModel):
    model_config = _example()
    action_type: str | None = Field(default=None, max_length=40)
    manual: ManualActionIn | None = None
    rule_text: str | None = Field(default=None, max_length=2000, description="Lưu đề xuất của rule cùng lời nhắn này, không gọi AI. Cần `action_type`.")
    simulate: str | None = None


class MessageIn(BaseModel):
    model_config = _example()
    text: str | None = Field(default=None, max_length=2000, description="Chữ người viết. Bỏ trống thì AI soạn mẫu.")
    simulate: str | None = None


class ApprovedTaskIn(BaseModel):
    """Việc được tạo khi đồng ý: tên, người làm, hạn và kênh gửi người duyệt đã chọn."""
    title: str = Field(default="", max_length=120)
    assignee: Literal["acc", "own"] | None = None
    due_date: date | None = None
    channel: str = Field(default="", max_length=80)


class DecisionIn(BaseModel):
    model_config = _example(approver_id="u-018-acct", decision="approve", comment="Đã xem chứng từ")
    approver_id: str = Field(max_length=40)
    decision: Literal["approve", "reject", "request_info"]
    comment: str = Field(default="", max_length=2000)
    text: str | None = Field(default=None, max_length=2000, description="Lời nhắn gửi đối tác đã được người duyệt sửa lại")
    task: ApprovedTaskIn | None = Field(default=None, description="Thông tin việc, lưu khi `decision` là `approve`")


class OutcomeIn(BaseModel):
    model_config = _example(kind="executed", external_ref="GHN-TICKET-001", note="Đã gửi hồ sơ cho hãng")
    kind: Literal["executed", "partner_reply", "write_off"]
    external_ref: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=1000)
    reply: Literal["accepted", "partly_accepted", "refused", "pending"] | None = None
    amount_vnd: int | None = Field(default=None, gt=0, le=10_000_000_000, description="Số tiền đã làm, bỏ trống là đủ số đã duyệt")
    remind_on: date | None = Field(default=None, description="Ngày nhắc lại")


class AIRunIn(BaseModel):
    model_config = _example(order_id="ORD-00047")
    order_id: str = Field(pattern=ORDER)
    action_id: str | None = None
    simulate: str | None = None


class QuestionIn(BaseModel):
    model_config = _example(question="Vì sao đơn này thiếu tiền?")
    question: str = Field(min_length=2, max_length=500)
    conversation_id: str | None = Field(default=None, pattern=r"^CNV-[0-9a-f]{10}$",
                                        description="Lấy từ câu trả lời trước để hỏi tiếp cùng cuộc trò chuyện.")


class ConsentIn(BaseModel):
    model_config = _example(purpose="RM_VIEW", days=180)
    merchant_id: str | None = Field(default=None, pattern=MERCHANT)
    purpose: Literal["FINANCING", "RM_VIEW"]
    scope: str = Field(default="Chỉ số doanh thu đã xác minh 90 ngày gần nhất", max_length=200)
    days: int = Field(default=180, ge=1, le=365)


class LeadIn(BaseModel):
    model_config = _example(stage="CONTACTED")
    stage: Literal["NEW", "CONTACTED", "INTERESTED", "PILOT", "ACTIVE", "DECLINED"]


class OfferIn(BaseModel):
    model_config = _example(product="MerchantQR", message="MerchantQR nhận cả chuyển khoản và thẻ.")
    product: str = Field(max_length=20)
    message: str = Field(min_length=10, max_length=120)


class OfferAnswerIn(BaseModel):
    model_config = _example(answer="INTERESTED")
    answer: Literal["INTERESTED", "DECLINED"]


class ChannelsIn(BaseModel):
    model_config = _example()
    merchant_id: str | None = Field(default=None, pattern=MERCHANT)


class FeeVersionIn(BaseModel):
    model_config = _example(base_contract_id="CTR-0203", percent_bps=160, effective_from="2026-11-01", source="PARTNER_NOTICE", dry_run=True)
    base_contract_id: str = Field(max_length=20, description="Hợp đồng gốc, lấy từ `GET /contracts`")
    percent_bps: int | None = Field(default=None, ge=0, le=3000, description="160 là 1,6%. Bỏ trống: giữ như hợp đồng gốc")
    fixed_fee_vnd: int | None = Field(default=None, ge=0, le=10_000_000)
    commission_bps: int | None = Field(default=None, ge=0, le=5000, description="Hoa hồng sàn")
    effective_from: date
    effective_to: date | None = None
    source: Literal["CONTRACT", "PARTNER_NOTICE", "MANUAL"]
    dry_run: bool = Field(default=False, description="Chỉ đếm số đơn bị ảnh hưởng, không lưu")


class ReasonIn(BaseModel):
    model_config = _example(reason="Nhập nhầm ngày")
    reason: str = Field(min_length=3, max_length=300)


class LinkIn(BaseModel):
    model_config = _example(order_id="ORD-00710")
    order_id: str = Field(pattern=ORDER)


class LockIn(BaseModel):
    model_config = _example(until="2026-09-30", dry_run=True)
    until: date = Field(description="Ngày cuối của kỳ cần khóa")
    dry_run: bool = Field(default=False, description="Chỉ xem số chốt, không khóa")


class RunIn(BaseModel):
    model_config = _example(date_from="2026-09-01", date_to="2026-12-02", scope="CHANGED", dry_run=True)
    date_from: date
    date_to: date
    scope: Literal["CHANGED", "ALL"] = Field(default="CHANGED", description="CHANGED: đơn chưa khớp và đơn có thay đổi")
    dry_run: bool = Field(default=False, description="Chỉ đếm số đơn, không ghi gì")


class ApprovalSettingIn(BaseModel):
    model_config = _example(single_approver_limit_vnd=300000)
    single_approver_limit_vnd: int = Field(ge=1, le=config.TWO_APPROVER_THRESHOLD_VND)
    second_approver_invite_id: str | None = Field(default=None, max_length=20)
    approval_order: Literal["any", "accountant_first"] | None = Field(default=None, description="Ai duyệt trước. Bỏ trống thì giữ nguyên")


class ChannelIn(BaseModel):
    model_config = _example(channel="LAZADA", data_source="marketplace")
    channel: Literal["WEB", "POS", "SHOPEE", "TIKTOK", "LAZADA", "FACEBOOK"]
    data_source: Literal["oms", "marketplace", "file"]


class InvitationIn(BaseModel):
    model_config = _example(name="Minh Anh", contact="minhanh@example.com", role="viewer")
    name: str = Field(min_length=2, max_length=60)
    contact: str = Field(max_length=80, pattern=r"^(\+?\d[\d ]{8,18}|[^@\s]+@[^@\s]+\.[^@\s]+)$")
    role: Literal["accountant", "approver2", "viewer"]


class TaskIn(BaseModel):
    model_config = _example(title="Gọi J&T hỏi lịch trả tiền", assignee="accountant", due_on="2026-12-05", order_id="ORD-00047")
    title: str = Field(min_length=3, max_length=120)
    assignee: Literal["owner", "accountant"]
    due_on: date
    order_id: str | None = Field(default=None, pattern=ORDER, description="Bỏ trống nếu việc không gắn với đơn nào")


class TaskMoveIn(BaseModel):
    model_config = _example(status="DONE")
    status: Literal["TODO", "WAITING", "DONE"]


class SourceIn(BaseModel):
    source_type: Literal["oms", "bank", "books", "gateway", "carrier", "marketplace"]
    mode: Literal["api", "file", "sample"]
    partner_names: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default=[], max_length=10, description="Một nguồn nối được nhiều đối tác, ví dụ hai hãng giao hàng")
    status: Literal["ACTIVE", "PAUSED", "DISCONNECTED"]


class SourcesIn(BaseModel):
    model_config = _example(sources=[dict(source_type="carrier", mode="api", partner_names=["GHN", "J&T"], status="ACTIVE")])
    sources: list[SourceIn] = Field(min_length=1, max_length=6)


SourceType = Annotated[Literal["oms", "bank", "books", "gateway", "carrier", "marketplace"],
                       PathParam(description="`oms` phần mềm bán hàng, `bank` sao kê, `books` sổ kế toán, `gateway` cổng và ví, "
                                             "`carrier` hãng giao, `marketplace` sàn")]


class UploadIn(BaseModel):
    model_config = _example(
        filename="sao-ke.csv", confirm=False,
        content_base64=base64.b64encode("Ngày giao dịch,Số tiền vào,Số tiền ra,Nội dung,Mã giao dịch\n"
                                        "01/12/2026,418.460,,JNT TRA COD ORD-00047,FT2633500047\n".encode()).decode())
    filename: str = Field(min_length=1, max_length=120)
    content_base64: str = Field(max_length=4_000_000, description="Nội dung file .csv hoặc .xlsx, tối đa khoảng 3 MB và 5.000 dòng")
    mapping: dict[str, str] | None = Field(default=None, description="Trường → tên cột trong file. Bỏ trống: tự ghép")
    fixes: dict[str, dict[str, str]] = Field(default={}, max_length=200, description="Sửa tay: số dòng → {trường: giá trị}")
    confirm: bool = Field(default=False, description="`false`: chỉ xem trước, không lưu. `true`: nhập, cần `Idempotency-Key`")


class ReviewIn(BaseModel):
    model_config = _example(subject_type="chat", subject_id="CHT-0123456789", amounts_ok=True, cause_ok=True, evidence_ok=True, action_ok=False,
                            note="Nên đòi J&T trước khi gọi khách")
    subject_type: Literal["chat", "draft"]
    subject_id: str = Field(max_length=40, description="`turn_id` của câu trả lời, hoặc `action_id` của bản nháp AI viết")
    amounts_ok: bool
    cause_ok: bool
    evidence_ok: bool
    action_ok: bool
    note: str = Field(default="", max_length=500)


class ReceiptIn(BaseModel):
    model_config = _example(order_id="ORD-00047", kind="bank_credit", amount_vnd=418460)
    order_id: str = Field(pattern=ORDER)
    kind: Literal["bank_credit", "refund", "journal"]
    amount_vnd: int = Field(gt=0, le=10_000_000_000)


Limit = Query(default=50, ge=1, le=200)
Cursor = Query(default=None, max_length=400)


# ------------------------------------------------------------------ hệ thống, đăng nhập
@r.get("/health", **doc(SESSION, "Kiểm tra máy chủ còn chạy", auth=False, validates=False))
async def health():
    return dict(status="ok")


@r.get("/auth/users", **doc(SESSION, "Danh sách tài khoản mẫu", auth=False, validates=False))
async def list_users():
    """Chỉ cho prototype: danh sách user mẫu để chọn vai trò khi đăng nhập giả lập (OAuth2/OIDC ở roadmap)."""
    return [dict(user_id=k, name=v["name"], role=v["role"], role_label=ROLE_LABELS[v["role"]],
                 merchant_id=v["merchant_id"]) for k, v in USERS.items()]


@r.post("/auth/login", **doc(SESSION, "Đăng nhập, lấy token", {401: "Tài khoản không tồn tại (`unknown_user`)"}, auth=False))
async def login(body: LoginIn):
    tok = gate().sessions.login(body.user_id)
    u = USERS[body.user_id]
    return dict(access_token=tok, token_type="Bearer", user_id=body.user_id, name=u["name"], role=u["role"],
                role_label=ROLE_LABELS[u["role"]], merchant_id=u["merchant_id"])


@r.get("/me", **doc(SESSION, "Tôi đang đăng nhập là ai", role=False, validates=False))
async def me(request: Request, _=Security(bearer_scheme)):
    uid = gate().sessions.resolve(_token(request))
    u = USERS[uid]
    return dict(user_id=uid, name=u["name"], role=u["role"], role_label=ROLE_LABELS[u["role"]], merchant_id=u["merchant_id"])


@r.get("/system", **doc(SESSION, "Cấu hình đang chạy: dữ liệu, rule, model AI", auth=False, validates=False))
async def system():
    c = C()
    return dict(api_version="v1", rule_version=config.RULE_VERSION, demo_mode=config.DEMO_MODE,
                data_dir=str(config.DATA_DIR.name),
                data_label="Fixture tự dựng (chưa phải dataset của đề)" if config.DATA_DIR.name == "fixture" else "Dataset",
                cutoff_date=cal.CUTOFF_DATE.isoformat(), currency="VND", timezone="+07:00",
                ingest=c.ingest_report,
                # False: mỗi máy chủ giữ trạng thái riêng, lượt gọi sau có thể không thấy việc vừa duyệt
                online_only=config.ONLINE_ONLY, case_orders=sorted(config.CASE_ORDERS),
                state_shared=hasattr(c.conn, "state") or not config.MULTI_SERVER,
                state_store="postgres" if hasattr(c.conn, "state") else "sqlite-fallback" if config.DATABASE_URL else "sqlite",
                ingest_issues=db.rows(c.conn, "SELECT code, source_table, COUNT(*) AS rows FROM ingest_issues "
                                               "GROUP BY code, source_table ORDER BY code, source_table"),
                llm=c.gateway.provider_info, fault_modes=FAULT_MODES,
                agents={k: dict(prompt_version=v.prompt_version, external_output=v.external_output,
                                allowed_fields={s: list(f) for s, f in v.allowed_fields.items()},
                                reads_free_text=v.allow_untrusted_text) for k, v in AGENTS.items()})


@r.get("/rm/merchants", **doc(SESSION, "Danh sách merchant cho RM ngân hàng", validates=False))
async def rm_merchants(request: Request, authorization=Depends(bearer)):
    uid = gate().sessions.resolve(_token(request))
    if USERS[uid]["role"] != "rm":
        u = USERS[uid]
        raise gate()._deny(403, "role_forbidden", "Chỉ RM dùng API này.",
                           Principal(user_id=uid, name=u["name"], role=u["role"], home_merchant=u["merchant_id"]), request)
    c = C()
    return [m | dict(shared=bool(consent_svc.active(c.conn, m["merchant_id"], "RM_VIEW")))
            for m in db.rows(c.conn, "SELECT merchant_id, trade_name, business_type FROM merchants ORDER BY merchant_id")]


def _no_fees(x):
    """Bỏ mọi trường về phí: shop đồng ý chia sẻ số tổng, không chia sẻ mức phí trong hợp đồng."""
    if isinstance(x, dict):
        return {k: _no_fees(v) for k, v in x.items() if "fee" not in k}
    return [_no_fees(v) for v in x] if isinstance(x, list) else x


@r.get("/rm/portfolio", **doc(CHANNEL, "Danh sách shop cho cán bộ VPBank", validates=False))
async def rm_portfolio(request: Request, authorization=Depends(bearer)):
    """Shop đã đồng ý (`RM_VIEW`) có số tổng và gợi ý dịch vụ; shop chưa đồng ý chỉ có tên. Số cộng chung chỉ gồm shop đã đồng ý."""
    uid = gate().sessions.resolve(_token(request))
    if USERS[uid]["role"] != "rm":
        u = USERS[uid]
        raise gate()._deny(403, "role_forbidden", "Chỉ cán bộ VPBank dùng API này.",
                           Principal(user_id=uid, name=u["name"], role=u["role"], home_merchant=u["merchant_id"]), request)
    return C().bank.portfolio()


@r.get("/rm/merchants/{merchant_id}", **doc(CHANNEL, "Hồ sơ một shop cho cán bộ VPBank"))
async def rm_merchant(merchant_id: Annotated[str, PathParam(pattern=MERCHANT)], request: Request, authorization=Depends(bearer)):
    """Cần consent `RM_VIEW`. Doanh thu để xét vốn chỉ có khi shop đồng ý riêng cho mục đích `FINANCING`."""
    p = gate().check(request, authorization, "bank_view", merchant_id)
    return C().bank.detail(p.merchant_id)


@r.put("/rm/merchants/{merchant_id}/leads/{product}", **doc(CHANNEL, "Cập nhật tiến độ tư vấn một dịch vụ", {
    404: "Dịch vụ không có trong gợi ý cho shop (`offer_unknown`)"}))
async def rm_move_lead(merchant_id: Annotated[str, PathParam(pattern=MERCHANT)], product: Annotated[str, PathParam(max_length=20)],
                       body: LeadIn, request: Request, authorization=Depends(bearer)):
    p = gate().check(request, authorization, "bank_view", merchant_id)
    return C().bank.move(p.merchant_id, p.actor, product, body.stage)


@r.post("/rm/merchants/{merchant_id}/offers", status_code=201, **doc(CHANNEL, "Gửi đề xuất dịch vụ tới chủ shop", {
    404: "Dịch vụ không có trong gợi ý cho shop (`offer_unknown`)",
    409: "Shop chưa trả lời đề xuất trước (`offer_pending`), mới từ chối (`offer_declined`), đủ số lần trong ngày (`offer_limit`), "
         "hoặc là shop mẫu (`sample_shop`)"}, idempotency=True))
async def rm_send_offer(merchant_id: Annotated[str, PathParam(pattern=MERCHANT)], body: OfferIn, request: Request, authorization=Depends(bearer)):
    """Cần consent `RM_VIEW`. Chủ shop thấy ở chuông thông báo."""
    p = gate().check(request, authorization, "bank_view", merchant_id)
    c = C()
    return await idempotent(request, c.conn, p.user_id, lambda: (201, c.offers.create(p.merchant_id, p.actor, body.product, body.message)))


@r.get("/offers", **doc(CHANNEL, "Đề xuất dịch vụ VPBank gửi cho shop"))
async def list_offers(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "offers", x_merchant=xm)
    return C().offers.inbox(p.merchant_id)


@r.post("/offers/read", **doc(CHANNEL, "Đánh dấu đã xem mọi đề xuất"))
async def read_offers(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "offers", x_merchant=xm)
    return C().offers.read(p.merchant_id)


@r.post("/offers/{offer_id}/answer", **doc(CHANNEL, "Chủ shop trả lời đề xuất", {
    404: "Không có đề xuất này (`not_found`)", 409: "Đã trả lời trước đó (`wrong_state`)"}, idempotency=True))
async def answer_offer(offer_id: Annotated[str, PathParam(max_length=20)], body: OfferAnswerIn, request: Request, authorization=Depends(bearer),
                       xm=Depends(x_merchant)):
    """Chỉ báo có quan tâm hay không, không đăng ký dịch vụ. Tiến độ tư vấn của cán bộ VPBank đổi theo."""
    p = gate().check(request, authorization, "offers", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id, lambda: (200, C().offers.answer(p.merchant_id, p.actor, offer_id, body.answer)))


# ------------------------------------------------------------------ sơ đồ 2: nạp dữ liệu, đối soát
SOURCES = ("sales_orders", "payments", "cod_shipments", "settlements", "settlement_lines", "bank_statement",
           "gl_journal", "refunds", "merchant_provider_contracts")


@r.post("/imports", **doc(IMPORT, "Kiểm nguồn dữ liệu của merchant"))
async def imports(body: ImportIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Kiểm bộ nguồn của merchant: số dòng mỗi file, dòng trùng đã bỏ, file còn thiếu.

    Prototype nạp dữ liệu từ DATA_DIR lúc khởi động (đã che PII, bỏ dòng trùng). Upload file thật ở roadmap.
    """
    p = gate().check(request, authorization, "view_orders", body.merchant_id, xm)
    scope = db.MerchantScope(C().conn, p.merchant_id)
    counts = {t: len(scope.table(t)) for t in SOURCES}
    issues = db.rows(C().conn, "SELECT code, source_table, COUNT(*) AS rows FROM ingest_issues WHERE merchant_id = ? "
                               "GROUP BY code, source_table ORDER BY code, source_table", (p.merchant_id,))
    return dict(merchant_id=p.merchant_id, source="DATA_DIR", tables=counts,
                missing_sources=[t for t, n in counts.items() if n == 0 and t != "refunds"],
                duplicates_removed=sum(i["rows"] for i in issues if i["code"] == "duplicate_source_row"),
                issues=issues)


@r.get("/sources", **doc(IMPORT, "Các nguồn dữ liệu: cách lấy, đối tác, lần đồng bộ và lần nhập file gần nhất"))
async def list_sources(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return dict(data=C().imports.sources(p.merchant_id))


@r.post("/sources/{source_type}/uploads", **doc(IMPORT, "Tải file lên: xem trước, rồi xác nhận nhập", {
    409: "Không có dòng mới (`nothing_to_import`)",
    422: "Không đọc được file (`file_unreadable`), ghép cột sai (`mapping_invalid`, `mapping_incomplete`), sai định dạng (`invalid_input`)"}, idempotency=True))
async def upload_file(source_type: SourceType, body: UploadIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Gửi lần đầu với `confirm: false` (trả 200): xem cột đã ghép, dòng mới, dòng trùng, dòng lỗi và đơn nào sẽ đổi kết quả; chưa lưu gì.
    Gửi lại cùng file với `confirm: true` (trả 201) để nhập. Giao dịch đã có thì bỏ qua. Sao kê ngân hàng nhập xong được đối soát lại ngay."""
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    try:
        raw = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise ProblemError(422, "file_unreadable", "Nội dung file gửi lên không phải base64.")
    c, args = C(), (body.filename, raw, body.mapping, body.fixes)
    if not body.confirm:
        return JSONResponse(c.imports.preview(p.merchant_id, source_type, *args))
    return await idempotent(request, c.conn, p.user_id, lambda: (201, c.imports.confirm(p.merchant_id, source_type, p.actor, *args)))


@r.post("/sources/{source_type}/sync", **doc(IMPORT, "Đồng bộ một nguồn đã kết nối API", {
    409: "Chưa kết nối hoặc đang tạm dừng (`source_not_connected`)"}))
async def sync_source(source_type: SourceType, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Chỉ lấy thay đổi từ lần đồng bộ thành công gần nhất (`since`). Bản demo mô phỏng kết nối nên `simulated` là `true` và không có dòng mới."""
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    return C().imports.sync(p.merchant_id, source_type, p.actor)


@r.post("/reconcile/merchant", **doc(IMPORT, "Đối soát cả merchant", {400: NEED_MERCHANT}))
async def reconcile_merchant(body: ReconcileMerchantIn, request: Request, authorization=Depends(bearer),
                             xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_aggregate", body.merchant_id, xm)
    c = C()
    a = repo.analysis(c.conn, p.merchant_id)
    findings = None
    if body.cut_off:
        try:
            cutoff = date.fromisoformat(body.cut_off)
        except ValueError:
            raise ProblemError(422, "invalid_input", "cut_off không phải ngày hợp lệ.", fields=["body.cut_off"])
        if cutoff != cal.CUTOFF_DATE:
            # Tính lại theo ngày chốt khác: hàm thuần, chỉ đọc, KHÔNG ghi finding/hành động/audit.
            a, findings = c.fees.analysis_at(p.merchant_id, cutoff)
            a |= dict(what_if=True)
    if p.role == "rm":  # chỉ số tổng hợp, không có mức phí theo hợp đồng
        return _no_fees(dict(merchant=a["merchant"], summary={k: v for k, v in a["summary"].items() if k != "non_revenue"},
                    channels=a["channels"], cutoff_date=a["cutoff_date"],
                    currency="VND", queue=None, view="aggregate"))
    scope = _approver2_scope(c.conn, p)
    fs = [f for f in (findings if findings is not None else repo.findings(c.conn, p.merchant_id)) if scope is None or f["order_id"] in scope]
    queue = sort_queue(fs)
    acts = [x for x in repo.actions(c.conn, p.merchant_id) if scope is None or x["order_id"] in scope]
    counts: dict[str, int] = {}
    for f in fs:
        counts[finding_status(f)] = counts.get(finding_status(f), 0) + 1
    if scope is not None:  # người duyệt thay không được xem số của cả shop
        a = {k: v for k, v in a.items() if k in ("merchant", "cutoff_date", "rule_version", "what_if")} | dict(
            summary=merchant_summary(fs, [], []))
    return a | dict(currency="VND", queue=[_light(f) for f in queue], status_counts=counts,
                    view="full" if scope is None else "second_approval",
                    pending_actions=sum(1 for x in acts if x["status"] in PENDING_APPROVAL))


def _approver2_scope(conn, p) -> set[str] | None:
    """RBAC 9.4: người duyệt cấp 2 chỉ xem các ca có hành động cần 2 người duyệt. None = không giới hạn."""
    if p.role != "approver2":
        return None
    return {a["order_id"] for a in repo.actions(conn, p.merchant_id) if a["required_approvals"] >= 2}


def _check_order_access(c, p, request: Request, order_or_finding_id: str) -> dict:
    """Tra finding trong merchant của phiên. Đơn của merchant khác → 403 cross_merchant + audit."""
    f = repo.finding(c.conn, p.merchant_id, order_or_finding_id)
    if not f:
        owner = repo.finding_owner(c.conn, order_or_finding_id)
        if owner and owner != p.merchant_id:
            raise gate()._deny(403, "cross_merchant", "Không được truy cập dữ liệu của merchant khác.", p, request, owner)
        raise ProblemError(404, "not_found", f"Không có đơn {order_or_finding_id}.")
    scope = _approver2_scope(c.conn, p)
    if scope is not None and f["order_id"] not in scope:
        raise gate()._deny(403, "role_forbidden", "Người duyệt cấp 2 chỉ xem các ca cần duyệt 2 cấp.", p, request,
                           p.merchant_id)
    return f


def _check_action_access(c, p, request: Request, action_id: str) -> None:
    owner = repo.action_owner(c.conn, action_id)
    if owner and owner != p.merchant_id:
        raise gate()._deny(403, "cross_merchant", "Không được thao tác hành động của merchant khác.", p, request, owner)
    a = repo.action(c.conn, p.merchant_id, action_id)
    scope = _approver2_scope(c.conn, p)
    if a and scope is not None and a["order_id"] not in scope:
        raise gate()._deny(403, "role_forbidden", "Người duyệt cấp 2 chỉ xem các ca cần duyệt 2 cấp.", p, request,
                           p.merchant_id)


LIGHT_KEYS = ("finding_id", "order_id", "channel", "method", "provider", "order_time", "gmv_vnd", "contractual_net_vnd",
              "expected_payout_date", "grace_end_date", "received_vnd", "open_exposure_vnd", "in_transit_vnd",
              "root_cause_code", "category", "priority", "money_state", "is_exception", "needs_ai", "days_overdue",
              "owner")


def _light(f: dict) -> dict:
    return {k: f.get(k) for k in LIGHT_KEYS} | dict(status=finding_status(f), currency="VND")


def _full(f: dict, limit: int | None = None, fees: dict | None = None) -> dict:
    b = f["net_breakdown"] or {}
    paid = (fee_checks(source_data(C().conn, f["merchant_id"])) if fees is None else fees).get(f["order_id"]) or dict(deducted_vnd=None, booked_vnd=0)
    return f | dict(status=finding_status(f), currency="VND", recommended_actions=C().approvals.recommendations(f, limit),
                    fee_check=dict(contract_vnd=b.get("processing_fee", 0) + b.get("commission", 0)) | paid if b else None)


@r.post("/reconcile/order", **doc(IMPORT, "Đối soát một đơn, kèm chứng từ", {404: NOT_FOUND}))
async def reconcile_order(body: ReconcileOrderIn, request: Request, authorization=Depends(bearer),
                          xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_orders", body.merchant_id, xm)
    c = C()
    f = _check_order_access(c, p, request, body.order_id)
    scope, data = db.MerchantScope(c.conn, p.merchant_id), source_data(c.conn, p.merchant_id)
    refs = set(f["evidence_refs"])
    order_ids = {f["order_id"]} | {x for m in f["extra"].get("mapping", []) for x in m[1:]}
    records = {
        "sales_orders": [_mask(o) for o in scope.table("sales_orders") if o["order_id"] in order_ids],
        "payments": [x for x in scope.table("payments") if x["payment_id"] in refs],
        "cod_shipments": [x for x in scope.table("cod_shipments") if x["shipment_id"] in refs],
        "settlement_lines": [x for x in data["settlement_lines"] if x["line_id"] in refs],
        "settlements": [x for x in data["settlements"] if x["settlement_id"] in refs],
        "bank_statement": [_mask_account(x) for x in data["bank_statement"] if x["bank_line_id"] in refs],
        "gl_journal": [x for x in scope.table("gl_journal") if x["journal_id"] in refs],
        "merchant_provider_contracts": [x for x in effective_contracts(c.conn, p.merchant_id, f)[0]
                                        if x["contract_id"] in refs and x.get("fee_version_id") == f.get("fee_version_id")],
        "ops_tickets": [x for x in scope.table("ops_tickets") if x["ticket_id"] in refs],
    }
    acts = [c.approvals.view(a, p.actor) for a in repo.actions(c.conn, p.merchant_id, f["order_id"])]
    subjects = [f["finding_id"]] + [a["action_id"] for a in acts]
    trail = [e for e in audit.events(c.conn, p.merchant_id, limit=500) if e["subject_id"] in subjects]
    return dict(finding=_full(f), actions=acts, records=records,
                ai_runs=repo.ai_runs(c.conn, p.merchant_id, f["order_id"]), audit=trail)


def _mask(o: dict) -> dict:
    return {k: ("Đã che" if k.startswith("buyer_") else v) for k, v in o.items()}


def _mask_account(b: dict) -> dict:
    """Tài khoản đối ứng của chuyển khoản có thể là tài khoản người mua: UI chỉ hiện 4 ký tự cuối."""
    acc = b.get("counterparty_account") or ""
    return b | {"counterparty_account": ("••••" + acc[-4:]) if acc else acc}


# ------------------------------------------------------------------ sơ đồ 3: xem ca, lập đề xuất
def _filter(rows: list[dict], channel: str | None, provider: str | None, date_from: date | None, date_to: date | None) -> list[dict]:
    lo, hi = str(date_from or ""), str(date_to or "9999")
    return [f for f in rows if (not channel or f["channel"] == channel) and (not provider or f["provider"] == provider)
            and lo <= f["order_time"][:10] <= hi]


ChannelQ = Query(default=None, max_length=20, description="`WEB`, `SHOPEE`, `TIKTOK`")
ProviderQ = Query(default=None, max_length=20, description="Mã đối tác: `MOMO`, `JNT`…")
FromQ = Query(default=None, description="Ngày đặt hàng từ")
ToQ = Query(default=None, description="Ngày đặt hàng đến hết")


@r.get("/overview", **doc(CASE, "Tổng quan: tỷ lệ khớp, tiền đã về, đang về, còn thiếu, theo kênh và đối tác", {400: NEED_MERCHANT}))
async def get_overview(request: Request, channel: str | None = ChannelQ, provider: str | None = ProviderQ, date_from: date | None = FromQ,
                       date_to: date | None = ToQ, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_aggregate", x_merchant=xm)
    if p.role == "rm" and any((channel, provider, date_from, date_to)):  # lọc hẹp dần là ra số của từng đơn
        raise ProblemError(403, "aggregate_only", "Chuyên viên ngân hàng chỉ xem số tổng của cả shop, không lọc.")
    scope = _approver2_scope(C().conn, p)
    rows = [f for f in repo.findings(C().conn, p.merchant_id) if scope is None or f["order_id"] in scope]
    out = dict(merchant_id=p.merchant_id, currency="VND", cutoff_date=cal.CUTOFF_DATE.isoformat(), online_only=config.ONLINE_ONLY) \
        | overview(C().approvals.settled(p.merchant_id, _filter(rows, channel, provider, date_from, date_to)),
                   C().approvals.handled_orders(p.merchant_id, rows))
    return _no_fees(out) if p.role == "rm" else out


@r.get("/findings", **doc(CASE, "Danh sách ca", {400: BAD_CURSOR}))
async def list_findings(request: Request, status: str | None = Query(default=None, max_length=20),
                        priority: str | None = Query(default=None, max_length=4), limit: int = Limit,
                        cursor: str | None = Cursor, detail: bool = Query(default=False), channel: str | None = ChannelQ,
                        provider: str | None = ProviderQ, date_from: date | None = FromQ, date_to: date | None = ToQ,
                        authorization=Depends(bearer), xm=Depends(x_merchant)):
    """detail=true trả đủ trường như GET /findings/{id} (cách tính, chứng từ, hành động đề xuất) để UI dựng danh sách một lần."""
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    scope = _approver2_scope(C().conn, p)
    limit_vnd = repo.approval_limit(C().conn, p.merchant_id) if detail else None
    fees = fee_checks(source_data(C().conn, p.merchant_id)) if detail else {}
    rows = [_full(f, limit_vnd, fees) if detail else _light(f) for f in _filter(
        repo.findings(C().conn, p.merchant_id), channel, provider, date_from, date_to) if scope is None or f["order_id"] in scope]
    rows = [x for x in rows if (not status or x["status"] == status) and (not priority or x["priority"] == priority)]
    return paginate(rows, lambda x: (PRIORITY_ORDER.get(x["priority"] or "", 9), x["order_id"]), limit, cursor)


@r.get("/findings/{finding_id}", **doc(CASE, "Chi tiết một ca", {404: NOT_FOUND}))
async def get_finding(finding_id: FindingId, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    return _full(_check_order_access(C(), p, request, finding_id))


@r.post("/findings/{finding_id}/draft", status_code=201, **doc(CASE, "Lập đề xuất xử lý (AI viết hoặc tự viết)", {
    404: NOT_FOUND, 409: "Không lập được: `no_action_needed`, `duplicate_action`, `no_recommendation`",
    422: "Sai định dạng (`invalid_input`), AI trượt kiểm tra (`ai_draft_unavailable`), hoàn quá số khách đã trả (`refund_over_limit`), dùng lại khóa (`idempotency_key_reused`)",
    429: RATE_LIMITED, 503: "Không gọi được model (`ai_draft_unavailable`)"}, idempotency=True))
async def draft(finding_id: FindingId, body: DraftIn, request: Request, authorization=Depends(bearer),
                xm=Depends(x_merchant)):
    """AI viết bản nháp cho hành động rule đề xuất; hoặc lưu nguyên đề xuất của rule (`rule_text`), hoặc hành động người tự
    viết (`manual`). Lưu PROPOSED."""
    by_ai = body.manual is None and body.rule_text is None
    p = gate().check(request, authorization, "run_ai" if by_ai else "act", x_merchant=xm)
    if body.simulate and (not config.DEMO_MODE or body.simulate not in FAULT_MODES):
        raise ProblemError(422, "bad_request", "Chế độ mô phỏng không hợp lệ.")
    c = C()
    f = _check_order_access(c, p, request, finding_id)

    async def run():
        res = await adrive(c.approvals.draft_steps(
            p.merchant_id, f["finding_id"], p.actor, action_type=body.action_type, rule_text=body.rule_text,
            manual=body.manual.model_dump() if body.manual else None, simulate=body.simulate))
        if res["action"] is None:
            run_ = res["ai_run"]
            blocked = run_["status"] == "BLOCKED"
            raise ProblemError(503 if blocked and run_.get("blocked_reason") == "llm_unavailable" else 422,
                               "ai_draft_unavailable", res["message"], ai_run_id=run_["run_id"],
                               ai_status=run_["status"], finding_status=res["finding_status"])
        return 201, dict(action=c.approvals.view(res["action"], p.actor), ai_run=res["ai_run"],
                         finding_status=res["finding_status"])

    return await idempotent(request, c.conn, p.user_id, run)


# ------------------------------------------------------------------ sơ đồ 4, 5: duyệt, kết quả
@r.get("/actions", **doc(APPROVAL, "Danh sách đề xuất", {400: BAD_CURSOR}))
async def list_actions(request: Request, status: str | None = Query(default=None, max_length=24),
                       limit: int = Limit, cursor: str | None = Cursor, authorization=Depends(bearer),
                       xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_actions", x_merchant=xm)
    scope = _approver2_scope(C().conn, p)
    order = C().approvals.order(p.merchant_id)
    acts = [C().approvals.view(a, p.actor, order) for a in repo.actions(C().conn, p.merchant_id)
            if (scope is None or a["order_id"] in scope) and (not status or a["status"] == status)]
    return paginate(acts, lambda a: (PRIORITY_ORDER.get(a["priority"] or "", 9), a["action_id"]), limit, cursor)


@r.get("/actions/{action_id}", **doc(APPROVAL, "Chi tiết một đề xuất", {404: NOT_FOUND}))
async def get_action(action_id: ActionId, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_actions", x_merchant=xm)
    c = C()
    _check_action_access(c, p, request, action_id)
    return c.approvals.view(c.approvals.get(p.merchant_id, action_id), p.actor)


@r.post("/actions/{action_id}/approve", **doc(APPROVAL, "Duyệt, từ chối hoặc yêu cầu bổ sung", {
    403: "Không được duyệt: `role_forbidden`, `accountant_first`, `self_approval`, `approver_mismatch`, `agent_cannot_approve`, `cross_merchant`",
    404: NOT_FOUND, 409: "Đề xuất không ở trạng thái chờ duyệt (`wrong_state`)",
    422: "Sai định dạng (`invalid_input`), thiếu lý do (`reason_required`), dùng lại khóa (`idempotency_key_reused`)"},
    idempotency=True))
async def approve(action_id: ActionId, body: DecisionIn, request: Request, authorization=Depends(bearer),
                  xm=Depends(x_merchant)):
    """Một lượt quyết định của một người duyệt: approve, reject hoặc request_info. Gọi một lần cho mỗi người."""
    p = gate().check(request, authorization, "act", x_merchant=xm)
    c = C()
    _check_action_access(c, p, request, action_id)
    if body.approver_id != p.user_id:
        raise gate()._deny(403, "approver_mismatch", "approver_id phải là người đang đăng nhập.", p, request, p.merchant_id)
    return await idempotent(request, c.conn, p.user_id,
                            lambda: (200, c.approvals.decide(p.merchant_id, action_id, p.actor, body.decision,
                                                             body.comment, body.text,
                                                             body.task and body.task.model_dump(mode="json"))))


@r.post("/actions/{action_id}/message", **doc(APPROVAL, "Soạn hoặc lưu tin nhắn của một việc", {
    404: NOT_FOUND, 409: "Việc chưa được tạo xong hoặc đã làm rồi (`wrong_state`), loại việc không cần AI soạn tin (`no_message`)",
    422: "Sai định dạng (`invalid_input`), tin còn mã nội bộ (`internal_code_in_message`), AI trượt kiểm tra (`ai_draft_unavailable`), dùng lại khóa (`idempotency_key_reused`)",
    429: RATE_LIMITED, 503: "Không gọi được model (`ai_draft_unavailable`)"}, idempotency=True))
async def message(action_id: ActionId, body: MessageIn, request: Request, authorization=Depends(bearer),
                  xm=Depends(x_merchant)):
    """Bước riêng sau khi việc đã tạo: bỏ trống `text` thì AI soạn mẫu gửi đối tác; có `text` thì chỉ lưu, không gọi AI."""
    p = gate().check(request, authorization, "run_ai" if body.text is None else "act", x_merchant=xm)
    if body.simulate and (not config.DEMO_MODE or body.simulate not in FAULT_MODES):
        raise ProblemError(422, "bad_request", "Chế độ mô phỏng không hợp lệ.")
    c = C()
    _check_action_access(c, p, request, action_id)

    async def run():
        res = await adrive(c.approvals.message_steps(p.merchant_id, action_id, p.actor, text=body.text, simulate=body.simulate))
        if res["action"] is None:
            run_ = res["ai_run"]
            down = run_["status"] == "BLOCKED" and run_.get("blocked_reason") == "llm_unavailable"
            raise ProblemError(503 if down else 422, "ai_draft_unavailable", res["message"],
                               ai_run_id=run_["run_id"], ai_status=run_["status"])
        return 200, c.approvals.view(res["action"], p.actor)

    return await idempotent(request, c.conn, p.user_id, run)


@r.post("/actions/{action_id}/outcome", **doc(APPROVAL, "Ghi kết quả đã làm ngoài app", {
    404: NOT_FOUND, 409: "Sai trạng thái hoặc trùng (`wrong_state`, `nothing_to_write_off`, `duplicate_action`)",
    422: "Sai định dạng (`invalid_input`), thiếu mã tham chiếu hoặc lý do (`reference_required`, `reason_required`), "
         "dùng lại khóa (`idempotency_key_reused`)"}, idempotency=True))
async def outcome(action_id: ActionId, body: OutcomeIn, request: Request, authorization=Depends(bearer),
                  xm=Depends(x_merchant)):
    """Ghi việc đã làm ngoài app (mã tham chiếu), phản hồi của đối tác, hoặc đề xuất xóa nợ phần không thu được."""
    p = gate().check(request, authorization, "act", x_merchant=xm)
    c = C()
    _check_action_access(c, p, request, action_id)
    return await idempotent(request, c.conn, p.user_id,
                            lambda: (200, c.approvals.outcome(p.merchant_id, action_id, p.actor, body.kind,
                                                              note=body.note, external_ref=body.external_ref,
                                                              reply=body.reply, amount_vnd=body.amount_vnd,
                                                              remind_on=body.remind_on and body.remind_on.isoformat())))


# ------------------------------------------------------------------ AI (giải thích riêng, không tạo hành động)
@r.post("/ai/{agent}/run", **doc(AI, "Chạy một agent cho một đơn", {404: NOT_FOUND, 429: RATE_LIMITED}))
async def run_agent(agent: Literal["investigator", "advisor"], body: AIRunIn, request: Request,
                    authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "run_ai", x_merchant=xm)
    if body.simulate and (not config.DEMO_MODE or body.simulate not in FAULT_MODES):
        raise ProblemError(422, "bad_request", "Chế độ mô phỏng không hợp lệ.")
    c = C()
    _check_order_access(c, p, request, body.order_id)
    if body.action_id:
        _check_action_access(c, p, request, body.action_id)
    return await adrive(c.runner.steps(agent, p.merchant_id, body.order_id, p.user_id, action_id=body.action_id,
                                       simulate=body.simulate))


@r.post("/findings/{finding_id}/analysis", **doc(AI, "AI xem giúp một đơn có chứng từ mâu thuẫn", {
    404: NOT_FOUND, 409: "Chứng từ của đơn không mâu thuẫn (`no_analysis_needed`)", 429: RATE_LIMITED}))
async def analyze_order(finding_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Investigator điều tra, Advisor tóm tắt cho chủ shop. Chỉ trả lời của Advisor; không tạo hành động, không đổi số liệu.
    Đơn đã có lời nhắn và số liệu chưa đổi thì trả lại lời nhắn đó, không gọi AI."""
    p = gate().check(request, authorization, "run_ai", x_merchant=xm)
    c = C()
    f = _check_order_access(c, p, request, finding_id)
    if not f.get("needs_ai"):
        raise ProblemError(409, "no_analysis_needed", "Chứng từ của đơn này không mâu thuẫn, không cần AI xem.")
    recs = c.approvals.recommendations(f)
    return await adrive(c.runner.analyze_steps(p.merchant_id, f["order_id"], p.user_id, action=recs[0] if recs else None))


@r.get("/findings/{finding_id}/analysis", **doc(AI, "Lời nhắn AI đã lưu của một đơn", {404: NOT_FOUND}))
async def saved_analysis(finding_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Không gọi AI. Chưa có, hoặc số liệu của đơn đã đổi từ lúc viết, thì `note` là null."""
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    c = C()
    f = _check_order_access(c, p, request, finding_id)
    recs = c.approvals.recommendations(f)
    old = c.runner.saved_analysis(p.merchant_id, f["order_id"], action=recs[0] if recs else None) if f.get("needs_ai") else None
    return old or dict(order_id=f["order_id"], status="NONE", note=None)


# ------------------------------------------------------------------ hỏi đáp (chỉ đọc)
@app.exception_handler(chat_svc.ChatError)
async def _chat_error(request: Request, e: chat_svc.ChatError):
    return problem(request, e.status, e.code, e.message, e.headers, **e.ext)


@r.get("/questions", **doc(AI, "Lượt hỏi còn lại và dữ liệu chatbot được đọc"))
async def chat_info(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    return dict(usage=chat_svc.usage(C().conn, p.user_id),
                reads=[dict(key=s.key, label=s.label, includes=s.includes) for s in chat_sources.enabled(p.role)])


@r.post("/questions", **doc(AI, "Hỏi về tiền và đơn của cả shop", {429: CHAT_LIMITED, 503: CHAT_DOWN}))
async def ask_shop(body: QuestionIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Gửi `Accept: text/event-stream` để nhận câu trả lời dần: `status` {label}, `text` {text: toàn bộ chữ tới lúc này},
    rồi `done` (như bản JSON) hoặc `error` {status, code, detail}."""
    p = gate().check(request, authorization, "run_ai", x_merchant=xm)
    c = C()
    return await sse.answer(request, lambda emit: c.chat.ask(
        p, body.question, conversation_id=body.conversation_id, order_scope=_approver2_scope(c.conn, p), emit=emit))


@r.post("/findings/{finding_id}/questions", **doc(AI, "Hỏi về một đơn", {404: NOT_FOUND, 429: CHAT_LIMITED, 503: CHAT_DOWN}))
async def ask_order(finding_id: str, body: QuestionIn, request: Request, authorization=Depends(bearer),
                    xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "run_ai", x_merchant=xm)
    c = C()
    f = _check_order_access(c, p, request, finding_id)
    return await sse.answer(request, lambda emit: c.chat.ask(
        p, body.question, order_id=f["order_id"], conversation_id=body.conversation_id,
        order_scope=_approver2_scope(c.conn, p), emit=emit))


@r.post("/ai/reviews", **doc(AI, "Chấm một câu trả lời hoặc bản nháp của AI", {404: "Không có câu trả lời hoặc bản nháp này (`not_found`)"}))
async def review_ai(body: ReviewIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Bốn câu hỏi có/không cho kế toán. Chấm lại thì thay lần chấm trước của chính người đó."""
    p = gate().check(request, authorization, "review_ai", x_merchant=xm)
    return C().reviews.save(p.merchant_id, p.actor, body.subject_type, body.subject_id, body.model_dump(), body.note)


@r.get("/ai/reviews", **doc(AI, "Bốn câu hỏi chấm AI và tỷ lệ đạt"))
async def ai_review_summary(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "review_ai", x_merchant=xm)
    return C().reviews.summary(p.merchant_id)


# ------------------------------------------------------------------ sơ đồ 6: kênh, consent
def _consent_view(x: dict) -> dict:
    """Trạng thái kiểu Open Banking: AUTHORISED / REVOKED / EXPIRED."""
    st = "REVOKED" if x.get("revoked_at") else ("AUTHORISED" if consent_svc.is_active(x) else "EXPIRED")
    return x | dict(status=st, active=st == "AUTHORISED")


@r.get("/consent", **doc(CHANNEL, "Các lần đồng ý chia sẻ dữ liệu"))
async def list_consent(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "consent", x_merchant=xm)
    return [_consent_view(x) for x in repo.consents(C().conn, p.merchant_id)]


@r.post("/consent", status_code=201, **doc(CHANNEL, "Đồng ý chia sẻ dữ liệu", idempotency=True))
async def grant_consent(body: ConsentIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "consent", body.merchant_id, xm)
    c = C()
    return await idempotent(request, c.conn, p.user_id, lambda: (201, _consent_view(
        consent_svc.grant(c.conn, c.bus, p.merchant_id, body.purpose, body.scope, p.actor, body.days))))


@r.post("/consent/{consent_id}/revoke", **doc(CHANNEL, "Thu hồi đồng ý", {404: NOT_FOUND, 409: "Đã thu hồi trước đó (`wrong_state`)"}))
async def revoke_consent(consent_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "consent", x_merchant=xm)
    c = C()
    return _consent_view(consent_svc.revoke(c.conn, c.bus, p.merchant_id, consent_id, p.actor))


@r.get("/financing/verified-revenue", **doc(CHANNEL, "Doanh thu đã xác minh để xét vốn", {
    400: NEED_MERCHANT, 409: "Chưa có consent `FINANCING` (`consent_missing`)"}))
async def verified_revenue(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Dùng doanh thu đã xác minh cho tài trợ vốn: bắt buộc consent FINANCING (roadmap, không thuộc MVP)."""
    p = gate().check(request, authorization, "financing", x_merchant=xm)
    c = C()
    cs = consent_svc.require(c.conn, p.merchant_id, "FINANCING")
    s = repo.analysis(c.conn, p.merchant_id)["summary"]
    ok = sum(f["received_vnd"] for f in repo.findings(c.conn, p.merchant_id) if finding_status(f) == "MATCHED")  # đơn lệch chưa gọi là đã xác minh
    return dict(merchant_id=p.merchant_id, consent_id=cs["consent_id"], currency="VND",
                verified_received_vnd=ok, in_transit_vnd=s["in_transit_vnd"],
                open_shortage_vnd=s["shortage_vnd"], note="Chỉ số tổng hợp; không có dữ liệu người mua.")


@r.post("/channels/recommend", **doc(CHANNEL, "Gợi ý giữ, bỏ hay thêm kênh thu tiền", {400: NEED_MERCHANT}))
async def channels(body: ChannelsIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "channels", body.merchant_id, xm)
    return repo.analysis(C().conn, p.merchant_id)["recommendation"]


# ------------------------------------------------------------------ biểu phí, đối soát lại
@r.get("/contracts", **doc(SETTINGS, "Biểu phí đối tác và lịch sử thay đổi"))
async def list_contracts(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return dict(data=C().fees.schedule(p.merchant_id))


@r.post("/contracts", status_code=201, **doc(SETTINGS, "Nhập mức phí mới", {
    404: "Không có hợp đồng này (`not_found`)",
    409: "Trùng kỳ với mức phí đang có (`fee_period_overlap`, kèm `conflicts_with`)"}, idempotency=True))
async def add_fee(body: FeeVersionIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Chủ shop nhập thì dùng được ngay ở lần đối soát sau; kế toán nhập thì chờ chủ shop xác nhận. Đơn cũ chỉ đổi khi đối soát lại.
    `dry_run: true` trả 200 cùng số đơn bị ảnh hưởng, không lưu."""
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    data, c = body.model_dump(mode="json", exclude={"dry_run"}), C()
    if body.dry_run:
        return JSONResponse(c.fees.add(p.merchant_id, p.actor, data, dry_run=True))
    return await idempotent(request, c.conn, p.user_id, lambda: (201, c.fees.add(p.merchant_id, p.actor, data)))


@r.post("/contracts/confirm", **doc(SETTINGS, "Chủ shop xác nhận biểu phí", idempotency=True))
async def confirm_fees(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "edit_settings", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id, lambda: (200, C().fees.confirm(p.merchant_id, p.actor)))


@r.post("/contracts/versions/{version_id}/void", **doc(SETTINGS, "Hủy một mức phí nhập sai", {
    404: "Không có mức phí này (`not_found`)", 409: "Đã hủy rồi (`wrong_state`)"}, idempotency=True))
async def void_fee(version_id: str, body: ReasonIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Mức phí vẫn nằm trong lịch sử. Kết quả đổi lại ở lần đối soát sau."""
    p = gate().check(request, authorization, "edit_settings", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id,
                            lambda: (200, C().fees.void(p.merchant_id, version_id, p.actor, redact(body.reason))))


@r.post("/runs", status_code=201, **doc(SETTINGS, "Đối soát lại", {409: "Không có đơn cần chạy (`nothing_to_run`)"}, idempotency=True))
async def start_run(body: RunIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Tính lại các đơn trong khoảng ngày (tối đa 100 ngày) với biểu phí đã xác nhận. Một shop chạy chưa tới một giây nên trả kết quả
    ngay, `status` luôn là `DONE`. `dry_run: true` trả 200, không ghi gì."""
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    args = (p.merchant_id, p.actor, body.date_from.isoformat(), body.date_to.isoformat(), body.scope)
    if body.dry_run:
        return JSONResponse(C().fees.run(*args, dry_run=True))
    return await idempotent(request, C().conn, p.user_id, lambda: (201, C().fees.run(*args)))


@r.get("/runs", **doc(SETTINGS, "Các lần đối soát lại", {400: BAD_CURSOR}))
async def list_runs(request: Request, limit: int = Limit, cursor: str | None = Cursor, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return paginate(C().fees.runs(p.merchant_id), lambda x: (-x["run_no"],), limit, cursor)


@r.get("/runs/{run_id}", **doc(SETTINGS, "Một lần đối soát lại: đơn nào đổi, trước và sau", {404: "Không có lần chạy này (`not_found`)"}))
async def get_run(run_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return C().fees.run_detail(p.merchant_id, run_id)


# ------------------------------------------------------------------ tiền về chưa rõ đơn, khóa kỳ
@r.get("/credits", **doc(SETTINGS, "Tiền về chưa rõ của đơn nào, kèm đơn đang thiếu đúng số tiền đó"))
async def list_credits(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Chỉ gợi ý theo số tiền, không tự gắn. `unknown`: khoản chưa rõ đơn; `linked`: khoản người dùng đã gắn."""
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return C().credits.view(p.merchant_id)


@r.post("/credits/{line_id}/link", **doc(SETTINGS, "Gắn khoản tiền vào một đơn", {
    404: "Không có khoản tiền này (`not_found`)", 409: "Đã gắn (`already_linked`), đơn không thiếu đúng số tiền (`amount_mismatch`), "
    "kỳ đã khóa (`period_locked`)"}, idempotency=True))
async def link_credit(line_id: str, body: LinkIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id, lambda: (200, C().credits.link(p.merchant_id, p.actor, line_id, body.order_id)))


@r.post("/credits/{line_id}/unlink", **doc(SETTINGS, "Gỡ khoản tiền gắn nhầm", {
    404: "Không có khoản tiền này (`not_found`)", 409: "Đơn đã có việc xử lý (`link_in_use`), không phải do người dùng gắn (`wrong_state`), "
    "kỳ đã khóa (`period_locked`)"}, idempotency=True))
async def unlink_credit(line_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id, lambda: (200, C().credits.unlink(p.merchant_id, p.actor, line_id)))


@r.get("/period", **doc(SETTINGS, "Kỳ đối soát đã khóa đến ngày nào"))
async def get_period(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return C().period.view(p.merchant_id)


@r.post("/period/lock", **doc(SETTINGS, "Khóa kỳ đối soát", {
    409: "Kỳ đã khóa (`period_locked`), còn mức phí chờ xác nhận (`fee_waiting`), còn đơn cần đối soát lại (`rerun_needed`)"}, idempotency=True))
async def lock_period(body: LockIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Số liệu đến hết ngày khóa không đổi được nữa. Tiền về sau ngày khóa cho đơn cũ vẫn được ghi nhận.
    `dry_run: true` trả số chốt của kỳ, không khóa."""
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    if body.dry_run:
        return JSONResponse(C().period.lock(p.merchant_id, p.actor, body.until.isoformat(), dry_run=True))
    return await idempotent(request, C().conn, p.user_id, lambda: (200, C().period.lock(p.merchant_id, p.actor, body.until.isoformat())))


@r.post("/period/unlock", **doc(SETTINGS, "Mở khóa kỳ", {409: "Chưa có kỳ nào bị khóa (`wrong_state`)"}, idempotency=True))
async def unlock_period(body: ReasonIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Chỉ chủ shop mở được và phải ghi lý do."""
    p = gate().check(request, authorization, "edit_settings", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id, lambda: (200, C().period.unlock(p.merchant_id, p.actor, redact(body.reason))))


# ------------------------------------------------------------------ cài đặt của shop
@r.get("/settings", **doc(SETTINGS, "Mọi cài đặt của shop"))
async def get_settings(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return C().settings.view(p.merchant_id)


@r.put("/settings/approval", **doc(SETTINGS, "Đổi quy tắc duyệt"))
async def put_approval(body: ApprovalSettingIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Hạn mức áp dụng cho đề xuất lập sau đó; đề xuất đang chờ duyệt giữ số người duyệt lúc lập. Thứ tự duyệt áp dụng ngay."""
    p = gate().check(request, authorization, "edit_settings", x_merchant=xm)
    return C().settings.set_approval(p.merchant_id, p.actor, body.single_approver_limit_vnd, body.second_approver_invite_id,
                                     body.approval_order)


@r.put("/settings/sources", **doc(SETTINGS, "Lưu cách lấy dữ liệu của từng nguồn"))
async def put_sources(body: SourcesIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Chỉ lưu lựa chọn của shop. Kết nối API tới phần mềm bán hàng và đối tác đang mô phỏng."""
    p = gate().check(request, authorization, "edit_settings", x_merchant=xm)
    return dict(data=C().settings.set_sources(p.merchant_id, p.actor, [s.model_dump() for s in body.sources]))


@r.put("/settings/setup", **doc(SETTINGS, "Đánh dấu đã thiết lập xong"))
async def put_setup(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "edit_settings", x_merchant=xm)
    return C().settings.complete_setup(p.merchant_id, p.actor)


@r.post("/channels", status_code=201, **doc(SETTINGS, "Thêm kênh bán", {409: "Shop đã có kênh này (`channel_exists`)"}, idempotency=True))
async def add_channel(body: ChannelIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id,
                            lambda: (201, C().settings.add_channel(p.merchant_id, p.actor, body.channel, body.data_source)))


@r.post("/staff/invitations", status_code=201, **doc(SETTINGS, "Mời nhân viên", {
    409: "Người này đã được mời (`already_invited`), hoặc đã đủ 50 người (`too_many_invitations`)"}, idempotency=True))
async def invite_staff(body: InvitationIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Số điện thoại và email chỉ lưu mã thay thế và bản đã che. Bản demo không gửi tin nhắn mời."""
    p = gate().check(request, authorization, "edit_settings", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id,
                            lambda: (201, C().settings.invite(p.merchant_id, p.actor, body.name, body.contact, body.role)))


# ------------------------------------------------------------------ việc shop tự ghi
@r.get("/tasks", **doc(SETTINGS, "Việc shop tự ghi"))
async def list_tasks(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Không có số tiền, không qua duyệt, không đổi kết quả đối soát. Việc xử lý đơn lệch nằm ở `/actions`."""
    p = gate().check(request, authorization, "view_settings", x_merchant=xm)
    return dict(data=C().tasks.list(p.merchant_id))


@r.post("/tasks", status_code=201, **doc(SETTINGS, "Thêm một việc", {
    409: "Đã đủ 200 việc (`too_many_tasks`)", 422: "Sai định dạng (`invalid_input`), tên quá ngắn (`title_required`), không có đơn này "
    "(`order_unknown`), dùng lại khóa (`idempotency_key_reused`)"}, idempotency=True))
async def add_task(body: TaskIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    return await idempotent(request, C().conn, p.user_id, lambda: (201, C().tasks.add(
        p.merchant_id, p.actor, body.title, body.assignee, body.due_on.isoformat(), body.order_id)))


@r.put("/tasks/{task_id}", **doc(SETTINGS, "Đổi trạng thái một việc", {404: "Không có việc này (`not_found`)"}))
async def move_task(task_id: str, body: TaskMoveIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    return C().tasks.move(p.merchant_id, p.actor, task_id, body.status)


@r.delete("/tasks/{task_id}", **doc(SETTINGS, "Xóa một việc", {404: "Không có việc này (`not_found`)"}))
async def remove_task(task_id: str, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    return C().tasks.remove(p.merchant_id, p.actor, task_id)


# ------------------------------------------------------------------ audit
@r.get("/audit", **doc(TRACE, "Nhật ký nghiệp vụ", {400: BAD_CURSOR}))
async def get_audit(request: Request, subject: str | None = Query(default=None, max_length=60), limit: int = Limit,
                    cursor: str | None = Cursor, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "audit", x_merchant=xm)
    scope = _approver2_scope(C().conn, p)
    # Đọc đúng một trang (+1 dòng để biết còn trang sau). Người duyệt thứ hai phải lọc theo ca nên đọc rộng hơn.
    evs = audit.events(C().conn, p.merchant_id, subject, limit=limit + 1 if scope is None else 5000,
                       before_seq=cursor_seq(cursor))
    if scope is not None:
        keep = tuple(f"FND-{o}" for o in scope) + tuple(f"ACT-{o}-" for o in scope)
        evs = [e for e in evs if (e["subject_id"] or "").startswith(keep)]
    return paginate(evs, lambda e: (-e["seq"],), limit, cursor)


@r.get("/findings/{finding_id}/trace", **doc(TRACE, "Dòng thời gian của một đơn", {404: NOT_FOUND}))
async def get_trace(finding_id: FindingId, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Dòng thời gian của một đơn: rule, từng lần gọi AI (thời gian, token, kiểm tra), người duyệt, kèm request_id."""
    p = gate().check(request, authorization, "audit", x_merchant=xm)
    return order_trace(C().conn, p.merchant_id, _check_order_access(C(), p, request, finding_id))


@r.get("/audit/verify", **doc(TRACE, "Kiểm tra nhật ký có bị sửa không"))
async def verify_audit(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    gate().check(request, authorization, "audit", x_merchant=xm)
    return audit.verify(C().conn)


# ------------------------------------------------------------------ chỉ cho demo (DEMO_MODE)
def _demo_only():
    if not config.DEMO_MODE:
        raise ProblemError(404, "not_found", "Không có đường dẫn này.")


@r.post("/demo/audit/tamper", **doc(DEMO, "Giả lập sửa trộm nhật ký", {404: "Đang tắt `DEMO_MODE` (`not_found`)", 409: "Chưa có sự kiện nào (`empty`), hoặc nhật ký đang lưu lâu dài (`persistent_audit`)"}))
async def tamper(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    p = gate().check(request, authorization, "audit", x_merchant=xm)
    _demo_only()
    c = C()
    if hasattr(c.conn, "state"):  # kho dùng chung và lưu lâu dài: sửa một dòng là hỏng chuỗi của mọi người, mãi mãi
        raise ProblemError(409, "persistent_audit", "Nhật ký đang lưu lâu dài nên không giả lập sửa trộm ở đây. Chạy thử trên máy.")
    ev_ = audit.events(c.conn, p.merchant_id, limit=1000)
    if not ev_:
        raise ProblemError(409, "empty", "Chưa có sự kiện.")
    target = ev_[len(ev_) // 2]["seq"]
    audit.tamper_for_demo(c.conn, target)
    return dict(tampered_seq=target, verify=audit.verify(c.conn))


@r.post("/demo/receipts", status_code=201, **doc(DEMO, "Giả lập tiền về, hoàn tiền hoặc bút toán", {404: NOT_FOUND}))
async def demo_receipt(body: ReceiptIn, request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Giả lập dữ liệu mới về (báo có, bản ghi hoàn, bút toán) để xem vòng theo dõi và đóng ca ở sơ đồ 5."""
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    _demo_only()
    c = C()
    _check_order_access(c, p, request, body.order_id)
    return dict(order_id=body.order_id, kind=body.kind, amount_vnd=body.amount_vnd, currency="VND",
                changed=c.approvals.add_receipt(p.merchant_id, body.order_id, body.kind, body.amount_vnd, p.actor))


@r.post("/demo/reset", **doc(DEMO, "Làm lại demo của một shop từ đầu", {404: "Đang tắt `DEMO_MODE` (`not_found`)"}))
async def demo_reset(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """Xóa đề xuất, chữ ký duyệt, tiền giả lập, consent, mức phí đã nhập và cài đặt của shop. Không xóa nhật ký."""
    p = gate().check(request, authorization, "operate", x_merchant=xm)
    _demo_only()
    return dict(merchant_id=p.merchant_id, removed_actions=C().fees.reset_demo(p.merchant_id, p.actor))


# ------------------------------------------------------------------ kịch bản kiểm thử (đáp án tính tay)
@r.get("/scenarios", **doc(DEMO, "So rule với đáp án tính tay"))
async def run_scenarios(request: Request, authorization=Depends(bearer), xm=Depends(x_merchant)):
    """So kết quả rule engine với data/scenarios/kich_ban_kiem_thu.csv, chỉ cho merchant của phiên."""
    p = gate().check(request, authorization, "view_orders", x_merchant=xm)
    res = scenarios_svc.run_merchant(C().conn, p.merchant_id)
    scope = _approver2_scope(C().conn, p)
    if scope is not None:
        res = [x for x in res if x["order_id"] in scope]
    return dict(results=res, summary=scenarios_svc.summary(res), fixture=scenarios_svc.is_fixture(),
                rule_version=config.RULE_VERSION, cutoff_date=cal.CUTOFF_DATE.isoformat())


@r.get("/dataset/root-causes", **doc(DEMO, "Tổng hợp nguyên nhân toàn dataset", auth=False, validates=False))
async def dataset_root_causes():
    path = config.ANALYSIS_DIR / "A2_3_RootCause.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for x in rows:
        for k in ("orders", "exposure_net", "shortage", "excess"):
            x[k] = int(x[k])
        x["share_abs"] = float(str(x["share_abs"]).replace(",", "."))
    return rows


app.include_router(r)
if config.PARTNER_SIM:
    from .partners import HOOKS, build_router
    app.include_router(build_router(PREFIX, C, gate, _demo_only, _check_order_access))
    PUBLIC_PATHS |= {f"{PREFIX}{HOOKS}/{x}" for x in ("sepay", "vnpay", "ghn")}  # đối tác không đăng nhập: tự kiểm chữ ký
    TAGS.append(PARTNER_TAG)
add_problem_schema(app)

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
UI_DIR = config.ROOT / "ui"   # UI của chị Quỳnh, giữ nguyên file
UI_FILES = {
    "app.js": "text/javascript", "app.css": "text/css", "data.js": "text/javascript",
    "merchant-onboarding.js": "text/javascript",
}


@app.get("/", include_in_schema=False)
async def ui_page():
    """UI của chị Quỳnh. Chèn api-bridge.js trước app.js để lấy số liệu và AI thật từ API v1."""
    html = (UI_DIR / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace('<script src="app.js"></script>', '<script src="api-bridge.js"></script>'))


@app.get("/api-bridge.js", include_in_schema=False)
async def ui_bridge():
    return Response((WEB_DIR / "api-bridge.js").read_text(encoding="utf-8"), media_type="text/javascript")


@app.get("/live.js", include_in_schema=False)
async def ui_live():
    return Response((WEB_DIR / "live.js").read_text(encoding="utf-8"), media_type="text/javascript")


class FeedbackIn(BaseModel):
    screen: str = Field(max_length=20, pattern=r"^[a-z-]+$")
    shop: str = Field(pattern=MERCHANT)
    role: Literal["acc", "own", "rm"]
    order: str | None = Field(default=None, pattern=ORDER)
    name: str = Field(default="", max_length=60)
    message: str = Field(min_length=3, max_length=2000)


FEEDBACK_PER_DAY = 200  # đường vào không cần đăng nhập: chặn việc gửi đầy kho


@app.post("/api/feedback", include_in_schema=False, status_code=201)
async def feedback(body: FeedbackIn):
    """Nút Góp ý của UI. Giữ đường dẫn mà app.js gọi."""
    at, conn = datetime.now(VN_TZ), C().conn
    with db.transaction(conn):
        if repo.feedback_since(conn, at.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()) >= FEEDBACK_PER_DAY:
            raise ProblemError(429, "daily_limit", "Hôm nay đã nhận đủ góp ý, vui lòng gửi lại vào ngày mai.")
        fid = f"FB-{uuid.uuid4().hex[:10]}"
        repo.save_feedback(conn, dict(feedback_id=fid, created_at=at.isoformat(timespec="milliseconds"), screen=body.screen,
                                      shop=body.shop, role=body.role, order_id=body.order, name=redact(body.name.strip()),
                                      message=redact(body.message.strip())))
    return dict(id=fid)


@app.get("/shop.js", include_in_schema=False)
async def ui_shop():
    return Response((WEB_DIR / "shop.js").read_text(encoding="utf-8"), media_type="text/javascript")


@app.get("/bank.js", include_in_schema=False)
async def bank_js():
    return Response((WEB_DIR / "bank.js").read_text(encoding="utf-8"), media_type="text/javascript")


@app.get("/offers.js", include_in_schema=False)
async def offers_js():
    return Response((WEB_DIR / "offers.js").read_text(encoding="utf-8"), media_type="text/javascript")


@app.get("/chat.js", include_in_schema=False)
async def ui_chat():
    return Response((WEB_DIR / "chat.js").read_text(encoding="utf-8"), media_type="text/javascript")


@app.get("/demo", include_in_schema=False)
async def demo_page():
    """Trang kiểm thử bốn ca của đề và hai merchant view, gọi thẳng API v1 (AI thật, duyệt thật)."""
    return HTMLResponse((WEB_DIR / "demo.html").read_text(encoding="utf-8"))


@app.get("/trace", include_in_schema=False)
async def trace_page():
    """Trang xem dòng thời gian của một đơn (gọi GET /findings/{id}/trace)."""
    return HTMLResponse((WEB_DIR / "trace.html").read_text(encoding="utf-8"))


if config.PARTNER_SIM:
    @app.get("/partners", include_in_schema=False)
    async def partners_page():
        """Trang đóng vai đối tác: gửi tin, xem request, câu trả lời và đề xuất đổi trạng thái."""
        return HTMLResponse((WEB_DIR / "partners.html").read_text(encoding="utf-8"))


@app.get("/{name}", include_in_schema=False)
async def ui_asset(name: str):
    if name not in UI_FILES:
        raise StarletteHTTPException(404)
    return Response((UI_DIR / name).read_text(encoding="utf-8"), media_type=UI_FILES[name])
