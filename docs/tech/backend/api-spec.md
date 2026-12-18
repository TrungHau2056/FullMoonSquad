# API Specification – Revenue Assurance Agent (MVP)

> Deliverable 7. Nguồn sự thật: `backend/app/api/main.py` (route, middleware), `backend/app/api/security.py` (gateway, RBAC),
> `backend/app/approvals/` (maker-checker, consent). Base URL khi chạy local: `http://127.0.0.1:8000`.
> Frontend gọi qua proxy Vite `/api → http://127.0.0.1:8000` (`frontend/vite.config.ts`).
> Tài liệu tự sinh của FastAPI: `GET /docs` (Swagger) và `GET /openapi.json`.

## 1. Quy ước chung

| Mục | Quy ước |
|---|---|
| Xác thực | `Authorization: Bearer <token>`; token lấy từ `POST /api/auth/login`, sống 8 giờ (`TOKEN_TTL_S`), lưu trong bộ nhớ tiến trình (khởi động lại là mất). |
| Merchant | **Merchant dùng thật luôn lấy từ phiên.** `merchant_id` trong body hoặc header `X-Merchant-Id` **chỉ để đối chiếu**: lệch với phiên thì `403 cross_merchant` và ghi audit `ACCESS_DENIED`. Riêng RM (không gắn merchant) phải truyền merchant qua body hoặc header, và merchant đó phải có consent `RM_VIEW` còn hiệu lực. |
| Tiền, ngày | Số tiền là VND nguyên (`int`). Ngày ISO `YYYY-MM-DD`; thời điểm ISO có múi giờ `+07:00`. |
| Mã | `merchant_id` khớp `^MCH-\d{3}$`; `order_id` khớp `^ORD-[A-Z0-9]{4,6}$`. |
| Lỗi | Mọi lỗi (kể cả schema) có dạng `{"detail": {"code": "<mã>", "message": "<tiếng Việt>"}}`; lỗi schema thêm `"fields": ["body.order_id", …]`. |
| Đường công khai | `GET /api/auth/users`, `POST /api/auth/login`, `GET /api/system`, `GET /api/dataset/root-causes` (`PUBLIC_PATHS`). Mọi đường `/api/*` khác cần token. |

### 1.1 Thứ tự kiểm ở gateway (như code đang chạy)

Trượt bước nào thì dừng và ghi audit.

| Thứ tự | Bước (đánh số theo spec 9.4) | Ở đâu | Lỗi | Audit |
|---|---|---|---|---|
| 1 | **1. Xác thực** token có, còn hạn – chạy trong middleware `authenticate_first`, **trước khi đọc body** | `api/main.py` | `401 unauthenticated` | `ACCESS_DENIED` (actor `anonymous`, reason `unauthenticated`) |
| 2 | **5. Kiểm đầu vào** bằng pydantic model của route (pattern mã, độ dài, `Literal`, khoảng số) | handler `RequestValidationError` | `422 invalid_input` + `fields` | `REQUEST_REJECTED` (reason `invalid_input`, path, method, tên trường; không ghi giá trị) |
| 3 | **3. RBAC** theo `PERMISSIONS` (mục 1.2) | `Gate.check` | `403 role_forbidden` | `ACCESS_DENIED` |
| 4 | **2. Cô lập merchant**: owner/kế toán/duyệt 2 chỉ dùng merchant của phiên; RM phải chọn merchant (`400 merchant_required`) có consent `RM_VIEW` (`403 consent_missing`) | `Gate.check` | `403 cross_merchant` | `ACCESS_DENIED` (trừ `400 merchant_required`) |
| 5 | **6. Giới hạn tần suất**, chỉ quyền `run_ai`: 20 lượt / 60 giây / user | `Gate.check` | `429 rate_limited` | `ACCESS_DENIED` |
| 6 | **4. Quy tắc nghiệp vụ**: phạm vi người duyệt cấp 2, đơn thuộc merchant khác, maker-checker, consent mục đích | route, `approvals/` | mục 3 | `ACCESS_DENIED` cho đơn khác merchant, ngoài phạm vi approver2 và mọi từ chối của state machine; lỗi consent (`role_forbidden`, `consent_missing` 409) chỉ trả lỗi |

Sau bước 4, mọi truy vấn dữ liệu đi qua `db.MerchantScope(conn, p.merchant_id)`.

### 1.2 Vai trò và quyền (`PERMISSIONS` trong `security.py`)

| Quyền | owner (Chủ shop) | accountant (Kế toán) | approver2 (Duyệt cấp 2) | rm (RM VPBank) | agent (tài khoản kỹ thuật) |
|---|:-:|:-:|:-:|:-:|:-:|
| `view_orders` | ✔ | ✔ | ✔ (chỉ ca cần 2 người duyệt) | | |
| `view_aggregate` | ✔ | ✔ | ✔ | ✔ (chỉ số tổng hợp) | |
| `view_actions` | ✔ | ✔ | ✔ (chỉ ca cần 2 người duyệt) | | |
| `act` | ✔ | ✔ | ✔ | | ✔ qua RBAC nhưng **luôn bị state machine chặn** (`agent_cannot_approve`) |
| `run_ai` | ✔ | ✔ | ✔ (chỉ ca cần 2 người duyệt) | | |
| `consent` | ✔ | ✔ (chỉ xem) | ✔ (chỉ xem) | | |
| `channels` | ✔ | ✔ | | ✔ | |
| `financing` | ✔ | | | ✔ | |
| `audit` | ✔ | ✔ | ✔ (chỉ sự kiện của ca cần 2 người duyệt) | | |

**Phạm vi người duyệt cấp 2** (`_approver2_scope`): chỉ các đơn có ít nhất một hành động `required_approvals = 2`. Danh sách (`/api/orders`, `/api/actions`, `/api/audit`, `/api/mock/inbox`, `queue` của `/api/reconcile/merchant` với `view = "second_approval"`) được lọc; mở đơn ngoài phạm vi ở `/api/reconcile/order`, `/api/findings/{id}`, `/api/ai/{agent}/run` → `403 role_forbidden`.

User mẫu (đăng nhập giả lập): `u-018-owner`, `u-018-acct`, `u-018-appr2` (MCH-018); `u-011-owner`, `u-011-acct`, `u-011-appr2` (MCH-011); `u-015-owner`, `u-015-acct`, `u-015-appr2` (MCH-015); `u-rm`; `svc-agent`.

## 2. Endpoint

### 2.1 Phiên và hệ thống

| Method, path | Token | Input | Output | Lỗi |
|---|---|---|---|---|
| `GET /api/auth/users` | không | – | `[ {user_id, name, role, role_label, merchant_id} ]` (chỉ cho prototype) | – |
| `POST /api/auth/login` | không | `{user_id}` (≤ 40 ký tự) | `{token, user_id, name, role, role_label, merchant_id}` | `401 unknown_user`, `422 invalid_input` |
| `GET /api/me` | có | – | `{user_id, name, role, role_label, merchant_id}` | 401 |
| `GET /api/system` | không | – | `{rule_version, demo_mode, data_dir, data_label, ingest{bảng: số dòng}, ingest_issues[{code, source_table, rows}] (chỉ đếm, không lộ mã bản ghi hay merchant), llm{provider, model}, fault_modes, agents{tên: {prompt_version, external_output, allowed_fields, reads_free_text}}}` | – |
| `GET /api/dataset/root-causes` | không | – | Bảng `data/analysis/A2_3_RootCause.csv` của đội (tổng hợp toàn dataset, không có dữ liệu merchant cụ thể) | – (`[]` nếu thiếu file) |
| `GET /api/rm/merchants` | có, chỉ RM | – | `[ {merchant_id, trade_name, business_type, shared} ]` (`shared` = có consent `RM_VIEW`) | `403 role_forbidden` (có audit) |

### 2.2 Đối soát

| Method, path | Quyền | Input | Output | Lỗi |
|---|---|---|---|---|
| `POST /api/reconcile/merchant` | `view_aggregate` | `{merchant_id?, cutoff?}` | owner/kế toán: `{merchant, summary, channels, recommendation, batch_checks, cutoff_date, rule_version, queue[], view:"full", pending_actions}`; approver2: như trên nhưng `queue` lọc, `view:"second_approval"`; RM: `{merchant, summary (bỏ non_revenue), channels, recommendation, cutoff_date, queue:null, view:"aggregate"}` | 400, 403, `422 invalid_input` |
| `GET /api/orders` | `view_orders` | header `X-Merchant-Id?` | Finding rút gọn của mọi đơn trong merchant phiên | 403 |
| `POST /api/reconcile/order` | `view_orders` | `{order_id, merchant_id?}` | `{finding, actions[] (+allowed_events cho người gọi), records{sales_orders (cột buyer_* hiện "Đã che"), payments, cod_shipments, settlement_lines, settlements, bank_statement (counterparty_account chỉ hiện "••••" + 4 ký tự cuối), gl_journal, merchant_provider_contracts, ops_tickets}, ai_runs[], audit[]}` | `403 cross_merchant` (đơn thuộc merchant khác, có audit), `403 role_forbidden` (ngoài phạm vi approver2), `404 not_found` |
| `GET /api/findings/{finding_id}` | `view_orders` | `finding_id` hoặc `order_id` | Finding đầy đủ (mục 2.6) | như trên |
| `POST /api/channels/recommend` | `channels` | `{merchant_id?}` | `{merchant_id, trade_name, channels[{channel, provider, method, decision KEEP/CHANGE, rationale, metrics, vpbank_nearest, vpbank_conditions}], additions[{decision:"ADD", option, rationale, vpbank_nearest, vpbank_conditions}], vpbank_fee_note, vpbank_sources, vpbank_checked, label}` | 400, 403 |

**What-if theo ngày chốt:** `cutoff` khác `2026-12-02` thì `POST /api/reconcile/merchant` tính lại bằng rule (hàm thuần) chỉ để xem: **không ghi** finding, hành động hay audit; response có thêm `what_if: true`. Ngày không hợp lệ → `422 invalid_input`. Mọi endpoint khác luôn dùng kết quả tại ngày chốt 02/12/2026 tính lúc khởi động.

### 2.3 Hành động và duyệt (maker-checker)

| Method, path | Quyền | Input | Output | Lỗi |
|---|---|---|---|---|
| `GET /api/actions` | `view_actions` | – | Hành động của merchant, P0 lên đầu, mỗi cái có `allowed_events` cho người gọi | 403 |
| `POST /api/actions/{action_id}/{event}`, `event ∈ submit, approve, reject, send` | `act` + guard state machine | `{comment? (≤ 500, được che PII trước khi lưu/audit), approver_id?, decision? ("approve"/"reject")}`. `approver_id` phải bằng user đang đăng nhập; `approve` + `decision:"reject"` xử lý như `reject` | Hành động sau chuyển trạng thái + `allowed_events`; `send` gọi Mock API đối tác và trả `external_receipt` | `403 cross_merchant`, `403 approver_mismatch`, `403 agent_cannot_approve`, `403 role_forbidden`, `403 self_approval`, `409 wrong_state`, `409 approver_missing`, `404 not_found` |
| `GET /api/mock/inbox` | `view_actions` | – | Hồ sơ đã gửi tới Mock API đối tác (payload tối thiểu: `reference, order_ref, amount_vnd, expected_payout_date, grace_end_date, evidence_refs` (bỏ `TCK-`), `root_cause_code`) | 403 |

Trạng thái (`approvals/fsm.py`): `NEEDS_INVESTIGATION → PROPOSED | NEEDS_REVIEW` (chỉ do lượt chạy Investigator) `→ submit → SUBMITTED → approve (cấp 1) → APPROVED` hoặc `PENDING_SECOND → approve (cấp 2) → APPROVED → send → SENT_EXTERNAL`; `reject` từ `SUBMITTED`/`PENDING_SECOND` → `REJECTED`. `WAITING` không có chuyển nào.

| Sự kiện | Ai được làm |
|---|---|
| `submit` (lập) | owner hoặc kế toán; sửa sổ (`LEDGER_FIX`, `LINK_CORRECTION`) chỉ kế toán |
| `approve` cấp 1 (`SUBMITTED`) | owner hoặc kế toán, **khác người lập** |
| `approve` cấp 2 (`PENDING_SECOND`) | approver2, **khác người lập và người duyệt cấp 1** |
| `reject` | khác người lập; ở `SUBMITTED` chỉ owner/kế toán; ở `PENDING_SECOND` chỉ approver2 |
| `send` | owner hoặc kế toán, chỉ khi `APPROVED` |
| Bất kỳ | agent / system luôn bị chặn trước cả kiểm trạng thái |

Số người duyệt (`rules/routing.required_approvals`): 2 khi `amount_vnd > 1.000.000` hoặc là sửa sổ; 0 cho `WAIT`; 1 cho trường hợp còn lại.

### 2.4 AI (Investigator, Advisor)

| Method, path | Quyền | Input | Output | Lỗi |
|---|---|---|---|---|
| `POST /api/ai/{agent}/run`, `agent ∈ investigator, advisor` | `run_ai` | `{order_id, action_id?, simulate?}`. `simulate` (chỉ khi `DEMO_MODE=1`) ∈ `wrong_amount, executed_claim, foreign_record, pii_leak, bad_code` | Lượt chạy: `{run_id, merchant_id, order_id, agent, kind, created_at, prompt_version, provider, model, fields_sent[], cache_key, attempts[{attempt, cached, validation{ok, errors, checks[]}}], output (null nếu trượt), status: VALID / NEEDS_REVIEW / BLOCKED, blocked_output, action_id, simulate}` | `403 cross_merchant`, `403 role_forbidden`, `404 not_found`, `422 bad_request` (simulate không hợp lệ), `429 rate_limited` |

AI không có endpoint nào để duyệt hay gửi. Chi tiết: `docs/prompt-engineering.md`.

### 2.5 Consent, tài trợ vốn, audit

| Method, path | Quyền | Input | Output | Lỗi |
|---|---|---|---|---|
| `GET /api/consent` | `consent` | – | `[ {consent_id, merchant_id, purpose, scope, granted_by, granted_at, expires_at, revoked_at, active} ]` | 403 |
| `POST /api/consent` | `consent` + chỉ owner | `{purpose: "FINANCING" / "RM_VIEW", scope? (≤ 200, được che PII), days? (1–365, mặc định 180), merchant_id?}` | Consent mới | `403 role_forbidden`, 422 |
| `POST /api/consent/{consent_id}/revoke` | `consent` + chỉ owner | – | Consent đã thu hồi | `403 role_forbidden`, `404 not_found`, `409 wrong_state` (đã thu hồi trước đó; giữ `revoked_at` đầu) |
| `GET /api/financing/verified-revenue` | `financing` | header `X-Merchant-Id` (RM) | `{merchant_id, consent_id, verified_received_vnd, in_transit_vnd, open_shortage_vnd, note}` | `409 consent_missing` (thiếu consent `FINANCING`), 403 |
| `GET /api/audit?subject=` | `audit` | `subject?` | Tối đa 300 sự kiện mới nhất của merchant: `{seq, ts, event_type, actor, merchant_id, subject_id, payload, hash}` | 403 |
| `GET /api/audit/verify` | `audit` | – | `{ok, checked, broken_at}` (kiểm toàn chuỗi băm) | 403 |
| `POST /api/demo/audit/tamper` | `audit`, chỉ khi `DEMO_MODE=1` | – | `{tampered_seq, verify}` – mô phỏng kẻ có quyền DB sửa 1 dòng | `404` khi tắt demo, `409 empty` |

Loại sự kiện audit (`events.py`): `FINDING_GENERATED, AI_DRAFT, AI_VALIDATION_FAILED, APPROVAL_REQUESTED, APPROVAL_COMPLETED, CONSENT_RECORDED, ACTION_STATUS_CHANGED, ACCESS_DENIED, REQUEST_REJECTED, EXTERNAL_SUBMITTED`.

### 2.6 Finding object (BRD 9.2, `rules/evaluate.to_finding`)

`finding_id, merchant_id, order_id, channel, method, provider, order_time, gmv_vnd, order_status, contractual_net_vnd (null khi chưa có capture/COD chưa thu), entitled_net_vnd, net_breakdown{seller_basis, platform_subsidy, shipping_customer, customer_paid, processing_fee, commission, withholding, shipping_merchant, contractual_net}, contract_id, sla_business_days, expected_payout_date (null khi không có ngày), grace_end_date, recheck_date (chỉ IN_TRANSIT), days_overdue, received_vnd, in_transit_vnd, open_exposure_vnd (+ thiếu / − merchant giữ thừa / 0), root_cause_code (null khi rule không kết luận), category, is_exception, money_state, priority (P0/P1/P2/WAIT/""), owner, needs_ai, evidence_refs[], reasoning[], date_reasoning[], data_issues[], classifier, rule_version, cutoff_date, extra (vd. extra.error, extra.mapping, extra.candidates)`.

## 3. Mã lỗi

| HTTP | `code` | Khi nào |
|---|---|---|
| 400 | `merchant_required` | RM gọi API cần merchant mà không truyền merchant |
| 401 | `unauthenticated`, `unknown_user` | Thiếu/sai/hết hạn token; user không tồn tại khi đăng nhập |
| 403 | `role_forbidden` | Vai trò không có quyền (RBAC, phạm vi approver2, guard của state machine/consent) |
| 403 | `cross_merchant` | Merchant trong input, hoặc đơn/hành động được hỏi, thuộc merchant khác phiên |
| 403 | `consent_missing` | RM xem merchant chưa có consent `RM_VIEW` |
| 403 | `approver_mismatch` | `approver_id` khác user đang đăng nhập |
| 403 | `agent_cannot_approve` | Tài khoản agent/hệ thống lập, duyệt, gửi hay từ chối |
| 403 | `self_approval` | Người duyệt/từ chối trùng người lập, hoặc duyệt cấp 2 trùng người lập/duyệt 1 |
| 404 | `not_found` | Đơn, finding, hành động, consent không tồn tại |
| 409 | `wrong_state` | Sự kiện không hợp lệ với trạng thái hiện tại; thu hồi consent lần hai |
| 409 | `approver_missing` | `send` khi chưa đủ chữ ký |
| 409 | `consent_missing` | Dùng doanh thu cho tài trợ vốn khi chưa có consent `FINANCING` |
| 409 | `empty` | Demo sửa audit khi chưa có sự kiện |
| 422 | `invalid_input` | Input sai schema (kèm `fields`); `cutoff` không phải ngày hợp lệ |
| 422 | `bad_request` | Chế độ mô phỏng AI không hợp lệ hoặc đang tắt demo |
| 429 | `rate_limited` | Gọi AI quá 20 lần / 60 giây |

### 3.1 Lỗi nghiệp vụ bắt buộc theo BRD 14 – cách MVP thể hiện

Lỗi dữ liệu cấp đơn nằm trong `finding.data_issues[]` (và `finding.extra.error` khi rule không kết luận được); `summary.data_issue_counts` đếm theo mã cho từng merchant.

| Lỗi BRD | Mã trong MVP | Cách thể hiện |
|---|---|---|
| Thiếu dữ liệu nguồn | `missing_source_data` | Lỗi khởi động (thiếu file hoặc cột bắt buộc): message bắt đầu bằng `missing_source_data:`; app không chạy, không phải lỗi API |
| Rail thẻ không hỗ trợ | `unsupported_card_rail` | Nhiều rail cùng hiệu lực, phí đã thu không khớp rail nào và không có rail nội địa → không đoán hợp đồng: `root_cause_code = null`, `NEEDS_INVESTIGATION`. `payments.card_rail` ngoài `domestic`/`international` cũng được ghi vào `data_issues` |
| Mã provider mơ hồ | `ambiguous_provider_ref` | `provider_order_ref` trỏ > 1 đơn cùng merchant → classifier `AmbiguousProviderRef`: `root_cause_code = null`, `NEEDS_INVESTIGATION`, `extra.ambiguous_payments` |
| Thiếu ngày hiệu lực hợp đồng | `missing_contract_effective_date` (và `missing_contract`) | Hợp đồng có `effective_from` rỗng không được áp; không có hợp đồng hiệu lực → không tính net |
| Không có ngày payout | `no_payout_date` | `expected_payout_date = null` + lý do trong `date_reasoning` (chưa có capture thành công, hoặc carrier chưa xác nhận thu COD) |
| Khoản có không phải doanh thu | `non_revenue_credit`, `unlinked_transfer` | Không phân bổ vào đơn; `summary.non_revenue[]` (`kind ∈ INTEREST, OWNER_FUNDS (tín hiệu AML), UNLINKED_TRANSFER, UNKNOWN_CREDIT`, `issue_code`); `summary.non_revenue_vnd` không gồm chuyển khoản chưa gắn, số đó nằm ở `summary.unlinked_transfer_vnd` |
| Dòng nguồn trùng | `duplicate_source_row` | Lúc nạp: giữ dòng đầu theo khóa chính, bỏ dòng sau, ghi bảng `ingest_issues`; `GET /api/system` trả số đếm theo mã + bảng |
| Thiếu consent | `consent_missing` | `409` (tài trợ vốn), `403` (RM) |
| Thiếu người duyệt | `approver_missing` | `409` khi gửi; `PENDING_SECOND` khi mới có 1 chữ ký mà cần 2 |
