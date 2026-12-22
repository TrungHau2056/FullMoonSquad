"""Phần hiển thị của Swagger/OpenAPI: nhóm theo luồng nghiệp vụ, mã lỗi, header bắt buộc. Không chứa logic."""
from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

SESSION, IMPORT, CASE, APPROVAL, AI, CHANNEL, TRACE, DEMO = (
    "1. Phiên và hệ thống", "2. Nạp dữ liệu và đối soát", "3. Ca cần xử lý", "4. Duyệt và theo dõi", "5. AI",
    "6. Kênh bán, consent và vốn", "7. Nhật ký và trace", "8. Demo và kiểm thử")
SETTINGS = "9. Biểu phí, đối soát lại và cài đặt"
PARTNER = "10. Đối tác (mô phỏng)"

TAGS = [
    dict(name=SESSION, description="Đăng nhập, người dùng hiện tại, cấu hình đang chạy."),
    dict(name=IMPORT, description="Kiểm nguồn dữ liệu, đối soát cả shop hoặc một đơn."),
    dict(name=CASE, description="Danh sách ca lệch tiền, chi tiết từng ca, lập đề xuất xử lý."),
    dict(name=APPROVAL, description="Người duyệt quyết định, ghi việc đã làm ngoài app và phản hồi của đối tác."),
    dict(name=AI, description="Hỏi đáp về đơn hàng, hoặc chạy riêng một agent để giải thích ca. "
                              "Không tạo đề xuất, không đổi trạng thái."),
    dict(name=CHANNEL, description="Gợi ý kênh thu tiền, đồng ý chia sẻ dữ liệu, doanh thu đã xác minh."),
    dict(name=TRACE, description="Nhật ký chỉ ghi thêm, kiểm tra chuỗi băm, dòng thời gian của từng đơn."),
    dict(name=DEMO, description="Chỉ dùng khi trình diễn và kiểm thử. Nhóm `/demo` tắt khi `DEMO_MODE=0`."),
    dict(name=SETTINGS, description="Mức phí shop nhập và xác nhận, chạy lại đối soát, hạn mức duyệt, kênh bán, nhân viên, nguồn dữ liệu."),
]

PARTNER_TAG = dict(name=PARTNER, description="Webhook theo định dạng của ngân hàng, cổng thanh toán, hãng giao. "
                                            "Chỉ có khi chạy với `PARTNER_SIM=1`.")

DESCRIPTION = """Đối soát tiền về cho cửa hàng: rule tính tiền và ngày, AI viết bản nháp, người có tên duyệt.

**Cách gọi thử**

1. Mở `POST /auth/login`, bấm **Try it out** rồi **Execute** (đăng nhập giả lập, không có mật khẩu).
2. Chép `access_token` trong kết quả, bấm nút **Authorize** ở đầu trang và dán vào.
3. Gọi các API có biểu tượng ổ khóa. Mã đơn để thử: `ORD-00047` với tài khoản `u-018-owner`.

**Quy ước:** lỗi theo RFC 9457, xử lý theo trường `code`. Mọi response có `X-Request-ID`; lỗi 500 thì gửi kèm mã này
để tra log. Tiền là số nguyên VND, thời gian theo ISO 8601 múi giờ +07:00.
"""


class Problem(BaseModel):
    """Lỗi theo RFC 9457 Problem Details."""
    model_config = ConfigDict(extra="allow")
    type: str = Field(examples=["urn:fullmoonsquad:problem:not_found"])
    title: str = Field(examples=["Không tìm thấy"])
    status: int = Field(examples=[404])
    detail: str = Field(examples=["Không có đơn ORD-99999."])
    instance: str = Field(examples=["/api/v1/findings/ORD-99999"])
    code: str = Field(examples=["not_found"])
    request_id: str = Field(examples=["9f1c2a7be0d34c5f8a6b7c8d9e0f1a2b"])


PROBLEM_REF = {"$ref": "#/components/schemas/Problem"}
NOT_FOUND = "Không có đơn, hành động hay consent này (`not_found`)"
BAD_CURSOR = "`cursor` không đọc được (`cursor_invalid`)"
NEED_MERCHANT = "RM chưa chọn merchant (`merchant_required`)"
BAD_KEY = "Thiếu hoặc sai dạng `Idempotency-Key` (`idempotency_key_required`, `idempotency_key_invalid`)"
RATE_LIMITED = "Gọi AI quá 20 lần trong 60 giây (`rate_limited`), xem header `Retry-After`"
CHAT_LIMITED = "Hết lượt hỏi trong ngày (`daily_limit`, kèm `usage.resets_at`) hoặc hỏi quá nhanh (`rate_limited`)"
CHAT_DOWN = "Không gọi được AI (`ai_unavailable`, không trừ lượt) hoặc chatbot đang tắt (`chat_disabled`)"

IDEMPOTENCY_KEY = dict(
    name="Idempotency-Key", **{"in": "header"}, required=True, schema=dict(type="string", minLength=8, maxLength=128),
    description="Mã do client tự đặt, 8–128 ký tự, mỗi thao tác một mã mới (ví dụ `duyet-don-47-lan-1`). "
                "Gửi lại cùng mã và cùng nội dung thì nhận lại kết quả cũ, không làm hai lần.")

REPLAYED = {"Idempotent-Replayed": dict(
    schema=dict(type="string", enum=["true"]),
    description="Chỉ có khi server trả lại kết quả cũ của cùng `Idempotency-Key`, không làm lại thao tác.")}


def add_problem_schema(app: FastAPI) -> None:
    """Đưa schema Problem vào tài liệu. Khai qua `model=` thì FastAPI ghi thêm `application/json`, sai với response thật."""
    build = app.openapi

    def openapi() -> dict:
        spec = build()
        spec.setdefault("components", {}).setdefault("schemas", {})["Problem"] = Problem.model_json_schema()
        for path in spec["paths"].values():
            for op in path.values():
                if any(x.get("name") == IDEMPOTENCY_KEY["name"] for x in op.get("parameters", [])):
                    for code, res in op["responses"].items():
                        if code.startswith("2"):
                            res["headers"] = REPLAYED
        return spec
    app.openapi = openapi


def doc(tag: str, summary: str, errors: dict[int, str] | None = None, *, auth: bool = True, role: bool = True,
        validates: bool = True, idempotency: bool = False) -> dict:
    """Tham số khai báo cho decorator của route: `@r.get("/x", **doc(...))`."""
    out: dict[int, str] = {}
    if auth:
        out[401] = "Chưa đăng nhập hoặc token hết hạn (`unauthenticated`)"
    if auth and role:
        out[403] = "Vai trò không có quyền, hoặc dữ liệu của merchant khác (`role_forbidden`, `cross_merchant`…)"
    if validates:
        out[422] = "Dữ liệu gửi lên sai định dạng (`invalid_input`, kèm `fields`)"
    if idempotency:
        out[400] = BAD_KEY
    out |= errors or {}
    res = dict(tags=[tag], summary=summary if auth else f"{summary} (công khai)",
               responses={c: dict(description=d, content={"application/problem+json": {"schema": PROBLEM_REF}})
                          for c, d in sorted(out.items())})
    if idempotency:
        res["openapi_extra"] = dict(parameters=[IDEMPOTENCY_KEY])
    return res
