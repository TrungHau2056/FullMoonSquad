"""API gateway: chuỗi kiểm tra cho mọi request (trượt bước nào thì dừng và ghi audit).

1. Xác thực: token hợp lệ, còn hạn → 401.
2. Cô lập merchant: merchant_id CHỈ lấy từ phiên. Request ghi merchant khác → 403 "truy cập chéo merchant".
   RM: phải chọn merchant và merchant đó phải có consent RM_VIEW còn hiệu lực.
3. RBAC theo vai trò.
4. Quy tắc nghiệp vụ (maker-checker, consent): ở approvals/, gọi từ route.
5. Kiểm đầu vào: pydantic model ở route.
6. Giới hạn tần suất cho API gọi AI.

MVP: đăng nhập giả lập bằng user mẫu. Production: SSO/OAuth của VPBank, chỉ thay authenticate().
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Header, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .. import events as ev
from ..approvals import consent as consent_svc
from ..approvals.fsm import Actor

USERS: dict[str, dict] = {
    "u-018-owner": dict(name="Hoàng Nam", role="owner", merchant_id="MCH-018"),
    "u-018-acct": dict(name="Lan Phương", role="accountant", merchant_id="MCH-018"),
    "u-018-appr2": dict(name="Chị Hằng", role="approver2", merchant_id="MCH-018"),
    "u-011-owner": dict(name="Hoàng Nam", role="owner", merchant_id="MCH-011"),
    "u-011-acct": dict(name="Lan Phương", role="accountant", merchant_id="MCH-011"),
    "u-011-appr2": dict(name="Anh Phong", role="approver2", merchant_id="MCH-011"),
    "u-015-owner": dict(name="Cô Hạnh", role="owner", merchant_id="MCH-015"),
    "u-015-acct": dict(name="Anh Bình", role="accountant", merchant_id="MCH-015"),
    "u-015-appr2": dict(name="Chị Thảo", role="approver2", merchant_id="MCH-015"),
    "u-rm": dict(name="Thu Trang", role="rm", merchant_id=None),
    "svc-agent": dict(name="Tài khoản kỹ thuật của agent", role="agent", merchant_id=None),
}
ROLE_LABELS = {"owner": "Chủ shop", "accountant": "Kế toán", "approver2": "Người duyệt cấp 2",
               "rm": "RM VPBank", "agent": "Agent (tài khoản kỹ thuật)"}

# quyền → vai trò được phép
PERMISSIONS: dict[str, set[str]] = {
    "view_orders": {"owner", "accountant", "approver2"},
    "view_aggregate": {"owner", "accountant", "approver2", "rm"},
    "view_actions": {"owner", "accountant", "approver2"},
    "act": {"owner", "accountant", "approver2", "agent"},  # guard chi tiết nằm ở state machine
    "run_ai": {"owner", "accountant", "approver2"},
    "consent": {"owner", "accountant", "approver2"},
    "channels": {"owner", "accountant"},
    "view_settings": {"owner", "accountant"},
    "edit_settings": {"owner"},  # hạn mức duyệt, nhân viên, nguồn dữ liệu, xác nhận và hủy mức phí
    "operate": {"owner", "accountant"},  # nhập mức phí, thêm kênh, đối soát lại
    "financing": {"owner", "rm"},
    "bank_view": {"rm"},  # hồ sơ tổng hợp của shop đã đồng ý và tiến độ tư vấn
    "offers": {"owner"},  # nhận và trả lời đề xuất dịch vụ của VPBank
    "review_ai": {"owner", "accountant"},  # chấm câu trả lời của AI
    "audit": {"owner", "accountant", "approver2"},
}

TOKEN_TTL_S = 8 * 3600
AI_RATE_LIMIT = (20, 60)  # 20 lượt / 60 giây / user


@dataclass
class Principal:
    user_id: str
    name: str
    role: str
    home_merchant: str | None
    merchant_id: str | None = None  # merchant đang thao tác trong request này

    @property
    def actor(self) -> Actor:
        return Actor(user_id=self.user_id, role=self.role, name=self.name)


class Sessions:
    """Token ký HMAC (user.hết_hạn.chữ_ký): mọi instance cùng SESSION_SECRET đều kiểm được, không cần lưu phiên.
    Đây vẫn là đăng nhập giả lập cho demo; bản thật dùng OAuth 2.0 / OIDC của ngân hàng."""

    def __init__(self) -> None:
        env = os.environ.get("SESSION_SECRET")
        self._key = env.encode() if env else secrets.token_bytes(32)
        self._hits: dict[str, deque] = defaultdict(deque)

    def _sig(self, body: str) -> str:
        return hmac.new(self._key, body.encode(), hashlib.sha256).hexdigest()[:40]

    def login(self, user_id: str) -> str:
        if user_id not in USERS:
            raise HTTPException(401, detail=dict(code="unknown_user", message="Người dùng không tồn tại."))
        body = f"{user_id}.{int(time.time() + TOKEN_TTL_S)}.{secrets.token_hex(4)}"
        return f"{body}.{self._sig(body)}"

    def resolve(self, token: str | None) -> str | None:
        if not token or token.count(".") != 3:
            return None
        body, sig = token.rsplit(".", 1)
        if not hmac.compare_digest(sig, self._sig(body)):
            return None
        uid, exp, _ = body.split(".")
        if not exp.isdigit() or int(exp) < time.time() or uid not in USERS:
            return None
        return uid

    def rate_ok(self, user_id: str) -> bool:
        n, window = AI_RATE_LIMIT
        q, t = self._hits[user_id], time.time()
        while q and q[0] < t - window:
            q.popleft()
        if len(q) >= n:
            return False
        q.append(t)
        return True


class Gate:
    """Gói các bước kiểm của gateway; route gọi gate.check(...) ở đầu."""

    def __init__(self, sessions: Sessions, container):
        self.sessions, self.c = sessions, container

    def _deny(self, status: int, code: str, message: str, p: Principal | None, request: Request,
              merchant: str | None = None) -> HTTPException:
        self.c.bus.publish(ev.ACCESS_DENIED, actor=p.user_id if p else "anonymous",
                           merchant_id=(p.home_merchant if p and p.home_merchant else merchant),
                           subject_id=request.url.path,
                           payload=dict(reason=code, role=p.role if p else None, path=request.url.path,
                                        method=request.method, session_merchant=p.home_merchant if p else None,
                                        requested_merchant=merchant))
        return HTTPException(status, detail=dict(code=code, message=message))

    def check(self, request: Request, authorization: str | None, permission: str,
              requested_merchant: str | None = None, x_merchant: str | None = None) -> Principal:
        # 1. xác thực
        token = (authorization or "").removeprefix("Bearer ").strip() or None
        uid = self.sessions.resolve(token)
        if not uid:
            raise HTTPException(401, detail=dict(code="unauthenticated", message="Phiên đăng nhập không hợp lệ hoặc đã hết hạn."))
        u = USERS[uid]
        request.state.user_id = uid  # cho dòng log của request
        p = Principal(user_id=uid, name=u["name"], role=u["role"], home_merchant=u["merchant_id"])

        # 3. RBAC (kiểm trước cô lập để agent/RM gọi sai API bị chặn sớm)
        if p.role not in PERMISSIONS[permission]:
            raise self._deny(403, "role_forbidden", f"Vai trò {ROLE_LABELS[p.role]} không có quyền này.", p, request,
                             requested_merchant or x_merchant)

        # 2. cô lập merchant
        if p.role in ("owner", "accountant", "approver2"):
            for m in (requested_merchant, x_merchant):
                if m and m != p.home_merchant:
                    raise self._deny(403, "cross_merchant", "Không được truy cập dữ liệu của merchant khác.", p, request, m)
            p.merchant_id = p.home_merchant
        elif p.role == "rm":
            m = requested_merchant or x_merchant
            if not m:
                raise HTTPException(400, detail=dict(code="merchant_required", message="RM phải chọn merchant."))
            if not consent_svc.active(self.c.conn, m, "RM_VIEW"):
                raise self._deny(403, "consent_missing", "Shop chưa đồng ý chia sẻ số liệu với VPBank, hoặc đã rút lại đồng ý.", p, request, m)
            p.merchant_id = m
        elif p.role == "agent":
            # Agent chỉ đi qua AI gateway nội bộ; không có merchant nào qua API công khai.
            p.merchant_id = requested_merchant or x_merchant

        # 6. giới hạn tần suất cho AI
        if permission == "run_ai" and not self.sessions.rate_ok(p.user_id):
            exc = self._deny(429, "rate_limited", "Gọi AI quá nhiều lần, thử lại sau 1 phút.", p, request, p.merchant_id)
            exc.headers = {"Retry-After": str(AI_RATE_LIMIT[1])}
            raise exc
        request.state.merchant_id = p.merchant_id
        self.c.fees.refresh(p.merchant_id)  # kết quả ở máy chủ này phải theo lần đối soát mới nhất của shop
        return p


# auto_error=False: thiếu token thì middleware và Gate trả 401 theo RFC 9457, không dùng lỗi mặc định của FastAPI.
bearer_scheme = HTTPBearer(auto_error=False, scheme_name="Đăng nhập",
                           description="Dán `access_token` lấy từ `POST /auth/login`, không cần gõ chữ Bearer.")


def bearer(cred: HTTPAuthorizationCredentials | None = Security(bearer_scheme)) -> str | None:
    return cred.credentials if cred else None


def x_merchant(x_merchant_id: str | None = Header(default=None)) -> str | None:
    return x_merchant_id
