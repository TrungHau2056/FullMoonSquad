# API Specification v1 – Revenue Assurance Agent

> Nguồn sự thật: `backend/app/api/main.py` (route), `backend/app/api/http.py` (quy ước HTTP), `backend/app/api/security.py`
> (gateway, RBAC), `backend/app/approvals/` (vòng đời hành động, consent). Luồng nghiệp vụ: `docs/tech/Sequence_Diagram.md`.
> Base URL local: `http://127.0.0.1:8000/api/v1`. OpenAPI tự sinh: `GET /api/v1/docs`, `GET /api/v1/openapi.json`.

## 1. Quy ước chung

| Mục | Quy ước | Chuẩn tham chiếu |
|---|---|---|
| Phiên bản | Mọi đường dưới `/api/v1`. Thay đổi phá vỡ sẽ sang `/api/v2`. | |
| Xác thực | `Authorization: Bearer <access_token>`; token lấy từ `POST /auth/login`, sống 8 giờ. Prototype đăng nhập bằng user mẫu; OAuth 2.0 / OIDC ở roadmap. 401 kèm `WWW-Authenticate: Bearer`. | RFC 6750 |
| Merchant | Merchant dùng thật luôn lấy từ phiên. `merchant_id` trong body hoặc header `X-Merchant-Id` chỉ để đối chiếu: lệch thì `403 cross_merchant` và ghi audit. RM phải truyền merchant, và merchant đó phải có consent `RM_VIEW` còn hiệu lực. | |
| Lỗi | Problem Details, `Content-Type: application/problem+json`: `{type, title, status, detail, instance, code, request_id, …}`. `type` = `urn:fullmoonsquad:problem:<code>`; `code` để máy đọc; `detail` tiếng Việt cho người đọc. Lỗi schema thêm `fields`; lỗi AI thêm `ai_run_id`, `ai_status`. | RFC 9457 |
| Truy vết | Gửi `X-Request-ID` (≤ 64 ký tự `A-Za-z0-9._:-`) thì được trả lại; không gửi hoặc sai dạng thì server tự sinh. `traceparent` được trả lại nguyên vẹn. | W3C Trace Context |
| Ghi an toàn khi gửi lại | Bắt buộc header `Idempotency-Key` (8–128 ký tự) trên `POST /findings/{id}/draft`, `/actions/{id}/approve`, `/actions/{id}/outcome`, `POST /consent`. Cùng user + cùng khóa + cùng nội dung → trả lại đúng response cũ, header `Idempotent-Replayed: true`, không làm lại. Cùng khóa nhưng khác nội dung → `422 idempotency_key_reused`. Thiếu khóa → `400 idempotency_key_required`. Chỉ lưu response thành công. | IETF draft-ietf-httpapi-idempotency-key-header |
| Danh sách | `GET /findings`, `/actions`, `/audit` trả `{data[], next_cursor, limit}`; tham số `limit` (1–200, mặc định 50) và `cursor` (chuỗi mờ, lấy từ `next_cursor`). Phân trang theo khóa sắp xếp nên ổn định khi dữ liệu đổi giữa hai trang. | |
| Tiền | Số nguyên VND (ISO 4217 không có chữ số thập phân), tên trường kết thúc `_vnd`; tài nguyên có `currency: "VND"`. | ISO 4217 |
| Thời gian | Ngày `YYYY-MM-DD`; thời điểm ISO 8601 có múi giờ `+07:00`. | ISO 8601 / RFC 3339 |
| Mã | `merchant_id` khớp `^MCH-\d{3}$`; `order_id` khớp `^ORD-[A-Z0-9]{4,6}$`. | |
| Gọi quá nhiều | AI (`run_ai`): 20 lượt / 60 giây / user → `429 rate_limited` kèm `Retry-After: 60`. | RFC 9110 |
| Đường công khai | `GET /health`, `GET /auth/users`, `POST /auth/login`, `GET /system`, `GET /dataset/root-causes`, `/docs`, `/openapi.json`. | |

Tên trường sao kê theo thuật ngữ ISO 20022 (`end_to_end_id`, `value_date`, `booking_date`); số tài khoản kế toán (112, 131, 511, 642…) theo `reference/chart_of_accounts.csv` của BTC. Việc đối chiếu với Thông tư 64/2024/TT-NHNN (Open API ngân hàng) do An Nguyên kiểm.

### 1.1 Thứ tự kiểm ở gateway

Trượt bước nào thì dừng và ghi audit.

| Thứ tự | Bước | Ở đâu | Lỗi | Audit |
|---|---|---|---|---|
| 1 | Xác thực, chạy trong middleware **trước khi đọc body** | `main.authenticate_first` | `401 unauthenticated` | `ACCESS_DENIED` |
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
| `view_orders`, `view_actions`, `audit` | ✔ | ✔ | ✔ chỉ ca cần 2 người duyệt | | |
| `view_aggregate` | ✔ | ✔ | ✔ | ✔ chỉ số tổng hợp | |
| `act` (duyệt, ghi kết quả, lập tay) | ✔ | ✔ | ✔ chỉ duyệt lượt 2 | | qua RBAC nhưng luôn bị chặn `agent_cannot_approve` |
| `run_ai` (AI viết bản nháp, giải thích) | ✔ | ✔ | ✔ chỉ xem giải thích | | |
| `consent` | ✔ cấp, thu hồi | xem | xem | | |
| `channels` | ✔ | ✔ | | ✔ | |
| `financing` | ✔ | | | ✔ cần consent `FINANCING` | |

User mẫu: `u-018-owner`, `u-018-acct`, `u-018-appr2` (MCH-018); tương tự cho MCH-011, MCH-015; `u-rm`; `svc-agent`.

## 2. Endpoint

### 2.1 Phiên và hệ thống

| Method, path | Token | Input | Output |
|---|---|---|---|
| `GET /health` | không | – | `{status:"ok"}` |
| `GET /auth/users` | không | – | `[ {user_id, name, role, role_label, merchant_id} ]` (chỉ cho prototype) |
| `POST /auth/login` | không | `{user_id}` | `{access_token, token_type:"Bearer", user_id, name, role, role_label, merchant_id}` |
| `GET /me` | có | – | `{user_id, name, role, role_label, merchant_id}` |
| `GET /system` | không | – | `{api_version, rule_version, demo_mode, data_dir, data_label, cutoff_date, currency, timezone, ingest, ingest_issues, llm{provider, model}, fault_modes, agents}` |
| `GET /rm/merchants` | RM | – | `[ {merchant_id, trade_name, business_type, shared} ]` |

### 2.2 Nạp dữ liệu và đối soát (Sequence Diagram, sơ đồ 2)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /imports` | `view_orders` | `{merchant_id?}` | `{merchant_id, source, tables{bảng: số dòng}, missing_sources[], duplicates_removed, issues[]}`. Prototype nạp dữ liệu từ `DATA_DIR` lúc khởi động (che PII, bỏ dòng trùng); endpoint này báo cáo bộ nguồn của merchant. Upload file thật ở roadmap. |
| `POST /reconcile/merchant` | `view_aggregate` | `{merchant_id?, cut_off?}` (`cutoff` cũng nhận) | owner/kế toán: `{merchant, summary, channels, recommendation, batch_checks, cutoff_date, rule_version, currency, queue[], status_counts{MATCHED, WAIT, OPEN, NEEDS_REVIEW, DATA_MISSING}, view:"full", pending_actions}`; approver2: `queue` lọc, `view:"second_approval"`; RM: chỉ số tổng hợp, `queue:null`, `view:"aggregate"`. `cut_off` khác 02/12/2026 thì tính lại chỉ để xem (`what_if: true`), không ghi gì. |
| `POST /reconcile/order` | `view_orders` | `{order_id, merchant_id?}` | `{finding (mục 3), actions[], records{…bản ghi nguồn, cột người mua đã che, tài khoản đối ứng chỉ hiện 4 số cuối}, ai_runs[], audit[]}` |

### 2.3 Xem ca, lập đề xuất (sơ đồ 3)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `GET /findings` | `view_orders` | `status?`, `priority?`, `limit`, `cursor` | `{data[finding rút gọn + status], next_cursor, limit}`, P0 lên đầu |
| `GET /findings/{id}` | `view_orders` | `id` = `finding_id` hoặc `order_id` | Finding đầy đủ + `status` + `recommended_actions[]` (hành động rule đề xuất, chưa lưu) |
| `POST /findings/{id}/draft` | `run_ai` (AI) hoặc `act` (lập tay) | `{action_type?, simulate?}` cho AI; `{manual:{action_type, amount_vnd, text}}` cho lập tay. Header `Idempotency-Key`. | `201 {action, ai_run, finding_status}`; hành động lưu ở `PROPOSED`. AI trượt kiểm tra → `422 ai_draft_unavailable`; AI không trả lời → `503 ai_draft_unavailable`, cả hai kèm `ai_run_id`; trạng thái và ưu tiên của rule giữ nguyên. Ca `MATCHED`/`WAIT` → `409 no_action_needed`. Đã có hành động cùng loại đang xử lý → `409 duplicate_action`. |

Ca `NEEDS_REVIEW` hoặc `needs_ai` (chứng từ mâu thuẫn): Investigator chạy trước, gợi ý nguyên nhân (`draft.suggested_cause`), không bao giờ là kết luận cuối.

### 2.4 Duyệt, làm ngoài app, theo dõi, đóng (sơ đồ 4, 5)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `GET /actions` | `view_actions` | `status?`, `limit`, `cursor` | `{data[action + allowed_decisions + allowed_outcomes], next_cursor, limit}` |
| `GET /actions/{id}` | `view_actions` | – | Hành động (mục 3.2) |
| `POST /actions/{id}/approve` | `act` | `{approver_id, decision: approve / reject / request_info, comment}`. `comment` bắt buộc khi reject hoặc request_info. Header `Idempotency-Key`. Gọi một lần cho mỗi người duyệt. | Hành động sau quyết định |
| `POST /actions/{id}/outcome` | `act` (owner, kế toán) | `{kind: executed / partner_reply / write_off, external_ref, note, reply?}`. Header `Idempotency-Key`. | `{action, write_off}` |

Máy trạng thái (`approvals/fsm.py`):

```
PROPOSED ─lượt 1─┬─ cần 1 người ─────────────► kiểm lại bằng rule ─┬─► APPROVED
                 └─ cần 2 người ─► REVIEWED ─lượt 2──────────────────┘   └─► CANCELLED (tiền đã về / trùng / đã khớp)
PROPOSED, REVIEWED ─reject─► REJECTED        ─request_info─► PROPOSED (xóa các lượt duyệt)
APPROVED ─executed (mã tham chiếu)─► COMPLETED_EXTERNALLY ─thấy đủ bằng chứng─► CLOSED
                                                          └─thấy một phần─► PARTLY_RECOVERED ─thấy đủ─► CLOSED
COMPLETED_EXTERNALLY, PARTLY_RECOVERED ─write_off─► hành động WRITE_OFF mới (PROPOSED, 2 người duyệt);
                                                    duyệt xong thì cả hai CLOSED
```

| Quy tắc | Chi tiết |
|---|---|
| Người lập (`maker`) | `agent:advisor` khi AI viết, user khi lập tay, `system:rule-engine` cho bút toán ghi nhận tiền về |
| Lượt 1 | kế toán hoặc chủ shop, khác người lập |
| Lượt 2 | chủ shop hoặc người duyệt thứ hai, khác người lập và người duyệt lượt 1 |
| Cần 2 người | `amount_vnd > 1.000.000` (từng hành động, BRD) hoặc thay đổi sổ (`LEDGER_FIX`, `LINK_CORRECTION`, `WRITE_OFF`, `RECEIPT_ENTRY`) |
| Agent, hệ thống | không bao giờ duyệt hay ghi kết quả |
| Bằng chứng đóng ca | đòi tiền (`CLAIM_*`, `PROVIDER_REQUEST`): báo có ngân hàng; hoàn tiền: bản ghi hoàn; sửa sổ: bút toán trong sổ. Phản hồi của đối tác chỉ được ghi lại, không tự đóng ca. |
| Tiền về | mỗi lần thấy báo có, hệ thống soạn `RECEIPT_ENTRY` (Nợ 112 / Có 131) chờ kế toán và chủ shop duyệt |
| App không làm | chuyển tiền, ghi sổ, gửi cho đối tác. Duyệt chỉ đổi trạng thái. |

### 2.5 AI riêng lẻ

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /ai/{agent}/run`, `agent ∈ investigator, advisor` | `run_ai` | `{order_id, action_id?, simulate?}` | Lượt chạy `{run_id, agent, kind, prompt_version, provider, model, fields_sent[], attempts[{validation}], output (null nếu trượt), status: VALID / NEEDS_REVIEW / BLOCKED}`. Không tạo hành động. |

`simulate` (chỉ `DEMO_MODE=1`) ∈ `wrong_amount, executed_claim, foreign_record, pii_leak, bad_code`.

### 2.6 Kênh, consent, tài trợ vốn (sơ đồ 6)

| Method, path | Quyền | Input | Output |
|---|---|---|---|
| `POST /channels/recommend` | `channels` | `{merchant_id?}` | `{channels[{decision KEEP/CHANGE, rationale, metrics, vpbank_nearest, …}], additions[], vpbank_fee_note, …}` |
| `GET /consent` | `consent` | – | `[consent]` |
| `POST /consent` | owner | `{purpose: FINANCING / RM_VIEW, scope?, days? (1–365)}`. Header `Idempotency-Key`. | `201` consent |
| `POST /consent/{id}/revoke` | owner | – | consent đã thu hồi |
| `GET /financing/verified-revenue` | `financing` | – | `{merchant_id, consent_id, currency, verified_received_vnd, in_transit_vnd, open_shortage_vnd}`; thiếu consent → `409 consent_missing` |

Consent: `{consent_id, merchant_id, purpose, scope, granted_by, granted_at, expires_at, revoked_at, status: AUTHORISED / REVOKED / EXPIRED, active}` (trạng thái theo cách gọi của Open Banking).

### 2.7 Audit, demo, kiểm thử

| Method, path | Quyền | Output |
|---|---|---|
| `GET /audit?subject=` | `audit` | `{data[{seq, ts, event_type, actor, merchant_id, subject_id, payload, hash}], next_cursor, limit}`, mới nhất trước |
| `GET /audit/verify` | `audit` | `{ok, checked, broken_at}` |
| `POST /demo/audit/tamper` | `audit`, `DEMO_MODE=1` | Mô phỏng người có quyền DB sửa một dòng |
| `POST /demo/receipts` | `act`, `DEMO_MODE=1` | `{order_id, kind: bank_credit / refund / journal, amount_vnd}` → giả lập dữ liệu mới về, trả các hành động đổi trạng thái |
| `GET /scenarios` | `view_orders` | So kết quả rule với `data/scenarios/kich_ban_kiem_thu.csv` |
| `GET /dataset/root-causes` | không | Bảng tổng hợp toàn dataset của đội |

Sự kiện audit: `FINDING_GENERATED, AI_DRAFT, AI_VALIDATION_FAILED, APPROVAL_REQUESTED, APPROVAL_COMPLETED, CONSENT_RECORDED, ACTION_STATUS_CHANGED, ACCESS_DENIED, REQUEST_REJECTED`.

## 3. Đối tượng

### 3.1 Finding (`rules/evaluate.to_finding`)

`finding_id, merchant_id, order_id, status (MATCHED / WAIT / OPEN / NEEDS_REVIEW / DATA_MISSING), channel, method, provider, order_time, gmv_vnd, contractual_net_vnd, entitled_net_vnd, net_breakdown{…}, contract_id, sla_business_days, expected_payout_date, grace_end_date, recheck_date, days_overdue, received_vnd, in_transit_vnd, open_exposure_vnd (+ thiếu / − đang giữ thừa / 0), root_cause_code, category, is_exception, money_state, priority (P0/P1/P2/WAIT), owner, needs_ai, evidence_refs[], reasoning[], date_reasoning[], data_issues[], classifier, rule_version, cutoff_date, extra, currency`.

### 3.2 Action (`approvals/service.py`)

`action_id (ACT-<đơn>-<thứ tự>), finding_id, merchant_id, order_id, action_type, label, amount_vnd, currency, owner, recipient, required_approvals, priority, status, source (ai / manual / system), maker, maker_info, draft{text, kind, evidence_refs, assumptions, written_by, suggested_cause}, ai_run_id, approval_1, approval_2, rejection, info_requests[], cancel_reason{code, message}, outcome{external_ref, user_id, at, comment}, replies[], recovered_vnd, written_off_vnd, write_off_for, receipt_for, journal_lines[], history[], created_at, updated_at` + `allowed_decisions[]`, `allowed_outcomes[]` cho người gọi.

Mọi chữ do người nhập (`comment`, `note`, `text`, `external_ref`) được che PII trước khi lưu và ghi audit.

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
| 403 | `approver_mismatch` | `approver_id` khác user đang đăng nhập |
| 403 | `agent_cannot_approve` | Agent hoặc hệ thống duyệt, ghi kết quả |
| 403 | `self_approval` | Người duyệt trùng người lập hoặc người duyệt lượt 1 |
| 404 | `not_found` | Không có đơn, finding, hành động, consent |
| 409 | `wrong_state` | Thao tác không hợp lệ với trạng thái hiện tại |
| 409 | `no_action_needed` | Lập đề xuất cho ca khớp hoặc đang chờ tiền trong hạn |
| 409 | `duplicate_action` | Đã có hành động cùng loại đang xử lý |
| 409 | `no_recommendation`, `nothing_to_write_off` | Rule không có đề xuất; đã thu đủ |
| 409 | `consent_missing` | Tài trợ vốn khi chưa có consent `FINANCING` |
| 422 | `invalid_input` | Sai schema (kèm `fields`) |
| 422 | `reason_required`, `reference_required` | Từ chối / yêu cầu bổ sung / xóa nợ thiếu lý do; ghi "đã làm" thiếu mã tham chiếu |
| 422 | `ai_draft_unavailable` | AI trượt kiểm tra (kèm `ai_run_id`, `ai_status`) |
| 422 | `idempotency_key_reused` | Khóa đã dùng cho nội dung khác |
| 422 | `bad_request` | Chế độ mô phỏng không hợp lệ |
| 429 | `rate_limited` | Gọi AI quá 20 lần / 60 giây (kèm `Retry-After`) |
| 503 | `ai_draft_unavailable` | Không gọi được model |

### 4.1 Lỗi dữ liệu (Sequence Diagram, bảng lỗi)

| Lỗi | Cách thể hiện |
|---|---|
| Thiếu file nguồn | Lỗi khởi động `missing_source_data:`; `POST /imports` liệt kê `missing_sources` |
| Không có hợp đồng, thiếu ngày hiệu lực, rail thẻ không hỗ trợ | `status = DATA_MISSING` cho riêng đơn đó, mã trong `data_issues` |
| Không có ngày payout | `expected_payout_date = null`, lý do trong `date_reasoning`; đơn không bao giờ bị coi là quá hạn |
| Mã cổng trỏ sai đơn | Cả hai đơn hiện ra; `ORDER_MAPPING_ERROR` hoặc `NEEDS_REVIEW` |
| Dòng nguồn trùng | Đếm một lần; `ingest_issues`, `POST /imports.duplicates_removed` |
| Khoản có không phải doanh thu | Để riêng ở `summary.non_revenue[]`, không gắn vào đơn |
| Thiếu người duyệt | Hành động đứng ở `PROPOSED` hoặc `REVIEWED` |
| AI hết giờ hoặc trượt kiểm tra | Chỉ còn kết quả rule; trạng thái, ưu tiên giữ nguyên |
| Thiếu consent | Không chia sẻ gì với VPBank |
