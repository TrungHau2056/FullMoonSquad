# API Specification v1 – Revenue Assurance Agent

Tài liệu mô tả API của backend, đi theo luồng nghiệp vụ trong `docs/tech/Sequence_Diagram.md`.

| Phần | Nội dung | Trạng thái |
|---|---|---|
| Mục 1 đến 4 | Quy ước, API đăng nhập, đối soát, duyệt, hỏi đáp, nhật ký, mã lỗi | Đang chạy |
| Mục 5 | API nhập dữ liệu, biểu phí, đối soát lại, tổng quan, cài đặt shop | **Đề xuất**, chưa có trên Swagger |
| Mục 6 | Câu hỏi cần góp ý | |

- Base URL: `https://full-moon-squad-mvp.vercel.app/api/v1`, chạy local là `http://127.0.0.1:8000/api/v1`
- Swagger: [/api/v1/docs](https://full-moon-squad-mvp.vercel.app/api/v1/docs), file OpenAPI: `/api/v1/openapi.json`
- Code liên quan: `backend/app/api/` (route, quy ước HTTP, phân quyền) và `backend/app/approvals/` (duyệt hành động, consent)

### Ba nhóm API theo cách vào

| Nhóm | Cách xác thực | API |
|---|---|---|
| Công khai | Không cần | `/health`, `/system`, `/auth/users`, `/auth/login`, `/dataset/root-causes`, trang Swagger |
| Cần đăng nhập | `Authorization: Bearer`, kiểm thêm vai trò và shop | Tất cả API còn lại |
| Webhook của đối tác | Kiểm nguồn gửi bằng chữ ký hoặc mã bí mật, mục 2.8 | `/webhooks/sepay`, `/webhooks/vnpay`, `/webhooks/ghn`. Bản mô phỏng, không bật trên web |

### Ví dụ: đòi J&T 418.460 ₫ cho đơn ORD-00047

| Bước | Gọi | Kết quả |
|---|---|---|
| 1. Kế toán đăng nhập | `POST /auth/login` `{"user_id": "u-018-acct"}` | `access_token` |
| 2. Xem đơn | `GET /findings/ORD-00047` | Phải nhận 418.460, đã nhận 0, hạn 14/09/2026, trễ 79 ngày |
| 3. Lập đề xuất | `POST /findings/ORD-00047/draft` `{"action_type": "CLAIM_CARRIER", "rule_text": "Đề nghị J&T đối soát vận đơn SHP-000003."}` | `201`, `ACT-ORD-00047-1` ở `PROPOSED`, cần 1 người duyệt |
| 4. Duyệt | `POST /actions/ACT-ORD-00047-1/approve` `{"approver_id": "u-018-acct", "decision": "approve"}` | `APPROVED`. Chủ shop cũng duyệt được. Shop chọn "Kế toán luôn duyệt trước" thì chủ shop gọi trước nhận `403 accountant_first` |
| 5. Ghi việc đã làm | `POST /actions/ACT-ORD-00047-1/outcome` `{"kind": "executed", "external_ref": "JNT-2026-001"}` | `COMPLETED_EXTERNALLY`, chờ tiền về. Thấy đủ tiền trong sao kê mới thành `CLOSED` |

Bước 3, 4, 5 cần thêm header `Idempotency-Key`. Response của bước 2 (rút gọn):

```json
{
  "finding_id": "FND-ORD-00047",
  "order_id": "ORD-00047",
  "provider": "JNT",
  "status": "OPEN",
  "root_cause_code": "COD_NOT_REMITTED",
  "net_breakdown": { "customer_paid": 436000, "processing_fee": 17540, "contractual_net": 418460 },
  "received_vnd": 0,
  "open_exposure_vnd": 418460,
  "expected_payout_date": "2026-09-14",
  "grace_end_date": "2026-09-15",
  "days_overdue": 79,
  "evidence_refs": ["ORD-00047", "PAY-000045", "TXN-000045", "SHP-000003", "CTR-0211", "JNL-00047"],
  "recommended_actions": [
    { "action_type": "CLAIM_CARRIER", "amount_vnd": 418460, "recipient": "JNT (hãng vận chuyển)", "required_approvals": 1 }
  ]
}
```

Response lỗi khi chủ shop duyệt trước kế toán, ở shop chọn `approval_order = accountant_first`:

```json
{
  "type": "urn:fullmoonsquad:problem:accountant_first",
  "title": "Không có quyền",
  "status": 403,
  "detail": "Kế toán duyệt trước, chủ shop duyệt sau.",
  "instance": "/api/v1/actions/ACT-ORD-00047-1/approve",
  "code": "accountant_first",
  "request_id": "f84b653294574e5fbb99db5e23f42221"
}
```

## 1. Quy ước chung

| Mục | Quy ước | Chuẩn tham chiếu |
|---|---|---|
| Phiên bản | Mọi đường dưới `/api/v1`. Khi có thay đổi không tương thích thì lên `/api/v2`. | |
| Xác thực | `Authorization: Bearer <access_token>`; token lấy từ `POST /auth/login`, sống 8 giờ. Prototype đăng nhập bằng user mẫu; OAuth 2.0 / OIDC ở roadmap. 401 kèm `WWW-Authenticate: Bearer`. | RFC 6750 |
| Merchant | Merchant luôn lấy theo phiên đăng nhập. `merchant_id` trong body hoặc header `X-Merchant-Id` chỉ để đối chiếu, nếu lệch thì trả `403 cross_merchant` và ghi audit. RM phải truyền merchant, và merchant đó phải có consent `RM_VIEW` còn hiệu lực. | |
| Lỗi | Problem Details, `Content-Type: application/problem+json`: `{type, title, status, detail, instance, code, request_id, …}`. `type` = `urn:fullmoonsquad:problem:<code>`; Client xử lý theo `code`, còn `detail` là câu tiếng Việt để hiển thị. Lỗi schema thêm `fields`; lỗi AI thêm `ai_run_id`, `ai_status`. | RFC 9457 |
| Request ID | Client có thể gửi `X-Request-ID` (tối đa 64 ký tự `A-Za-z0-9._:-`) và nhận lại đúng giá trị đó. Nếu không gửi hoặc sai định dạng thì server tự tạo. Mã này có trong log máy chủ và trong `payload.request_id` của audit. `traceparent` được giữ nguyên trong response. | W3C Trace Context |
| Chống ghi trùng | Bắt buộc header `Idempotency-Key` (8–128 ký tự) trên `POST /findings/{id}/draft`, `/actions/{id}/approve`, `/actions/{id}/message`, `/actions/{id}/outcome`, `POST /consent`. Nếu cùng user gửi lại cùng khóa và cùng nội dung thì server trả response cũ kèm header `Idempotent-Replayed: true`, không xử lý lại. Cùng khóa mà khác nội dung thì báo `422 idempotency_key_reused`, thiếu khóa thì báo `400 idempotency_key_required`. Chỉ lưu response thành công. | IETF draft-ietf-httpapi-idempotency-key-header |
| Danh sách | `GET /findings`, `/actions`, `/audit` trả `{data[], next_cursor, limit}`; tham số `limit` (1–200, mặc định 50) và `cursor` (lấy từ `next_cursor` của trang trước). Dữ liệu thay đổi giữa hai lần gọi không làm lệch trang. | |
| Tiền | Số nguyên VND (ISO 4217 không có chữ số thập phân), tên trường kết thúc `_vnd`; tài nguyên có `currency: "VND"`. | ISO 4217 |
| Thời gian | Ngày `YYYY-MM-DD`; thời điểm ISO 8601 có múi giờ `+07:00`. | ISO 8601 / RFC 3339 |
| Mã | `merchant_id` khớp `^MCH-\d{3}$`; `order_id` khớp `^ORD-[A-Z0-9]{4,6}$`. | |
| Gọi quá nhiều | Các API gọi AI (`run_ai`) giới hạn 20 lượt trong 60 giây cho mỗi user. Vượt quá thì trả `429 rate_limited` kèm `Retry-After: 60`. | RFC 9110 |
| Endpoint không cần token | `GET /health`, `GET /auth/users`, `POST /auth/login`, `GET /system`, `GET /dataset/root-causes`, `/docs`, `/openapi.json`. | |

Tên trường sao kê theo thuật ngữ ISO 20022 (`end_to_end_id`, `value_date`, `booking_date`); số tài khoản kế toán (112, 131, 511, 642…) theo `reference/chart_of_accounts.csv` của BTC. Việc đối chiếu với Thông tư 64/2024/TT-NHNN (Open API ngân hàng) do An Nguyên kiểm.

### 1.1 Thứ tự kiểm tra request

Request không qua được bước nào thì dừng ở bước đó. Cột Audit cho biết sự kiện được ghi lại.

| Thứ tự | Bước | Ở đâu | Lỗi | Audit |
|---|---|---|---|---|
| 1 | Xác thực, chạy trong middleware trước khi đọc body | `main.authenticate_first` | `401 unauthenticated` | `ACCESS_DENIED` |
| 2 | Kiểm đầu vào bằng pydantic (pattern, độ dài, `Literal`, khoảng số) | handler `RequestValidationError` | `422 invalid_input` + `fields` | `REQUEST_REJECTED` (tên trường, không ghi giá trị) |
| 3 | RBAC theo `PERMISSIONS` | `Gate.check` | `403 role_forbidden` | `ACCESS_DENIED` |
| 4 | Cô lập merchant | `Gate.check`, `_check_order_access`, `_check_action_access` | `403 cross_merchant`, `400 merchant_required`, `403 consent_missing` | `ACCESS_DENIED` |
| 5 | Giới hạn tần suất (chỉ `run_ai`) | `Gate.check` | `429 rate_limited` | `ACCESS_DENIED` |
| 6 | Idempotency-Key | `http.idempotent` | 400 / 422 | – |
| 7 | Quy tắc nghiệp vụ: phạm vi người duyệt cấp 2, maker-checker, trạng thái, consent | `approvals/` | mục 4 | `ACCESS_DENIED` cho mọi từ chối của máy trạng thái |

Sau bước 4, mọi truy vấn dữ liệu đi qua `db.MerchantScope(conn, merchant_id)`.

### 1.2 Vai trò và quyền

| Quyền | owner (Chủ shop) | accountant (Kế toán) | approver2 (Duyệt thứ hai) | rm (RM VPBank) | agent |
|---|:-:|:-:|:-:|:-:|:-:|
| `view_orders`, `view_actions`, `audit` | x | x | x chỉ ca cần 2 người duyệt | | |
| `view_aggregate` | x | x | x | x chỉ số tổng hợp | |
| `act` (duyệt, ghi kết quả, lập tay) | x | x | x chỉ duyệt lượt 2 | | luôn bị chặn với lỗi `agent_cannot_approve` |
| `run_ai` (AI viết bản nháp, giải thích) | x | x | x chỉ xem giải thích | | |
| `consent` | x cấp, thu hồi | xem | xem | | |
| `channels` | x | x | | x | |
| `financing` | x | | | x cần consent `FINANCING` | |

User mẫu: `u-018-owner`, `u-018-acct`, `u-018-appr2` (MCH-018); tương tự cho MCH-011, MCH-015; `u-rm`; `svc-agent`.

## 2. Endpoint

### 2.1 Phiên và hệ thống

| Method, path | Token | Input | Output |
|---|---|---|---|
| `GET /health` | không | – | `{status:"ok"}` |
| `GET /auth/users` | không | – | `[ {user_id, name, role, role_label, merchant_id} ]` (chỉ cho prototype) |
| `POST /auth/login` | không | `{user_id}` | `{access_token, token_type:"Bearer", user_id, name, role, role_label, merchant_id}` |
| `GET /me` | có | – | `{user_id, name, role, role_label, merchant_id}` |
| `GET /system` | không | – | `{api_version, rule_version, demo_mode, online_only, case_orders[], state_store (postgres / sqlite / sqlite-fallback), state_shared (các máy chủ có dùng chung database không), data_dir, data_label, cutoff_date, currency, timezone, ingest, ingest_issues, llm{provider, model}, fault_modes, agents}` |
| `GET /rm/merchants` | RM | – | `[ {merchant_id, trade_name, business_type, shared} ]` |

### 2.2 Nạp dữ liệu và đối soát (Sequence Diagram, sơ đồ 2)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /imports` | `view_orders` | `{merchant_id?}` | `{merchant_id, source, tables{bảng: số dòng}, missing_sources[], duplicates_removed, issues[]}`. Prototype nạp dữ liệu từ `DATA_DIR` lúc khởi động (che PII, bỏ dòng trùng); endpoint này báo cáo bộ nguồn của merchant. Nhập file: mục 5.1. |
| `POST /reconcile/merchant` | `view_aggregate` | `{merchant_id?, cut_off?}` (`cutoff` cũng nhận) | owner/kế toán: `{merchant, summary, channels, recommendation, batch_checks, cutoff_date, rule_version, currency, queue[], status_counts{MATCHED, WAIT, OPEN, NEEDS_REVIEW, DATA_MISSING}, view:"full", pending_actions}`; approver2: `queue`, `summary`, `status_counts` chỉ tính các ca được giao, không có `channels`, `recommendation`, `view:"second_approval"`; RM: chỉ số tổng hợp, `queue:null`, `view:"aggregate"`. `cut_off` khác 02/12/2026 thì tính lại chỉ để xem (`what_if: true`), không ghi gì. Endpoint này chỉ đọc, không đổi dữ liệu; dùng `POST` để nhận tham số trong body. Muốn đối soát lại và ghi kết quả thì gọi `POST /runs`. |
| `POST /reconcile/order` | `view_orders` | `{order_id, merchant_id?}` | `{finding (mục 3), actions[], records{…bản ghi nguồn, cột người mua đã che, tài khoản đối ứng chỉ hiện 4 số cuối}, ai_runs[], audit[]}` |

### 2.3 Xem ca, lập đề xuất (sơ đồ 3)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `GET /findings` | `view_orders` | `status?`, `priority?`, `limit`, `cursor` | `{data[finding rút gọn + status], next_cursor, limit}`, P0 lên đầu |
| `GET /findings/{id}` | `view_orders` | `id` = `finding_id` hoặc `order_id` | Finding đầy đủ + `status` + `recommended_actions[]` (hành động rule đề xuất, chưa lưu) |
| `POST /findings/{id}/draft` | `run_ai` (AI) hoặc `act` (lập tay) | `{action_type?, simulate?}` cho AI; `{manual:{action_type, amount_vnd, text}}` cho lập tay; `{action_type, rule_text}` để lưu nguyên đề xuất của rule, không gọi AI (người lập là hệ thống, số tiền do rule định). Header `Idempotency-Key`. | `201 {action, ai_run, finding_status}`; hành động lưu ở `PROPOSED`. Nội dung AI không qua kiểm tra thì trả `422 ai_draft_unavailable`, không gọi được AI thì trả `503 ai_draft_unavailable`, cả hai kèm `ai_run_id` và không làm đổi trạng thái hay mức ưu tiên của ca. Ca `MATCHED`/`WAIT` trả `409 no_action_needed`. Đã có hành động cùng loại đang xử lý thì trả `409 duplicate_action`. |

Ca `NEEDS_REVIEW` hoặc `needs_ai` (chứng từ mâu thuẫn): Investigator chạy trước để gợi ý nguyên nhân (`draft.suggested_cause`, chi tiết ở `draft.investigation`). Người duyệt vẫn là người kết luận.

### 2.4 Duyệt, làm ngoài app, theo dõi, đóng (sơ đồ 4, 5)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `GET /actions` | `view_actions` | `status?`, `limit`, `cursor` | `{data[action + allowed_decisions + allowed_outcomes], next_cursor, limit}` |
| `GET /actions/{id}` | `view_actions` | – | Hành động (mục 3.2) |
| `POST /actions/{id}/approve` | `act` | `{approver_id, decision: approve / reject / request_info, comment, text?}`. `text` là lời nhắn gửi đối tác đã được người duyệt sửa. `comment` bắt buộc khi reject hoặc request_info. Header `Idempotency-Key`. Gọi một lần cho mỗi người duyệt. | Hành động sau quyết định |
| `POST /actions/{id}/message` | `run_ai` (AI soạn) hoặc `act` (lưu chữ người viết) | `{text?}`. Chỉ dùng khi việc đã tạo xong và chưa làm. Bỏ trống `text`: AI soạn mẫu gửi đối tác. Có `text`: chỉ lưu, không gọi AI. Header `Idempotency-Key`. | Hành động sau khi lưu; số tiền, trạng thái và lượt duyệt không đổi. Việc chưa tạo xong hoặc đã làm: `409 wrong_state`. Tin gõ tay còn mã nội bộ: `422 internal_code_in_message`. AI lỗi: `ai_draft_unavailable`, việc giữ nguyên |
| `POST /actions/{id}/outcome` | `act` (owner, kế toán) | `{kind: executed / partner_reply / write_off, external_ref, note, reply?, amount_vnd?, remind_on?}`. `amount_vnd` không được quá số đã duyệt. Header `Idempotency-Key`. | `{action, write_off}` |

Máy trạng thái (`approvals/fsm.py`):

```
PROPOSED ─lượt 1─┬─ cần 1 người ─────────────► kiểm lại bằng rule ─┬─► APPROVED
                 └─ cần 2 người ─► REVIEWED ─lượt 2──────────────────┘   └─► CANCELLED (tiền đã về / trùng / đã khớp)
PROPOSED, REVIEWED ─reject─► REJECTED        ─request_info─► PROPOSED (xóa các lượt duyệt)
APPROVED ─executed (mã tham chiếu)─► COMPLETED_EXTERNALLY ─thấy đủ bằng chứng─► CLOSED
                                                          └─thấy một phần─► PARTLY_RECOVERED ─thấy đủ─► CLOSED
COMPLETED_EXTERNALLY, PARTLY_RECOVERED ─write_off─► hành động WRITE_OFF mới (PROPOSED, kế toán rồi chủ shop duyệt);
                                                    duyệt xong thì cả hai CLOSED
```

| Quy tắc | Chi tiết |
|---|---|
| Người lập (`maker`) | `agent:advisor` khi AI viết, user khi lập tay, `system:rule-engine` cho bút toán ghi nhận tiền về |
| Thứ tự duyệt | `approval_order` của shop, chọn khi thiết lập: `any` (mặc định) hoặc `accountant_first` |
| Lượt 1 | `any`: kế toán hoặc chủ shop, khác người lập. `accountant_first`: chủ shop chỉ ký lượt 1 khi shop không còn kế toán nào khác người lập, nhưng vẫn được từ chối hoặc yêu cầu bổ sung |
| Lượt 2 | chủ shop đã ký lượt 1: kế toán hoặc người duyệt thay. Kế toán đã ký lượt 1: `any` chỉ chủ shop (người duyệt thay ký được nếu chủ shop là người lập), `accountant_first` chủ shop hoặc người duyệt thay. Luôn khác người lập và người duyệt lượt 1 |
| Ghi lỗ (`WRITE_OFF`) | `any`: chủ shop và một người nữa, thứ tự nào cũng được. `accountant_first`: lượt 1 chỉ kế toán, lượt 2 chỉ chủ shop. Người lập được ký một lượt |
| Cần 2 người | `amount_vnd > 1.000.000` (từng hành động, BRD) hoặc thay đổi sổ (`LEDGER_FIX`, `LINK_CORRECTION`, `WRITE_OFF`, `RECEIPT_ENTRY`) |
| Agent, hệ thống | không được duyệt hay ghi kết quả |
| Bằng chứng đóng ca | đòi tiền (`CLAIM_*`, `PROVIDER_REQUEST`): báo có ngân hàng; hoàn tiền: bản ghi hoàn; sửa sổ: bút toán trong sổ. Phản hồi của đối tác chỉ được ghi lại, không tự đóng ca. |
| Tiền về | mỗi lần thấy báo có, hệ thống soạn `RECEIPT_ENTRY` (Nợ 112 / Có 131) chờ kế toán và chủ shop duyệt |
| App không làm | chuyển tiền, ghi sổ, gửi cho đối tác. Duyệt chỉ đổi trạng thái. |

### 2.5 AI và hỏi đáp

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /ai/{agent}/run`, `agent` là `investigator` hoặc `advisor` | `run_ai` | `{order_id, action_id?, simulate?}` | Lượt chạy `{run_id, agent, kind, prompt_version, provider, model, fields_sent[], attempts[{validation}], output (null nếu trượt), status: VALID / NEEDS_REVIEW / BLOCKED}`. Không tạo hành động. |
| `POST /findings/{id}/analysis` | `run_ai` | – | Chỉ đơn `needs_ai`, đơn khác trả 409 `no_analysis_needed`. Investigator rồi Advisor: `{order_id, status: VALID / UNAVAILABLE, note: {summary, next_step, evidence_refs[]} hoặc null, suggested_cause, investigation_run_id, advisor_run_id}`. Không tạo hành động. Đã có lời nhắn cho đúng số liệu này thì trả lại luôn, không gọi AI. |
| `GET /findings/{id}/analysis` | `view_orders` | – | Lời nhắn đã lưu, dạng như trên, không gọi AI. Chưa có, hoặc số liệu, prompt, model đã đổi: `{order_id, status: NONE, note: null}` |
| `GET /questions` | `view_orders` | – | `{usage: {limit, used, remaining, resets_at}, reads[{key, label, includes}]}`: lượt hỏi còn lại và nhóm dữ liệu chatbot được đọc |
| `POST /findings/{id}/questions` | `run_ai` | `{question (2–500 ký tự), conversation_id?}` | Hỏi về một đơn: `{turn_id, conversation_id, status, answer, order_ids[], looked_up[], tasks[], model, duration_ms, usage}`. `tasks[]`: việc chưa lập có `action_type` (nút Gửi đi duyệt), việc đã lập có `step` (nút Mở việc) |
| `POST /questions` | `run_ai` | như trên | Hỏi về cả shop, output như trên |

Hai endpoint hỏi đáp tách theo phạm vi: `/findings/{id}/questions` hỏi về đúng một đơn (ngữ cảnh là đơn đó), `/questions` hỏi về cả shop.

Hỏi đáp chỉ đọc: không lập đề xuất, không đổi trạng thái. Model chọn hàm tra cứu, backend trả số đã tính; câu trả lời được đối chiếu lại với các số đó. `status`: `ANSWERED` (qua kiểm tra) hoặc `SYSTEM_ONLY` (câu của model sai số liệu nên bị ẩn, `answer` là số của hệ thống). Gửi `Accept: text/event-stream` để nhận câu trả lời dần (SSE): `status` `{label}` là việc đang làm; `text` `{text}` là toàn bộ chữ được hiện tới lúc này, chỉ gồm các câu đã qua kiểm tra, chuỗi rỗng nghĩa là bỏ phần đã hiện; cuối cùng là `done` (giống output JSON) hoặc `error` `{status, code, detail}`. Lỗi trước khi bắt đầu (401, 403, 429…) vẫn là mã HTTP. Nhóm dữ liệu được đọc đặt bằng biến `CHAT_DATA`, hạn mức bằng `CHAT_DAILY_LIMIT`.

`simulate` chỉ dùng được khi `DEMO_MODE=1`, nhận một trong các giá trị `wrong_amount, executed_claim, foreign_record, pii_leak, bad_code`.

### 2.6 Kênh, consent, tài trợ vốn (sơ đồ 6)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /channels/recommend` | `channels` | `{merchant_id?}` | `{advice[{channel, decision KEEP/ADD/CHANGE, headline, reason, vpbank_product, vpbank_condition}], channels[{decision KEEP/CHANGE, rationale, metrics, vpbank_nearest, …}], additions[], vpbank_fee_note, …}`. `advice` là câu hiển thị cho từng kênh bán; `channels` là chi tiết từng đối tác. |
| `GET /rm/portfolio` | RM | – | `{merchants, shared, sample, revenue{last_vnd, prev_vnd}, statuses{stuck, down, ok}, moments{now, doing, watch}, inflow_vnd, elsewhere_vnd, by_group, rule, data[]}`. Shop chưa có consent `RM_VIEW` chỉ có tên, không có số và không nằm trong số cộng chung |
| `GET /rm/merchants/{id}` | `bank_view` (RM) | – | Hồ sơ tổng hợp: `revenue` 30 ngày gần nhất và 30 ngày liền trước (không gồm đơn hủy, trả lại), `status[]`, tiền đã về, tỷ lệ khớp, `moment`, `offers[{product, reasons[], stuck_vnd, now, stage, condition}]`, `financing`. Số tiền vướng làm tròn 100.000 ₫. `financing` chỉ có số khi shop có thêm consent `FINANCING`. Thiếu `RM_VIEW` thì `403 consent_missing` |
| `PUT /rm/merchants/{id}/leads/{product}` | `bank_view` (RM) | `{stage: NEW / CONTACTED / INTERESTED / PILOT / ACTIVE / DECLINED}` | Tiến độ tư vấn. Ghi nhật ký `BANK_LEAD_MOVED`, shop xem được. Dịch vụ không có trong gợi ý: `404 offer_unknown` |
| `POST /rm/merchants/{id}/offers` | `bank_view` (RM) | `{product, message (10–120 ký tự)}`. Header `Idempotency-Key` | `201` đề xuất. Lỗi 409: `offer_pending` (shop chưa trả lời), `offer_declined` (mới từ chối trong 30 ngày), `offer_limit` (3 đề xuất/shop/ngày), `sample_shop` |
| `GET /offers` | `offers` (chủ shop) | – | `{data[], unread}` |
| `POST /offers/read` | `offers` | – | Đánh dấu đã xem, trả về như `GET /offers` |
| `POST /offers/{id}/answer` | `offers` | `{answer: INTERESTED / DECLINED}`. Header `Idempotency-Key` | Đề xuất sau khi trả lời. Tiến độ tư vấn đổi theo. Không đăng ký dịch vụ |
| `GET /consent` | `consent` | – | `[consent]` |
| `POST /consent` | owner | `{purpose: FINANCING / RM_VIEW, scope?, days? (1–365)}`. Header `Idempotency-Key`. | `201` consent |
| `POST /consent/{id}/revoke` | owner | – | consent đã thu hồi. Mọi consent cùng mục đích còn hiệu lực cũng bị thu hồi |
| `GET /financing/verified-revenue` | `financing` | – | `{merchant_id, consent_id, currency, verified_received_vnd, in_transit_vnd, open_shortage_vnd}`; `verified_received_vnd` chỉ cộng các đơn đã khớp; thiếu consent thì trả `409 consent_missing` |

Consent: `{consent_id, merchant_id, purpose, scope, granted_by, granted_at, expires_at, revoked_at, status: AUTHORISED / REVOKED / EXPIRED, active}` (trạng thái theo cách gọi của Open Banking).

### 2.7 Audit, demo, kiểm thử

| Method, path | Quyền | Output |
|---|---|---|
| `GET /audit?subject=` | `audit` | `{data[{seq, ts, event_type, actor, merchant_id, subject_id, payload, hash}], next_cursor, limit}`, mới nhất trước |
| `GET /findings/{id}/trace` | `audit` | `{order_id, finding_id, steps[{seq, at, event_type, actor, subject_id, request_id, detail, ai_run?}], totals{ai_runs, ai_calls, ai_duration_ms, input_tokens, output_tokens}}`, cũ nhất trước. `ai_run.attempts[]` có thời gian, số token và kết quả từng mục kiểm tra; không có nội dung AI viết. Xem bằng giao diện tại `/trace` |
| `GET /audit/verify` | `audit` | `{ok, checked, broken_at}` |
| `POST /demo/audit/tamper` | `audit`, `DEMO_MODE=1` | Mô phỏng người có quyền DB sửa một dòng |
| `POST /demo/receipts` | `operate`, `DEMO_MODE=1` | `{order_id, kind: bank_credit / refund / journal, amount_vnd}`. Giả lập dữ liệu mới về và trả các hành động vừa đổi trạng thái |
| `POST /demo/reset` | `operate`, `DEMO_MODE=1` | Không có body. Xóa đề xuất, chữ ký, tiền giả lập, consent, file đã nhập, mức phí, các lần đối soát lại và cài đặt của shop để làm lại demo; giữ nguyên nhật ký. Trả `{merchant_id, removed_actions}` |
| `GET /scenarios` | `view_orders` | So kết quả rule với `data/scenarios/kich_ban_kiem_thu.csv` |
| `GET /dataset/root-causes` | không | Bảng tổng hợp toàn dataset của đội |

Sự kiện audit: `FINDING_GENERATED, AI_DRAFT, AI_VALIDATION_FAILED, APPROVAL_REQUESTED, APPROVAL_COMPLETED, CONSENT_RECORDED, ACTION_STATUS_CHANGED, ACCESS_DENIED, REQUEST_REJECTED, DEMO_RESET`. `ACTION_STATUS_CHANGED` kèm loại, số tiền và mã tham chiếu, nên đọc được cả khi đề xuất đã bị xóa.

### 2.8 Webhook của đối tác (mô phỏng)

Chỉ có khi chạy với `PARTNER_SIM=1`, không bật trên web. Định dạng theo tài liệu của từng bên, chi tiết ở `docs/data/partner-apis.md`.

| Method, path | Ai gửi | Kiểm nguồn | Xử lý |
|---|---|---|---|
| `POST /webhooks/sepay` | Ngân hàng báo tiền vào, qua SePay | HMAC-SHA256, header `X-SePay-Signature` | Khớp mã đơn trong nội dung chuyển khoản, cập nhật tiền đã về |
| `GET /webhooks/vnpay` | Cổng thanh toán báo kết quả | HMAC-SHA512, tham số `vnp_SecureHash` | Ghi nhận trạng thái giao dịch. Luôn trả HTTP 200 kèm `RspCode` theo quy ước của VNPAY |
| `POST /webhooks/ghn` | Hãng giao báo trạng thái và COD | Mã bí mật trong header | Ghi nhận lời báo. Chưa thấy tiền trong ngân hàng thì ca chưa đóng |

Đối tác gửi lại cùng một tin thì chỉ tin đầu có tác dụng, nhờ bảng `partner_events`.

Hai API để tự thử, cần đăng nhập: `POST /demo/partners/send` `{event, order_id, amount_vnd?, tamper?, times?}` đóng vai đối tác gửi tin, `GET /demo/partners/events` xem các tin đã nhận.

## 3. Đối tượng

### 3.1 Finding (`rules/evaluate.to_finding`)

`finding_id, merchant_id, order_id, status (MATCHED / WAIT / OPEN / NEEDS_REVIEW / DATA_MISSING), channel, method, provider, order_time, gmv_vnd, contractual_net_vnd, entitled_net_vnd, net_breakdown{…}, contract_id, sla_business_days, expected_payout_date, grace_end_date, recheck_date, days_overdue, received_vnd, in_transit_vnd, open_exposure_vnd (+ thiếu / − đang giữ thừa / 0), root_cause_code, category, is_exception, money_state, priority (P0/P1/P2/WAIT), owner, needs_ai, evidence_refs[], reasoning[], date_reasoning[], data_issues[], classifier, rule_version, cutoff_date, extra, currency`.

### 3.2 Action (`approvals/service.py`)

`action_id (ACT-<đơn>-<thứ tự>), finding_id, merchant_id, order_id, action_type, label, amount_vnd, currency, owner, recipient, required_approvals, priority, status, source (ai / manual / system), maker, maker_info, draft{text, kind, evidence_refs, assumptions, written_by, suggested_cause}, ai_run_id, approval_1, approval_2, rejection, info_requests[], cancel_reason{code, message}, outcome{external_ref, user_id, at, comment}, replies[], recovered_vnd, recovered_in_source_vnd, written_off_vnd, write_off_for, receipt_for, journal_lines[], history[], created_at, updated_at` + `allowed_decisions[]`, `allowed_outcomes[]` cho người gọi.

Nội dung do người dùng nhập (`comment`, `note`, `text`, `external_ref`) được che PII trước khi lưu và ghi audit.

## 4. Mã lỗi (`code`)

| HTTP | `code` | Khi nào |
|---|---|---|
| 400 | `merchant_required` | RM gọi API cần merchant mà không truyền |
| 400 | `idempotency_key_required`, `idempotency_key_invalid` | Thiếu hoặc sai dạng `Idempotency-Key` |
| 400 | `cursor_invalid` | `cursor` không đọc được |
| 401 | `unauthenticated`, `unknown_user` | Thiếu, sai hoặc hết hạn token; user không tồn tại |
| 403 | `role_forbidden` | Vai trò không có quyền, ngoài phạm vi người duyệt thứ hai, sai lượt duyệt |
| 403 | `cross_merchant` | Merchant, đơn hay hành động thuộc merchant khác |
| 403 | `consent_missing` | RM xem merchant chưa có consent `RM_VIEW` |
| 403 | `aggregate_only` | RM lọc `GET /overview`: lọc hẹp dần thì ra số của từng đơn |
| 403 | `approver_mismatch` | `approver_id` khác user đang đăng nhập |
| 403 | `agent_cannot_approve` | Agent hoặc hệ thống duyệt, ghi kết quả |
| 403 | `accountant_first` | Chủ shop duyệt trước khi kế toán duyệt, ở shop chọn kế toán luôn duyệt trước |
| 403 | `self_approval` | Người duyệt trùng người lập hoặc người duyệt lượt 1 |
| 404 | `not_found` | Không có đơn, finding, hành động, consent |
| 409 | `wrong_state` | Thao tác không hợp lệ với trạng thái hiện tại |
| 409 | `no_action_needed` | Lập đề xuất cho ca khớp hoặc đang chờ tiền trong hạn |
| 409 | `duplicate_action` | Đã có hành động cùng loại đang xử lý |
| 409 | `no_recommendation`, `nothing_to_write_off` | Rule không có đề xuất; đã thu đủ |
| 409 | `consent_missing` | Tài trợ vốn khi chưa có consent `FINANCING` |
| 422 | `invalid_input` | Sai schema (kèm `fields`) |
| 422 | `reason_required`, `reference_required` | Từ chối / yêu cầu bổ sung / xóa nợ thiếu lý do; ghi "đã làm" thiếu mã tham chiếu |
| 422 | `ai_draft_unavailable` | Nội dung AI không qua kiểm tra (kèm `ai_run_id`, `ai_status`) |
| 422 | `idempotency_key_reused` | Khóa đã dùng cho nội dung khác |
| 409 | `idempotency_in_progress` | Yêu cầu trước cùng khóa còn đang chạy; có `Retry-After` |
| 422 | `refund_over_limit`, `refund_amount_required` | Hoàn nhiều hơn số khách đã trả còn lại, hoặc số tiền bằng 0 |
| 422 | `amount_must_match` | Ghi "đã làm" một bút toán với số tiền khác số đã duyệt |
| 422 | `contact_invalid`, `name_invalid` | Mời nhân viên: số điện thoại sai dạng; tên có chứa số điện thoại hoặc email |
| 422 | `bad_request` | Chế độ mô phỏng không hợp lệ |
| 429 | `rate_limited` | Gọi AI quá 20 lần / 60 giây (kèm `Retry-After`) |
| 429 | `daily_limit` | Hết lượt hỏi đáp trong ngày (kèm `Retry-After`, `usage.resets_at`) |
| 500 | `internal_error` | Lỗi chưa lường trước. Gửi kèm `request_id` để tra log |
| 503 | `ai_draft_unavailable` | Không gọi được model |
| 503 | `ai_unavailable`, `chat_disabled` | Hỏi đáp: không gọi được model (không trừ lượt); chatbot đang tắt |

### 4.1 Lỗi dữ liệu (Sequence Diagram, bảng lỗi)

| Lỗi | Cách thể hiện |
|---|---|
| Thiếu file nguồn | Lỗi khởi động `missing_source_data:`; `POST /imports` liệt kê `missing_sources` |
| Không có hợp đồng, thiếu ngày hiệu lực, rail thẻ không hỗ trợ | `status = DATA_MISSING` cho riêng đơn đó, mã trong `data_issues` |
| Không có ngày payout | `expected_payout_date = null`, lý do trong `date_reasoning`; đơn này không bị tính là quá hạn |
| Mã cổng trỏ sai đơn | Cả hai đơn hiện ra; `ORDER_MAPPING_ERROR` hoặc `NEEDS_REVIEW` |
| Dòng nguồn trùng | Đếm một lần; `ingest_issues`, `POST /imports.duplicates_removed` |
| Khoản có không phải doanh thu | Để riêng ở `summary.non_revenue[]`, không gắn vào đơn |
| Thiếu người duyệt | Hành động đứng ở `PROPOSED` hoặc `REVIEWED` |
| AI quá thời gian hoặc không qua kiểm tra | Vẫn dùng kết quả của rule, trạng thái và mức ưu tiên không đổi |
| Thiếu consent | Không chia sẻ gì với VPBank |

## 5. Nhập dữ liệu, biểu phí, đối soát lại và cài đặt

Các API trong mục này đã chạy và có trên Swagger, dữ liệu lưu ở các bảng mục 9 của `docs/data/schema.md`. Shop lấy từ phiên đăng nhập nên đường dẫn không có `/merchants/{id}`.

Quyền: `view_settings` và `operate` dành cho chủ shop và kế toán; `edit_settings` chỉ chủ shop.

### 5.1 Nguồn dữ liệu và nhập file

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `GET /sources` | `view_settings` | – | `{data[{source_type, label, mode, partner_names[], status, last_synced_at, data_until, rows_imported, imports[], template[], simulated}]}` |
| `POST /sources/{source_type}/uploads` | `operate` | `{filename, content_base64, mapping?, fixes?, confirm}` | `confirm: false`: `200` bản xem trước, không lưu. `confirm: true`: `201` lần nhập, cần `Idempotency-Key` |
| `POST /sources/{source_type}/sync` | `operate` | – | Mốc `since` và số dòng mới. Chỉ lấy thay đổi từ lần đồng bộ thành công gần nhất |
| `PUT /settings/sources` | `edit_settings` | `{sources[{source_type, mode, partner_names[], status}]}` | Cách lấy dữ liệu đã lưu. Một nguồn nối được nhiều đối tác, ví dụ GHN và J&T |

`source_type`: `oms` phần mềm bán hàng, `bank` sao kê, `books` sổ kế toán, `gateway` cổng và ví, `carrier` hãng giao, `marketplace` sàn.

**Giới hạn:** file CSV hoặc XLSX, khoảng 3 MB và 5.000 dòng. **Kết nối API tới đối tác đang mô phỏng** (`simulated: true`), nên đồng bộ chưa kéo được dòng mới thật.

Xem trước một file sao kê:

```json
{
  "source_type": "bank", "file_name": "sao-ke.csv",
  "columns": ["Ngày giao dịch", "Số tiền vào", "Số tiền ra", "Nội dung", "Mã giao dịch"],
  "mapping": { "date": "Ngày giao dịch", "money_in": "Số tiền vào", "description": "Nội dung", "code": "Mã giao dịch" },
  "missing_fields": [],
  "examples": { "date": { "raw": "01/12/2026", "value": "2026-12-01" }, "money_in": { "raw": "418.460", "value": 418460 } },
  "rows_total": 1, "rows_new": 1, "rows_duplicate": 0, "rows_error": 0, "rows_matched": 1, "rows_outgoing": 0,
  "problems": [],
  "changes": [{ "order_id": "ORD-00047", "status_before": "OPEN", "status_after": "MATCHED", "received_after_vnd": 418460, "missing_after_vnd": 0 }]
}
```

- Nhập sao kê xong, các yêu cầu đòi tiền đang theo dõi của đơn đổi kết quả được cập nhật luôn: đủ tiền thì `CLOSED`, một phần thì `PARTLY_RECOVERED`, đề xuất ghi lỗ đang chờ duyệt bị hủy. Yêu cầu đã duyệt nhưng chưa gửi quay lại chờ duyệt theo số mới.
- `rows_outgoing`: số dòng tiền ra có nhắc mã đơn. Hệ thống không tự trừ vào đơn.
- Cột tự ghép theo tên. Ghép sai thì gửi lại kèm `mapping`; sửa tay dòng lỗi thì gửi kèm `fixes: {"14": {"money_in": "1.845.614"}}`.
- Một giao dịch chỉ ghi một lần. Dòng trùng nhận ra bằng mã giao dịch, không có mã thì bằng ngày, số tiền và nội dung.
- Nhập sao kê xong, hệ thống đối soát lại ngay với các mức phí chủ shop đã xác nhận. Nguồn khác chỉ lưu dòng đã nhập, chưa đổi kết quả (`affects_result: false`).

Lỗi: `422 file_unreadable`, `422 mapping_invalid`, `422 mapping_incomplete`, `409 nothing_to_import`, `409 source_not_connected`.

### 5.2 Đối soát lại

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /runs` | `operate` | `{date_from, date_to, scope: CHANGED / ALL, dry_run}` | `dry_run: true`: `200` số đơn sẽ chạy và bỏ qua, không ghi. `false`: `201` kết quả, cần `Idempotency-Key` |
| `GET /runs` | `view_settings` | `limit`, `cursor` | Các lần chạy, mới nhất trước |
| `GET /runs/{id}` | `view_settings` | – | Đơn có thay đổi: trạng thái, số tiền trước và sau, mức phí đã dùng |
| `GET /credits` | `view_settings` | – | Tiền về chưa rõ đơn (`unknown`) kèm các đơn đang thiếu đúng số tiền đó, và khoản người dùng đã gắn (`linked`). Chỉ gợi ý, không tự gắn |
| `POST /credits/{line_id}/link` | `operate` | `{order_id}` | Gắn khoản tiền vào đơn rồi đối soát lại. `409`: `already_linked`, `amount_mismatch`, `period_locked`. Cần `Idempotency-Key` |
| `POST /credits/{line_id}/unlink` | `operate` | – | Gỡ khoản gắn nhầm. `409`: `link_in_use` khi đơn đã có việc xử lý, `wrong_state`, `period_locked`. Cần `Idempotency-Key` |
| `GET /period` | `view_settings` | – | Ngày khóa, người khóa, số liệu khi khóa |
| `POST /period/lock` | `operate` | `{until, dry_run}` | `dry_run: true`: chỉ xem số liệu. `409`: `period_locked`, `fee_waiting`, `rerun_needed`. Khóa rồi thì nhập chứng từ, đổi biểu phí, đối soát lại trong kỳ đều bị từ chối |
| `POST /period/unlock` | `edit_settings` | `{reason}` | Chỉ chủ shop, ghi lý do vào nhật ký. `409`: `wrong_state` |

`CHANGED` chỉ lấy đơn mới, đơn chưa khớp và đơn có thay đổi phí. **Mỗi lần chạy tối đa 100 ngày.** Một shop chạy chưa tới một giây nên API trả kết quả ngay, không chạy nền.

```json
{ "date_from": "2026-09-01", "date_to": "2026-12-02", "scope": "CHANGED",
  "orders_total": 32, "orders_processed": 10, "orders_skipped": 22, "orders_unmatched": 10, "orders_fee_changed": 0, "need_action": 8 }
```

Lỗi: `422 date_range_invalid`, `422 date_range_too_long`, `409 nothing_to_run`.

**Lịch chạy:** rule chạy cho cả 2.400 đơn khi máy chủ khởi động, chạy lại cho một shop khi shop nhập sao kê hoặc bấm đối soát lại. Chưa có lịch tự chạy mỗi đêm vì kết nối đối tác đang mô phỏng.

### 5.3 Biểu phí

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `GET /contracts` | `view_settings` | – | Hợp đồng gốc và các mức phí shop đã nhập (`versions[]`): mức phí, ngày áp dụng, nguồn, người nhập, người xác nhận |
| `POST /contracts` | `operate` | `{base_contract_id, percent_bps?, fixed_fee_vnd?, commission_bps?, effective_from, effective_to?, source: CONTRACT / PARTNER_NOTICE / MANUAL, dry_run}` | `dry_run: true`: `200` số đơn bị ảnh hưởng. `false`: `201` mức phí mới. `effective_to` từ năm 2100 được hiểu là không có ngày kết thúc |
| `POST /contracts/confirm` | `edit_settings` | – | Chủ shop xác nhận biểu phí, gồm cả các mức kế toán vừa nhập |
| `POST /contracts/versions/{id}/void` | `edit_settings` | `{reason}` | Hủy một mức phí nhập sai, vẫn giữ trong lịch sử |

Kế toán nhập thì chờ chủ shop xác nhận; chủ shop nhập thì coi như đã xác nhận. **Kết quả các đơn chỉ đổi sau lần đối soát lại tiếp theo.** Không có API sửa hay xóa: đổi phí là thêm dòng mới, đơn cũ giữ mức phí của ngày phát sinh. Phí tính bằng điểm cơ bản, `150` là 1,5%.

Hai mức cùng ngày bắt đầu thì trả `409 fee_period_overlap` kèm `conflicts_with`. Mức mới bắt đầu sau một mức chưa có ngày kết thúc thì nối tiếp mức đó, không tính là trùng.

### 5.4 Tổng quan, kênh bán và cài đặt

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `GET /overview` | `view_aggregate` | `channel?`, `provider?`, `date_from?`, `date_to?` | `orders, matched, waiting, handled, need_action, match_rate, gmv_vnd, received_vnd, in_transit_vnd, missing_vnd, overdue_orders, overdue_vnd, by_channel[], online_only` |
| `GET /findings` | `view_orders` | thêm `channel`, `provider`, `date_from`, `date_to` | Danh sách đơn theo bộ lọc. `detail=true` có thêm `fee_check`: phí theo hợp đồng, phí đối tác đã trừ, phí đã ghi sổ |
| `GET /settings` | `view_settings` | – | Hạn mức duyệt, kênh đã thêm, nhân viên đã mời, nguồn dữ liệu, tình trạng thiết lập |
| `PUT /settings/approval` | `edit_settings` | `{single_approver_limit_vnd (1 đến 1.000.000), second_approver_invite_id?, approval_order? (any, accountant_first)}` | Áp dụng cho đề xuất lập sau đó; đề xuất đang chờ giữ số người duyệt cũ. Thứ tự duyệt áp dụng ngay |
| `PUT /settings/setup` | `edit_settings` | – | Đánh dấu đã thiết lập xong |
| `POST /channels` | `operate` | `{channel, data_source: oms / marketplace / file}` | `201`. Đã có thì `409 channel_exists` |
| `POST /staff/invitations` | `edit_settings` | `{name, contact, role: accountant / approver2 / viewer}` | `201`. Liên hệ chỉ lưu bản che và mã thay thế. Bản demo không gửi tin mời |
| `GET /tasks` | `view_settings` | – | Việc shop tự ghi, hạn gần trước. Không có số tiền, không qua duyệt, tách khỏi `/actions` |
| `POST /tasks` | `operate` | `{title, assignee: owner / accountant, due_on, order_id?}` | `201`. Che số điện thoại, email trong tên việc. Đơn của shop khác thì `422 order_unknown`; đủ 200 việc thì `409 too_many_tasks` |
| `PUT /tasks/{task_id}` | `operate` | `{status: TODO / WAITING / DONE}` | Đổi trạng thái, ghi nhật ký |
| `DELETE /tasks/{task_id}` | `operate` | – | Xóa việc, nhật ký vẫn giữ |

Khi không đặt `ONLINE_ONLY`, bản demo tính cả đơn tại quầy và tiền mặt. Ngoài chế độ demo, mặc định chỉ tính web và sàn. Đặt `ONLINE_ONLY=1` để giới hạn ở đơn trực tuyến, vẫn giữ ORD-00219 theo `case_orders` trong `GET /system`. Đặt `ONLINE_ONLY=0` để xem đủ các kênh.

### 5.5 Kế toán chấm câu trả lời của AI

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /ai/reviews` | `review_ai` (chủ shop, kế toán) | `{subject_type: chat / draft, subject_id, amounts_ok, cause_ok, evidence_ok, action_ok, note?}` | Lần chấm. Chấm lại thì thay lần trước của chính người đó |
| `GET /ai/reviews` | `review_ai` | – | Bốn câu hỏi, số câu đạt, các câu chưa đạt |

### 5.6 Nhật ký

Sự kiện thêm: `DATA_IMPORTED, SOURCE_SYNCED, SOURCE_CHANGED, FEE_VERSION_ADDED, FEE_SCHEDULE_CONFIRMED, FEE_VERSION_VOIDED, RUN_FINISHED, APPROVAL_SETTING_CHANGED, STAFF_INVITED, CHANNEL_ADDED, SETUP_COMPLETED, AI_REVIEWED, TASK_ADDED, TASK_MOVED, TASK_REMOVED`. Mỗi dòng có người thao tác, thời điểm, nội dung đổi và căn cứ. Thao tác chỉ xem không ghi.

### 5.7 Đối chiếu với tên trong bản góp ý

| Bản góp ý | API của đội | Trạng thái |
|---|---|---|
| `GET /sources`, `POST /sources/{id}/uploads`, `POST /sources/{id}/sync` | giữ tên, `{id}` là loại nguồn | Đang chạy, đồng bộ mô phỏng |
| `POST /runs`, `GET /runs/{id}` | giữ tên | Đang chạy |
| `GET /overview`, `GET /findings` (có lọc), `GET /findings/{id}` | giữ tên | Đang chạy |
| `GET /contracts`, `POST /contracts` | giữ tên | Đang chạy |
| `POST /findings/{id}/questions` | giữ tên | Đang chạy, có lượt còn lại và giờ mở lại |
| `POST /findings/{id}/proposals` | `POST /findings/{id}/draft` | Đang chạy |
| `POST /proposals/{id}/decisions` | `POST /actions/{id}/approve` | Đang chạy |

### 5.8 Tốc độ đo được

Đo bằng `scripts/do_tai.py` trên **một máy phát triển**: một tiến trình, Postgres trong Docker, không gọi AI. Đây không phải số của web thật, vì web còn thêm đường mạng tới Vercel và Supabase.

| Request | Request/giây | Trễ p95, 1 người dùng | Trễ p95, 10 người dùng | Trễ p95, 50 người dùng | Lỗi |
|---|---:|---:|---:|---:|---:|
| Tổng quan | 90 đến 96 | 18 ms | 143 ms | 700 ms | 0 |
| Danh sách đơn | 71 đến 77 | 21 ms | 193 ms | 825 ms | 0 |
| Chi tiết một đơn | 39 đến 43 | 37 ms | 331 ms | 2,3 giây | 0 |
| Xem trước file nhập | 7 đến 8 | 168 ms | 1,6 giây | 10,1 giây | 0 |
| Đối soát lại (có ghi) | 8 đến 11 | 170 ms | 1,2 giây | 9,0 giây | 0 |

Giới hạn theo người dùng: AI 20 lượt mỗi phút; hỏi đáp 30 lượt mỗi ngày, hết lượt thì `429` kèm giờ mở lại.

## 6. Cần mentor góp ý

1. **Tên API:** nên đổi `draft` thành `proposals` và `approve` thành `decisions` cho giống bản góp ý, hay giữ tên đang chạy?
2. **Shop trong đường dẫn:** đội lấy shop từ phiên đăng nhập để không gọi nhầm sang shop khác. Có cần thêm `/merchants/{id}` cho RM và kế toán làm nhiều shop không?
3. **Đổi phí:** kế toán nhập, chủ shop xác nhận, rồi đối soát lại mới đổi kết quả. Với shop nhỏ có rườm rà không?
4. **Khoảng ngày đối soát:** đang giới hạn 100 ngày một lần chạy, đủ phủ dữ liệu từ 01/09 đến 02/12. Có hợp lý không?
5. **Lịch đồng bộ:** khi có kết nối thật, đề xuất tự đồng bộ mỗi đêm và có nút đồng bộ ngay. Như vậy có đủ với shop bán nhiều kênh không?
6. **Người duyệt:** shop chọn khi thiết lập. Mặc định kế toán hoặc chủ shop duyệt trước đều được; việc cần hai người luôn có chủ shop.
