# Schema dữ liệu

| Phần | Số bảng | Trạng thái | File |
|---|---|---|---|
| Đơn hàng, chứng từ, đối soát, duyệt, nhật ký (mục 1 đến 8) | 34 | Đang chạy trên Supabase | [schema.sql](../../backend/app/adapters/schema.sql) |
| Nhập dữ liệu, biểu phí, đối soát lại, phân quyền, liên hệ đối tác (mục 9) | thêm 11 và 1 view | **Đề xuất**, đã chạy thử với dữ liệu BTC, chưa áp dụng | [schema_v2_de_xuat.sql](schema_v2_de_xuat.sql) |

Các câu hỏi cần góp ý nằm ở mục 10.

File tạo bảng: [schema.sql](../../backend/app/adapters/schema.sql) (Postgres 15 trở lên, dùng cho Supabase). Gồm 34 bảng và 42 khóa ngoại.

Đặt `DATABASE_URL` thì ứng dụng tự tạo schema này trong lần chạy đầu và dùng nó. Để trống thì chạy trên SQLite với cùng định nghĩa bảng trạng thái, không có khóa ngoại.

## 1. Đường đi của tiền

Một đơn được trả tiền, đối tác gom nhiều giao dịch thành một đợt chuyển, rồi tiền vào tài khoản ngân hàng.

```mermaid
erDiagram
  merchants ||--o{ sales_orders : merchant_id
  sales_orders ||--o{ payments : order_id
  sales_orders ||--o{ refunds : order_id
  payments ||--o{ refunds : payment_id
  sales_orders ||--o{ cod_shipments : order_id
  merchants ||--o{ settlements : merchant_id
  settlements ||--o{ settlement_lines : settlement_id
  merchants ||--o{ bank_accounts : merchant_id
  bank_accounts ||--o{ bank_statement : account_no
  merchants {
    text merchant_id PK
  }
  sales_orders {
    text order_id PK
    text merchant_id FK
    bigint gmv_vnd
    text order_status
    text channel_order_ref
  }
  payments {
    text payment_id PK
    text order_id FK
    text provider FK
    text provider_txn_id
    text provider_order_ref
    bigint amount_vnd
  }
  refunds {
    text refund_id PK
    text order_id FK
    text payment_id FK
    bigint amount_vnd
  }
  cod_shipments {
    text shipment_id PK
    text order_id FK
    text carrier FK
    text tracking_no
    bigint cod_amount_vnd
  }
  settlements {
    text settlement_id PK
    text merchant_id FK
    text provider FK
    date payout_date
    bigint total_vnd
    text bank_reference
  }
  settlement_lines {
    text line_id PK
    text settlement_id FK
    text provider FK
    text provider_txn_id
    text channel_order_ref
    bigint net_vnd
  }
  bank_accounts {
    text merchant_id PK,FK
    text account_no PK
  }
  bank_statement {
    text bank_line_id PK
    text account_no FK
    bigint amount_vnd
    text end_to_end_id
  }
```

Ba chỗ nối dưới đây cố ý **không** đặt khóa ngoại. Chứng từ đến từ các bên khác nhau nên có thể thiếu hoặc ghi sai mã, và tìm ra chỗ sai là việc của hệ thống. Nếu database từ chối dòng sai thì rule không còn gì để phát hiện.

| Từ | Tới | Khớp bằng |
|---|---|---|
| `payments` | đơn thật sự được trả | `provider_order_ref` = `sales_orders.channel_order_ref` |
| `settlement_lines` | giao dịch và đơn | `provider_txn_id` = `payments.provider_txn_id`, hoặc `channel_order_ref` |
| `settlements` | dòng tiền vào ngân hàng | `bank_reference` = `bank_statement.end_to_end_id` |

`payments.order_id` là đơn mà phần mềm bán hàng ghi. Với lỗi ghi nhầm đơn, nó khác với đơn tìm được qua `provider_order_ref`.

## 2. Đối soát, đề xuất và duyệt

```mermaid
erDiagram
  root_causes ||--o{ findings : root_cause_code
  sales_orders ||--o{ findings : order_id
  sales_orders ||--o{ ai_runs : order_id
  users ||--o{ actions : requested_by
  ai_runs ||--o{ actions : ai_run_id
  actions ||--o{ actions : write_off_for
  findings ||--o{ actions : finding_id
  sales_orders ||--o{ actions : order_id
  actions ||--o{ action_approvals : action_id
  users ||--o{ action_approvals : decided_by
  sales_orders {
    text order_id PK
    text merchant_id FK
    bigint gmv_vnd
  }
  root_causes {
    text code PK
    text name_vi
  }
  findings {
    text finding_id PK
    text order_id FK
    text root_cause_code FK
    text contract_id FK
    text status
    text priority
    bigint open_exposure_vnd
  }
  ai_runs {
    text run_id PK
    text order_id FK
    text agent
    text model
  }
  actions {
    text action_id PK
    text finding_id FK
    text order_id FK
    text action_type
    text status
    bigint amount_vnd
    integer required_approvals
    text requested_by FK
    text ai_run_id FK
    text write_off_for FK
  }
  action_approvals {
    bigint approval_id PK
    text action_id FK
    integer level
    text decision
    text decided_by FK
  }
  users {
    text user_id PK
    text role
    text merchant_id FK
  }
```

## 3. Sổ sách và chứng từ khác của đơn

```mermaid
erDiagram
  merchants ||--o{ sales_orders : merchant_id
  sales_orders ||--o{ order_lines : order_id
  chart_of_accounts ||--o{ gl_journal : account_code
  sales_orders ||--o{ gl_journal : order_id
  sales_orders ||--o{ ar_subledger : order_id
  merchants ||--o{ cash_drawer_daily : merchant_id
  sales_orders ||--o{ ops_tickets : order_id
  merchants {
    text merchant_id PK
  }
  sales_orders {
    text order_id PK
    text merchant_id FK
  }
  order_lines {
    text line_id PK
    text order_id FK
    integer qty
    bigint line_amount_vnd
  }
  gl_journal {
    text gl_line_id PK
    text order_id FK
    text account_code FK
    bigint debit_vnd
    bigint credit_vnd
  }
  chart_of_accounts {
    text account_code PK
  }
  ar_subledger {
    text order_id PK,FK
    bigint open_ar_vnd
  }
  cash_drawer_daily {
    text merchant_id PK,FK
    date business_date PK
    bigint variance_vnd
  }
  ops_tickets {
    text ticket_id PK
    text order_id FK
    text status
  }
```

## 4. Danh mục và vận hành

```mermaid
erDiagram
  merchants ||--o{ merchant_provider_contracts : merchant_id
  providers ||--o{ merchant_provider_contracts : provider
  providers ||--o{ sla_policies : provider
  merchants ||--o{ users : merchant_id
  merchants ||--o{ consents : merchant_id
  users ||--o{ consents : granted_by
  users ||--o{ chat_turns : user_id
  merchants ||--o{ chat_turns : merchant_id
  users ||--o{ idempotency : user_id
  merchants {
    text merchant_id PK
  }
  providers {
    text provider PK
    text kind
  }
  merchant_provider_contracts {
    text contract_id PK
    text merchant_id FK
    text provider FK
    integer percent_bps
    date effective_from
  }
  sla_policies {
    text policy_id PK
    text provider FK
    integer sla_business_days
  }
  users {
    text user_id PK
    text role
    text merchant_id FK
  }
  consents {
    text consent_id PK
    text merchant_id FK
    text purpose
    text granted_by FK
    timestamptz expires_at
    timestamptz revoked_at
  }
  chat_turns {
    text turn_id PK
    text user_id FK
    text merchant_id FK
    text order_id FK
    text status
    text question
  }
  idempotency {
    text user_id PK,FK
    text idem_key PK
    text path
  }
```

Bảy bảng đứng riêng: `audit_log` (nhật ký, chỉ ghi thêm), `partner_events` (tin từ đối tác), `ingest_issues` (dòng nguồn bị lỗi) không có khóa ngoại vì phải ghi được cả mã không tồn tại. `analysis` (số tổng hợp của shop), `demo_receipts` (giả lập cho demo) chỉ nối tới shop hoặc đơn. `once_marks` ghi những việc chỉ làm một lần, như nạp dữ liệu nguồn. `feedback` là góp ý của người dùng thử, gửi được khi chưa đăng nhập.

## 5. Database tự chặn những gì

| Trường hợp | Cách chặn |
|---|---|
| Gắn chứng từ của shop này sang đơn của shop khác | Khóa ngoại gồm cả `merchant_id` |
| Ghi một giao dịch của đối tác hai lần | `UNIQUE (provider, provider_txn_id)` |
| Hai đề xuất cùng loại cho một đơn đang xử lý | `ux_actions_live` |
| Một người ký cả hai lượt duyệt | `ux_approval_person` |
| Hai chữ ký cho cùng một lượt | `ux_approval_level` |
| Từ chối mà không ghi lý do | `CHECK` trên `action_approvals` |
| Sửa hoặc xóa nhật ký | Trigger trên `audit_log` |

## 6. Dữ liệu nằm ở đâu khi chạy với Supabase

| Dữ liệu | Ghi ở | Ứng dụng đọc từ |
|---|---|---|
| Đề xuất, chữ ký duyệt, consent, lượt chạy AI, hỏi đáp, tin đối tác, nhật ký | Supabase | Supabase |
| Đơn hàng, thanh toán, sao kê, sổ sách, hợp đồng, kết quả đối soát | Supabase (chép lên khi có thay đổi) | Bản SQLite cạnh server, dựng lại từ file nguồn mỗi lần khởi động |
| Giá trị thật của dữ liệu đã che (`vault.db`) | Chỉ ở server | Server |

- **Sửa một đơn hàng ngay trên Supabase không làm thay đổi ứng dụng**, vì ứng dụng tính từ file nguồn.
- Trong các bảng trạng thái, cột `details` là bản ghi đầy đủ mà ứng dụng đọc lại. Các cột khác được ghi cùng lúc để database kiểm và để truy vấn. Không sửa tay một bên.
- Mọi giao dịch ghi xếp hàng qua một khóa (`pg_advisory_xact_lock`), nên hai máy chủ không ghi chen nhau và chuỗi nhật ký không bị rẽ nhánh.
- Schema tên `fms`, không phải `public`, và bật Row Level Security không kèm quyền nào, nên API tự động của Supabase không đọc được.

## 7. Nối với Supabase

1. Tạo project ở Supabase, chọn vùng trùng với `regions` trong `vercel.json` (đang dùng Mumbai: `ap-south-1` và `bom1`).
2. Bấm **Connect**, chọn **Transaction pooler**, chép chuỗi kết nối (cổng 6543) và thay mật khẩu vào.
3. Trên Vercel, vào Settings, Environment Variables, thêm `DATABASE_URL` cho môi trường **Production**. Không đưa chuỗi này lên git hay vào chat. Không để trong `.env` ở máy: chạy thử ở máy sẽ ghi vào dữ liệu thật của web.
4. Deploy lại. `GET /api/v1/system` trả `"state_store": "postgres"` là đã nối.

Gói miễn phí giới hạn 500 MB và tạm dừng project khi ít hoạt động trong 7 ngày. Khi đó web vẫn mở được nhưng lưu tạm ở server, việc làm trong lúc này sẽ mất, và `GET /system` trả `"sqlite-fallback"`. Bấm khôi phục trên Supabase rồi deploy lại. Tắt `DEMO_MODE` thì ứng dụng dừng hẳn thay vì lưu tạm.

## 8. Đã kiểm tra

Chạy trên Postgres 17 thật: dữ liệu BTC nạp đủ, từng ô bằng bản mà rule dùng để tính; khởi động lại không mất việc đã làm và không ghi trùng nhật ký; hai máy chủ ghi cùng lúc không rẽ nhánh nhật ký; mất kết nối thì tự nối lại. Các phép thử nằm ở `backend/tests/test_postgres.py` và `test_concurrency.py`.

```
docker run -d --rm -e POSTGRES_PASSWORD=x -p 127.0.0.1:55432:5432 postgres:17-alpine
TEST_DATABASE_URL=postgresql://postgres:x@127.0.0.1:55432/postgres python -m pytest
```

## 9. Đề xuất bổ sung

Các màn nhập file, kết nối, sửa phí, thêm kênh và phân quyền hiện chỉ lưu trong trình duyệt. Phần này thêm chỗ lưu cho chúng. Script chỉ thêm bảng và cột, không xóa hay sửa dữ liệu đang có.

| Nhu cầu | Bảng | Giải quyết việc gì |
|---|---|---|
| Nhập lần sau chỉ lấy phần mới | `source_connections` | Nhớ mốc đồng bộ thành công gần nhất của từng nguồn (`sync_cursor`) |
| Xem trước, sửa cột, báo dòng lỗi và trùng | `import_batches`, `import_rows` | Giữ cách ghép cột và kết quả từng dòng, chỉ ghi vào bảng chính sau khi xác nhận |
| Đổi phí, giữ phí đơn cũ | `fee_versions` | Mỗi lần đổi là một dòng mới có thời hạn, nguồn và người xác nhận |
| Đối soát lại theo khoảng ngày | `reconciliation_runs`, `reconciliation_run_items` | Tiến độ một lần chạy, và từng đơn đổi từ trạng thái nào sang trạng thái nào |
| Thêm kênh bán | `merchant_channels` | Thay cho chuỗi `merchants.channels` |
| Hạn mức và người duyệt thay khi không có kế toán | `approval_settings` | Hạn mức riêng của shop, tối đa 1.000.000 ₫ |
| Mời nhân viên, vai trò chỉ xem | `staff_invitations`, thêm vai trò `viewer` vào `users` | Lời mời có hạn dùng, liên hệ lưu bằng mã thay thế |
| Tìm liên hệ khi soạn tin | `partner_contacts`, thêm 3 cột vào `actions` | Chỉ gợi ý đầu mối đã xác minh, ghi lại ai xác nhận người nhận |
| Ngày lễ | `business_holidays` | Hiện ngày lễ nằm trong code |
| Tổng quan theo kênh | view `v_channel_overview` | Tỷ lệ khớp, phí, số ngày tiền về, công nợ |

```mermaid
erDiagram
  merchants ||--o{ source_connections : merchant_id
  source_connections ||--o{ import_batches : connection_id
  import_batches ||--o{ import_rows : batch_id
  merchant_provider_contracts ||--o{ fee_versions : base_contract_id
  import_batches |o--o{ reconciliation_runs : import_batch_id
  fee_versions |o--o{ reconciliation_runs : fee_version_id
  reconciliation_runs ||--o{ reconciliation_run_items : run_id
  sales_orders ||--o{ reconciliation_run_items : order_id
  source_connections {
    text connection_id PK
    text merchant_id FK
    text source_type
    text mode
    text sync_cursor
    timestamptz last_success_at
  }
  import_batches {
    text batch_id PK
    text connection_id FK
    text status
    text file_sha256
    jsonb column_map
    integer rows_valid
    integer rows_error
    integer rows_duplicate
  }
  import_rows {
    text batch_id PK,FK
    integer row_no PK
    text result
    text natural_key
    text error_code
  }
  fee_versions {
    text fee_version_id PK
    text base_contract_id FK
    integer percent_bps
    bigint fixed_fee_vnd
    date effective_from
    date effective_to
    text source
    text verified_by FK
  }
  reconciliation_runs {
    text run_id PK
    text trigger
    text scope
    date date_from
    date date_to
    text status
    integer orders_processed
    integer orders_skipped
  }
  reconciliation_run_items {
    text run_id PK,FK
    text order_id PK,FK
    text status_before
    text status_after
    bigint exposure_after_vnd
  }
  merchants {
    text merchant_id PK
  }
  merchant_provider_contracts {
    text contract_id PK
  }
  sales_orders {
    text order_id PK
  }
```

```mermaid
erDiagram
  merchants ||--o{ merchant_channels : merchant_id
  merchants ||--o| approval_settings : merchant_id
  users |o--o{ approval_settings : second_approver_id
  merchants ||--o{ staff_invitations : merchant_id
  users ||--o{ staff_invitations : invited_by
  providers ||--o{ partner_contacts : provider
  partner_contacts |o--o{ actions : contact_id
  merchants {
    text merchant_id PK
  }
  users {
    text user_id PK
    text role
  }
  providers {
    text provider PK
  }
  merchant_channels {
    text merchant_id PK,FK
    text channel PK
    text data_source
    boolean active
  }
  approval_settings {
    text merchant_id PK,FK
    bigint single_approver_limit_vnd
    text second_approver_id FK
  }
  staff_invitations {
    text invitation_id PK
    text contact_token
    text role
    timestamptz expires_at
  }
  partner_contacts {
    text contact_id PK
    text provider FK
    text purpose
    text address
    timestamptz verified_at
  }
  actions {
    text action_id PK
    text contact_id FK
    text contact_confirmed_by FK
  }
```

### 9.1 Chọn mức phí cho một đơn

1. Tìm `fee_versions` đã xác nhận, chưa hủy, còn hiệu lực vào ngày của đơn.
2. Không có thì dùng hợp đồng gốc `merchant_provider_contracts` còn hiệu lực vào ngày đó.
3. Vẫn không có thì đơn là `DATA_MISSING`, không đoán phí.

Ví dụ MoMo của MCH-018: 1,1% đến hết 14/10/2026 (`CTR-0202`), 1,5% từ 15/10/2026 (`CTR-0203`). Đơn ngày 10/10 vẫn tính 1,1% dù đối soát lại vào tháng 12. Database không cho hai mức phí shop nhập trùng kỳ, kể cả trùng một ngày; API trả 409.

### 9.2 Database chặn thêm những gì

| Trường hợp | Cách chặn |
|---|---|
| Hai mức phí trùng kỳ cho cùng đối tác, cách trả, loại thẻ | `EXCLUDE` theo khoảng ngày trên `fee_versions` |
| Xác nhận cùng một file hai lần | `ux_batch_file` theo mã băm của file |
| Hai lần đối soát của một shop chạy cùng lúc | `ux_run_live` |
| Shop đặt hạn mức kế toán tự duyệt trên 1.000.000 ₫ | `CHECK` trên `approval_settings` |
| Nhập dữ liệu vào nguồn của shop khác | Khóa ngoại gồm cả `merchant_id` |

### 9.3 Kết quả chạy thử

Postgres 17 trên máy phát triển, đủ 2.400 đơn của BTC. Sau khi thêm: 45 bảng, 71 khóa ngoại.

| Đo | Kết quả |
|---|---|
| View Tổng quan của một shop (59 đơn) | 2 đến 5 ms |
| View Tổng quan của cả 40 shop (2.400 đơn) | 60 đến 100 ms |

So view với màn Tổng quan của MCH-018:

| Kênh | Đơn khớp | Công nợ chưa thu | Phí | Số ngày làm việc tiền về |
|---|---|---|---|---|
| Tại quầy | 23/27, giống | 0, giống | 42.506 ₫, giống | 1,50, giống |
| Website | 22/32, giống | 1.853.890 ₫, giống | 211.095 ₫, giống | 3,19 trên 26 đơn. Màn hình 3,28, khớp với phép tính trên 25 đơn |

Chạy lại bằng `test_proposed_schema_v2_runs_on_current_data` trong `backend/tests/test_postgres.py`.

### 9.4 Cách áp dụng

1. Sao lưu database, chạy `schema_v2_de_xuat.sql` trong một giao dịch. Lỗi giữa chừng thì database trở về như cũ.
2. Ứng dụng đang từ chối chạy khi `schema.sql` khác với database, nên phải cập nhật dấu phiên bản trong `once_marks` cùng lúc.
3. Đưa rule đọc hợp đồng sang cách chọn phí ở mục 9.1, rồi chạy lại 50 đơn mẫu của BTC. Kết quả phải giữ nguyên khi chưa có mức phí nào do shop nhập.

## 10. Cần mentor góp ý

1. **Biểu phí:** shop nhập mức phí vào bảng riêng `fee_versions`, hợp đồng gốc giữ nguyên. Cách này có ổn hơn việc gộp chung một bảng không?
2. **Xác nhận phí:** chủ shop tự xác nhận là đủ, hay phải có chứng từ từ đối tác thì mới dùng để tính?
3. **Dữ liệu nhập:** nên giữ từng dòng của file (`import_rows`) bao lâu? Đề xuất 90 ngày, sau đó chỉ giữ số tổng của lần nhập.
4. **Lịch sử đối soát:** lưu trạng thái trước và sau của từng đơn ở mỗi lần chạy có đủ để kiểm tra lại không, hay cần giữ toàn bộ kết quả từng lần?
5. **Hai nơi đọc:** web đọc dữ liệu nguồn từ SQLite cạnh máy chủ cho nhanh, còn duyệt và nhật ký ở Supabase. Khi shop nhập file thật, nên chuyển hẳn sang đọc từ Supabase ngay hay vẫn giữ bản đọc?
6. **Nhiều shop:** hiện một tài khoản thuộc một shop (`users.merchant_id`). Có cần hỗ trợ kế toán dịch vụ làm cho nhiều shop trong giai đoạn này không?
