-- Schema Postgres cho Revenue Assurance Agent. Chạy được một lần trên database trống (Supabase hoặc Postgres 15 trở lên).
--
-- Quy ước
--   Tiền: BIGINT, đơn vị đồng, tên cột kết thúc bằng _vnd. Không dùng số thực.
--   Thời điểm: TIMESTAMPTZ. Ngày nghiệp vụ: DATE.
--   Mọi bảng nghiệp vụ có merchant_id. Khóa ngoại tới đơn gồm cả merchant_id, nên không gắn được chứng từ sang đơn của shop khác.
--   Cột tên, số điện thoại, số tài khoản chỉ chứa mã thay thế (PII-...). Giá trị gốc nằm ở kho riêng, không nằm trong schema này.
--   Ô trống trong file nguồn nạp thành NULL.
--
-- Dùng schema riêng thay cho public: API tự động của Supabase mặc định chỉ mở schema public.

CREATE SCHEMA IF NOT EXISTS fms;
SET LOCAL search_path TO fms;

-- ============================================================ 1. Danh mục
CREATE TABLE merchants (
  merchant_id        TEXT PRIMARY KEY,
  trade_name         TEXT NOT NULL,
  legal_name         TEXT NOT NULL,
  business_type      TEXT NOT NULL,
  industry_name      TEXT,
  city               TEXT,
  vat_registered     BOOLEAN NOT NULL,
  size_band          TEXT,
  bank_name          TEXT,
  owner_account      TEXT,
  bank_account_name  TEXT,
  contact_email      TEXT,
  address            TEXT,
  onboarded_date     DATE,
  channels           TEXT
);

CREATE TABLE providers (               -- mới: hiện tên đối tác nằm rải rác trong code
  provider  TEXT PRIMARY KEY,
  name_vi   TEXT NOT NULL,
  kind      TEXT NOT NULL CHECK (kind IN ('gateway', 'marketplace', 'carrier', 'bank', 'cash'))
);

CREATE TABLE users (                   -- mới: hiện danh sách tài khoản nằm trong api/security.py
  user_id      TEXT PRIMARY KEY,
  name         TEXT NOT NULL,
  role         TEXT NOT NULL CHECK (role IN ('owner', 'accountant', 'approver2', 'rm', 'agent')),
  merchant_id  TEXT REFERENCES merchants (merchant_id),
  CHECK ((merchant_id IS NULL) = (role IN ('rm', 'agent')))
);

CREATE TABLE root_causes (
  code               TEXT PRIMARY KEY,
  category           TEXT NOT NULL,
  default_owner      TEXT,
  description        TEXT NOT NULL,
  is_exception       BOOLEAN NOT NULL,
  difficulty         TEXT,
  name_vi            TEXT NOT NULL,
  default_action_vi  TEXT NOT NULL
);

CREATE TABLE sla_policies (
  policy_id            TEXT PRIMARY KEY,
  scope                TEXT NOT NULL,
  anchor               TEXT NOT NULL CHECK (anchor IN ('capture_time', 'order_time')),
  provider             TEXT NOT NULL REFERENCES providers (provider),
  method               TEXT NOT NULL,
  sla_business_days    INTEGER NOT NULL CHECK (sla_business_days >= 0),
  cutoff_hour          INTEGER NOT NULL CHECK (cutoff_hour BETWEEN 0 AND 24),
  grace_business_days  INTEGER NOT NULL CHECK (grace_business_days >= 0),
  note                 TEXT,
  UNIQUE (provider, method)
);

CREATE TABLE chart_of_accounts (
  account_code  TEXT PRIMARY KEY,
  account_name  TEXT NOT NULL
);

CREATE TABLE merchant_provider_contracts (
  contract_id        TEXT PRIMARY KEY,
  merchant_id        TEXT NOT NULL REFERENCES merchants (merchant_id),
  provider           TEXT NOT NULL REFERENCES providers (provider),
  method             TEXT NOT NULL,
  rail               TEXT,
  rail_code          TEXT,
  percent_bps        INTEGER NOT NULL,
  fixed_fee_vnd      BIGINT NOT NULL,
  commission_bps     INTEGER NOT NULL,
  payment_fee_bps    INTEGER NOT NULL,
  withholding_bps    INTEGER NOT NULL,
  cutoff_hour        INTEGER NOT NULL,
  sla_business_days  INTEGER NOT NULL,
  effective_from     DATE,              -- trống thì vẫn nạp, rule báo DATA_MISSING và không đoán ngày
  effective_to       DATE,
  notes              TEXT,
  CHECK (effective_to IS NULL OR effective_to >= effective_from)
);
CREATE UNIQUE INDEX ux_contract_period ON merchant_provider_contracts
  (merchant_id, provider, method, COALESCE(rail, ''), effective_from);

-- ============================================================ 2. Đơn hàng và chứng từ
CREATE TABLE sales_orders (
  order_id                   TEXT PRIMARY KEY,
  merchant_id                TEXT NOT NULL REFERENCES merchants (merchant_id),
  channel                    TEXT NOT NULL,
  method                     TEXT,
  provider                   TEXT,
  fulfillment                TEXT,
  fulfillment_status         TEXT,
  order_time                 TIMESTAMPTZ NOT NULL,
  gmv_vnd                    BIGINT NOT NULL,
  discount_merchant_vnd      BIGINT NOT NULL DEFAULT 0,
  platform_subsidy_vnd       BIGINT NOT NULL DEFAULT 0,
  shipping_fee_customer_vnd  BIGINT NOT NULL DEFAULT 0,
  shipping_fee_merchant_vnd  BIGINT NOT NULL DEFAULT 0,
  seller_basis_vnd           BIGINT NOT NULL,
  customer_payable_vnd       BIGINT NOT NULL,
  order_status               TEXT NOT NULL,
  payment_status_reported    TEXT,
  oms_settlement_status      TEXT,
  oms_paid_amount_vnd        BIGINT,
  channel_order_ref          TEXT,
  promise_deliver_by         TIMESTAMPTZ,
  delivered_at               TIMESTAMPTZ,
  cancelled_at               TIMESTAMPTZ,
  vat_rate_bps               INTEGER,
  vat_amount_vnd             BIGINT,
  einvoice_status            TEXT,
  buyer_name                 TEXT,
  buyer_phone                TEXT,
  ship_city                  TEXT,
  note                       TEXT,
  UNIQUE (order_id, merchant_id)       -- đích của các khóa ngoại kèm merchant_id
);
CREATE INDEX ix_orders_merchant_time ON sales_orders (merchant_id, order_time);
CREATE INDEX ix_orders_channel_ref ON sales_orders (merchant_id, channel_order_ref);

CREATE TABLE order_lines (
  line_id          TEXT PRIMARY KEY,
  order_id         TEXT NOT NULL,
  merchant_id      TEXT NOT NULL,
  sku              TEXT NOT NULL,
  product_name     TEXT,
  qty              INTEGER NOT NULL CHECK (qty > 0),
  unit_price_vnd   BIGINT NOT NULL,
  line_amount_vnd  BIGINT NOT NULL,
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_order_lines_order ON order_lines (order_id);

-- order_id là đơn mà phần mềm bán hàng ghi. Đơn thật của khoản tiền do rule xác định qua provider_order_ref.
CREATE TABLE payments (
  payment_id          TEXT PRIMARY KEY,
  merchant_id         TEXT NOT NULL,
  order_id            TEXT NOT NULL,
  channel             TEXT,
  provider            TEXT NOT NULL REFERENCES providers (provider),
  method              TEXT NOT NULL,
  provider_txn_id     TEXT,
  provider_order_ref  TEXT,
  status              TEXT NOT NULL,
  provider_status     TEXT,
  amount_vnd          BIGINT NOT NULL,
  fee_vnd             BIGINT,
  net_vnd             BIGINT,
  initiated_at        TIMESTAMPTZ,
  captured_at         TIMESTAMPTZ,
  card_rail           TEXT,
  payer_name          TEXT,
  description         TEXT,
  failure_reason      TEXT,
  UNIQUE (payment_id, merchant_id),
  UNIQUE (provider, provider_txn_id),  -- một giao dịch của đối tác chỉ được ghi một lần
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_payments_order ON payments (order_id);
CREATE INDEX ix_payments_ref ON payments (merchant_id, provider_order_ref);

CREATE TABLE refunds (
  refund_id           TEXT PRIMARY KEY,
  merchant_id         TEXT NOT NULL,
  order_id            TEXT NOT NULL,
  payment_id          TEXT NOT NULL,
  provider_refund_id  TEXT,
  amount_vnd          BIGINT NOT NULL CHECK (amount_vnd > 0),
  requested_at        TIMESTAMPTZ,
  refunded_at         TIMESTAMPTZ,
  status              TEXT NOT NULL,
  reason_code         TEXT,
  reason_text         TEXT,
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id),
  FOREIGN KEY (payment_id, merchant_id) REFERENCES payments (payment_id, merchant_id)
);
CREATE INDEX ix_refunds_order ON refunds (order_id);
CREATE INDEX ix_refunds_payment ON refunds (payment_id);

CREATE TABLE cod_shipments (
  shipment_id           TEXT PRIMARY KEY,
  merchant_id           TEXT NOT NULL,
  order_id              TEXT NOT NULL UNIQUE,
  carrier               TEXT NOT NULL REFERENCES providers (provider),
  tracking_no           TEXT NOT NULL,
  cod_amount_vnd        BIGINT NOT NULL,
  carrier_fee_vnd       BIGINT NOT NULL,
  picked_at             TIMESTAMPTZ,
  delivered_at          TIMESTAMPTZ,
  cod_collected         BOOLEAN NOT NULL,
  remit_status          TEXT NOT NULL,
  expected_remit_date   DATE,
  remitted_at           TIMESTAMPTZ,
  UNIQUE (carrier, tracking_no),
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);

CREATE TABLE settlements (
  settlement_id     TEXT PRIMARY KEY,
  merchant_id       TEXT NOT NULL REFERENCES merchants (merchant_id),
  provider          TEXT NOT NULL REFERENCES providers (provider),
  payout_date       DATE NOT NULL,
  total_vnd         BIGINT NOT NULL,
  gross_credit_vnd  BIGINT,
  gross_debit_vnd   BIGINT,
  bank_reference    TEXT,              -- khớp bank_statement.end_to_end_id
  bank_account      TEXT,
  status            TEXT,
  paid_out_at       TIMESTAMPTZ,
  UNIQUE (settlement_id, merchant_id)
);
CREATE INDEX ix_settlements_merchant ON settlements (merchant_id, payout_date);
CREATE INDEX ix_settlements_bank_ref ON settlements (merchant_id, bank_reference);

-- Không đặt khóa ngoại tới payments: dòng tiền chưa khớp được vẫn phải nạp vào, đó chính là thứ cần tìm ra.
CREATE TABLE settlement_lines (
  line_id            TEXT PRIMARY KEY,
  settlement_id      TEXT NOT NULL,
  merchant_id        TEXT NOT NULL,
  provider           TEXT NOT NULL REFERENCES providers (provider),
  provider_txn_id    TEXT,             -- khớp payments.provider_txn_id
  channel_order_ref  TEXT,             -- khớp sales_orders.channel_order_ref
  line_type          TEXT NOT NULL,
  gross_vnd          BIGINT,
  fee_vnd            BIGINT,
  net_vnd            BIGINT NOT NULL,
  line_status        TEXT,
  description        TEXT,
  FOREIGN KEY (settlement_id, merchant_id) REFERENCES settlements (settlement_id, merchant_id)
);
CREATE INDEX ix_settlement_lines_batch ON settlement_lines (settlement_id);
CREATE INDEX ix_settlement_lines_txn ON settlement_lines (merchant_id, provider_txn_id);
CREATE INDEX ix_settlement_lines_ref ON settlement_lines (merchant_id, channel_order_ref);

CREATE TABLE bank_accounts (
  merchant_id          TEXT NOT NULL REFERENCES merchants (merchant_id),
  account_no           TEXT NOT NULL,
  bank_name            TEXT NOT NULL,
  account_name         TEXT,
  currency             TEXT NOT NULL DEFAULT 'VND',
  opening_date         DATE,
  opening_balance_vnd  BIGINT,
  PRIMARY KEY (merchant_id, account_no)
);

CREATE TABLE bank_statement (
  bank_line_id          TEXT PRIMARY KEY,
  merchant_id           TEXT NOT NULL,
  account_no            TEXT NOT NULL,
  bank_name             TEXT,
  booking_date          DATE NOT NULL,
  value_date            DATE,
  amount_vnd            BIGINT NOT NULL,
  balance_after_vnd     BIGINT,
  counterparty          TEXT,
  counterparty_account  TEXT,
  description           TEXT,
  bank_ref              TEXT NOT NULL,
  end_to_end_id         TEXT,
  txn_type              TEXT,
  UNIQUE (merchant_id, account_no, bank_ref),
  FOREIGN KEY (merchant_id, account_no) REFERENCES bank_accounts (merchant_id, account_no)
);
CREATE INDEX ix_bank_e2e ON bank_statement (merchant_id, end_to_end_id);

CREATE TABLE gl_journal (
  gl_line_id    TEXT PRIMARY KEY,
  journal_id    TEXT NOT NULL,
  line_no       INTEGER NOT NULL,
  merchant_id   TEXT NOT NULL,
  order_id      TEXT NOT NULL,
  posted_at     TIMESTAMPTZ NOT NULL,
  account_code  TEXT NOT NULL REFERENCES chart_of_accounts (account_code),
  account       TEXT,
  side          TEXT NOT NULL CHECK (side IN ('D', 'C')),
  debit_vnd     BIGINT NOT NULL,
  credit_vnd    BIGINT NOT NULL,
  amount_vnd    BIGINT NOT NULL,
  memo          TEXT,
  UNIQUE (journal_id, line_no),
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_gl_order ON gl_journal (order_id);

CREATE TABLE ar_subledger (
  order_id                     TEXT PRIMARY KEY,
  merchant_id                  TEXT NOT NULL,
  invoice_ar_vnd               BIGINT NOT NULL,
  vat_amount_vnd               BIGINT NOT NULL,
  revenue_511_vnd              BIGINT NOT NULL,
  fee_booked_vnd               BIGINT NOT NULL,
  commission_booked_vnd        BIGINT NOT NULL,
  withholding_booked_vnd       BIGINT NOT NULL,
  shipping_expense_booked_vnd  BIGINT NOT NULL,
  bank_booked_vnd              BIGINT NOT NULL,
  cash_booked_vnd              BIGINT NOT NULL,
  open_ar_vnd                  BIGINT NOT NULL,
  liability_3387_vnd           BIGINT NOT NULL,
  updated_at                   TIMESTAMPTZ,
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);

CREATE TABLE cash_drawer_daily (
  merchant_id        TEXT NOT NULL REFERENCES merchants (merchant_id),
  business_date      DATE NOT NULL,
  expected_cash_vnd  BIGINT NOT NULL,
  counted_cash_vnd   BIGINT NOT NULL,
  variance_vnd       BIGINT NOT NULL,
  note               TEXT,
  PRIMARY KEY (merchant_id, business_date)
);

CREATE TABLE ops_tickets (
  ticket_id           TEXT PRIMARY KEY,
  merchant_id         TEXT NOT NULL,
  order_id            TEXT NOT NULL,
  created_at          TIMESTAMPTZ NOT NULL,
  updated_at          TIMESTAMPTZ,
  status              TEXT NOT NULL,
  priority            TEXT,
  assigned_team       TEXT,
  symptom             TEXT,
  amount_claimed_vnd  BIGINT,
  note                TEXT,
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_tickets_order ON ops_tickets (order_id);

-- ============================================================ 3. Đối soát, đề xuất, duyệt
CREATE TABLE findings (
  finding_id            TEXT PRIMARY KEY,
  merchant_id           TEXT NOT NULL,
  order_id              TEXT NOT NULL UNIQUE,
  root_cause_code       TEXT REFERENCES root_causes (code),  -- trống khi chưa rõ nguyên nhân
  contract_id           TEXT REFERENCES merchant_provider_contracts (contract_id),
  status                TEXT NOT NULL CHECK (status IN ('OPEN', 'WAIT', 'MATCHED', 'NEEDS_REVIEW', 'DATA_MISSING')),
  priority              TEXT,
  owner                 TEXT,
  entitled_net_vnd      BIGINT,
  received_vnd          BIGINT NOT NULL,
  in_transit_vnd        BIGINT NOT NULL,
  open_exposure_vnd     BIGINT NOT NULL,  -- dương: còn thiếu; âm: đang giữ thừa
  expected_payout_date  DATE,
  grace_end_date        DATE,
  recheck_date          DATE,
  days_overdue          INTEGER,
  rule_version          TEXT NOT NULL,
  cutoff_date           DATE NOT NULL,
  details               JSONB NOT NULL,   -- chứng từ, lý do, cách tính
  CHECK (root_cause_code IS NOT NULL OR status IN ('NEEDS_REVIEW', 'DATA_MISSING')),
  UNIQUE (finding_id, merchant_id),
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_findings_queue ON findings (merchant_id, status, priority);

CREATE TABLE ai_runs (
  run_id          TEXT PRIMARY KEY,
  merchant_id     TEXT NOT NULL,
  order_id        TEXT NOT NULL,
  agent           TEXT NOT NULL CHECK (agent IN ('investigator', 'advisor')),
  kind            TEXT,
  status          TEXT NOT NULL,
  provider        TEXT,
  model           TEXT,
  prompt_version  TEXT NOT NULL,
  request_id      TEXT,
  created_at      TIMESTAMPTZ NOT NULL,
  details         JSONB NOT NULL,         -- các lần thử, kết quả kiểm tra, câu trả lời
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_ai_runs_order ON ai_runs (order_id, created_at);

CREATE TABLE actions (
  action_id           TEXT PRIMARY KEY,
  merchant_id         TEXT NOT NULL,
  finding_id          TEXT NOT NULL,
  order_id            TEXT NOT NULL,
  action_type         TEXT NOT NULL CHECK (action_type IN ('REFUND', 'LEDGER_FIX', 'CLAIM_CARRIER', 'CLAIM_PROVIDER',
                        'PROVIDER_REQUEST', 'LINK_CORRECTION', 'COLLECT_BALANCE', 'CASH_SHORTAGE_REVIEW', 'WRITE_OFF',
                        'RECEIPT_ENTRY')),
  status              TEXT NOT NULL CHECK (status IN ('PROPOSED', 'REVIEWED', 'APPROVED', 'REJECTED', 'CANCELLED',
                        'COMPLETED_EXTERNALLY', 'PARTLY_RECOVERED', 'CLOSED')),
  amount_vnd          BIGINT NOT NULL CHECK (amount_vnd >= 0),
  recovered_vnd       BIGINT NOT NULL DEFAULT 0 CHECK (recovered_vnd >= 0),
  required_approvals  INTEGER NOT NULL CHECK (required_approvals IN (1, 2)),
  priority            TEXT,
  recipient           TEXT,
  maker               TEXT NOT NULL,      -- user_id, hoặc agent:advisor khi AI viết nháp
  requested_by        TEXT REFERENCES users (user_id),
  ai_run_id           TEXT REFERENCES ai_runs (run_id),
  write_off_for       TEXT REFERENCES actions (action_id),
  created_at          TIMESTAMPTZ NOT NULL,
  updated_at          TIMESTAMPTZ NOT NULL,
  details             JSONB NOT NULL,     -- bản nháp, chứng từ, phản hồi của đối tác
  FOREIGN KEY (finding_id, merchant_id) REFERENCES findings (finding_id, merchant_id),
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_actions_queue ON actions (merchant_id, status);
CREATE INDEX ix_actions_finding ON actions (finding_id);
-- Mỗi đơn chỉ có một đề xuất cùng loại đang xử lý.
CREATE UNIQUE INDEX ux_actions_live ON actions (order_id, action_type)
  WHERE status NOT IN ('REJECTED', 'CANCELLED', 'CLOSED') AND action_type NOT IN ('WRITE_OFF', 'RECEIPT_ENTRY');

CREATE TABLE action_approvals (           -- mới: hiện nằm trong cột JSON của actions
  approval_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  action_id    TEXT NOT NULL REFERENCES actions (action_id),
  level        INTEGER NOT NULL CHECK (level IN (1, 2)),
  decision     TEXT NOT NULL CHECK (decision IN ('approve', 'reject', 'request_info')),
  decided_by   TEXT NOT NULL REFERENCES users (user_id),
  decided_at   TIMESTAMPTZ NOT NULL,
  comment      TEXT,
  voided_at    TIMESTAMPTZ,               -- lượt duyệt bị hủy khi có yêu cầu bổ sung
  CHECK (decision = 'approve' OR comment IS NOT NULL)
);
-- Mỗi lượt một chữ ký còn hiệu lực, và hai lượt phải là hai người khác nhau.
CREATE UNIQUE INDEX ux_approval_level ON action_approvals (action_id, level) WHERE decision = 'approve' AND voided_at IS NULL;
CREATE UNIQUE INDEX ux_approval_person ON action_approvals (action_id, decided_by) WHERE decision = 'approve' AND voided_at IS NULL;

-- ============================================================ 4. Vận hành
CREATE TABLE consents (
  consent_id   TEXT PRIMARY KEY,
  merchant_id  TEXT NOT NULL REFERENCES merchants (merchant_id),
  purpose      TEXT NOT NULL,
  scope        TEXT,
  granted_by   TEXT NOT NULL REFERENCES users (user_id),
  granted_at   TIMESTAMPTZ NOT NULL,
  expires_at   TIMESTAMPTZ NOT NULL,
  revoked_at   TIMESTAMPTZ,
  CHECK (expires_at > granted_at)
);
CREATE INDEX ix_consents_merchant ON consents (merchant_id);

CREATE TABLE chat_turns (
  turn_id          TEXT PRIMARY KEY,
  conversation_id  TEXT NOT NULL,
  user_id          TEXT NOT NULL REFERENCES users (user_id),
  merchant_id      TEXT NOT NULL REFERENCES merchants (merchant_id),
  order_id         TEXT,
  status           TEXT NOT NULL CHECK (status IN ('PENDING', 'ANSWERED', 'SYSTEM_ONLY', 'UNAVAILABLE')),
  question         TEXT NOT NULL,         -- đã che thông tin cá nhân
  answer           TEXT,
  model            TEXT,
  duration_ms      INTEGER,
  created_at       TIMESTAMPTZ NOT NULL,
  details          JSONB NOT NULL,
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);
CREATE INDEX ix_chat_user_day ON chat_turns (user_id, created_at);
CREATE INDEX ix_chat_conversation ON chat_turns (conversation_id, created_at);

-- Không có khóa ngoại: nhật ký phải ghi được cả lần truy cập bị từ chối với mã không tồn tại.
CREATE TABLE audit_log (
  seq          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  ts           TEXT NOT NULL,             -- giữ nguyên chữ, vì nằm trong phần tính mã băm
  event_type   TEXT NOT NULL,
  actor        TEXT NOT NULL,
  merchant_id  TEXT,
  subject_id   TEXT,
  payload      TEXT NOT NULL,             -- giữ nguyên chữ để tính lại được mã băm, không dùng JSONB
  prev_hash    TEXT NOT NULL UNIQUE,      -- mỗi dòng chỉ có một dòng nối sau
  hash         TEXT NOT NULL UNIQUE
);
CREATE INDEX ix_audit_merchant ON audit_log (merchant_id, seq);
CREATE INDEX ix_audit_subject ON audit_log (subject_id, seq);

CREATE TABLE partner_events (             -- tin từ SePay, VNPAY, GHN; mỗi tin chỉ xử lý một lần
  partner      TEXT NOT NULL,
  event_key    TEXT NOT NULL,
  kind         TEXT,
  merchant_id  TEXT,
  order_id     TEXT,                      -- có thể chưa khớp được đơn nào
  amount_vnd   BIGINT,
  outcome      TEXT,
  received_at  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (partner, event_key)
);

CREATE TABLE idempotency (                -- chống bấm hai lần
  user_id     TEXT NOT NULL REFERENCES users (user_id),
  idem_key    TEXT NOT NULL,
  method      TEXT NOT NULL,
  path        TEXT NOT NULL,
  body_hash   TEXT NOT NULL,
  status      INTEGER NOT NULL,
  response    JSONB,
  created_at  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (user_id, idem_key)
);

CREATE TABLE demo_receipts (              -- chỉ dùng cho demo: giả lập tiền về, hoàn tiền, bút toán
  seq          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  merchant_id  TEXT NOT NULL,
  order_id     TEXT NOT NULL,
  kind         TEXT NOT NULL,
  amount_vnd   BIGINT NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL,
  created_by   TEXT NOT NULL,
  FOREIGN KEY (order_id, merchant_id) REFERENCES sales_orders (order_id, merchant_id)
);

CREATE TABLE analysis (                   -- kết quả tổng hợp sẵn của mỗi shop, tính lại được
  merchant_id  TEXT PRIMARY KEY REFERENCES merchants (merchant_id),
  details      JSONB NOT NULL
);

CREATE TABLE once_marks (                 -- việc chỉ làm một lần: nạp dữ liệu nguồn, ghi kết quả đối soát vào nhật ký
  mark        TEXT PRIMARY KEY,
  created_at  TIMESTAMPTZ NOT NULL
);

CREATE TABLE feedback (                   -- góp ý gửi từ nút Góp ý, không cần đăng nhập nên không có khóa ngoại
  feedback_id  TEXT PRIMARY KEY,
  created_at   TIMESTAMPTZ NOT NULL,
  screen       TEXT NOT NULL,
  shop         TEXT NOT NULL,
  role         TEXT NOT NULL,
  order_id     TEXT,
  name         TEXT,
  message      TEXT NOT NULL
);

CREATE TABLE ingest_issues (              -- dòng nguồn bị lỗi khi nạp, có thể mang mã không tồn tại
  issue_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_table  TEXT NOT NULL,
  record_id     TEXT,
  merchant_id   TEXT,
  code          TEXT NOT NULL,
  detail        TEXT
);

-- Nhật ký chỉ được ghi thêm.
CREATE FUNCTION audit_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log chỉ cho ghi thêm';
END $$;
CREATE TRIGGER audit_no_change BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_append_only();
CREATE TRIGGER audit_no_truncate BEFORE TRUNCATE ON audit_log FOR EACH STATEMENT EXECUTE FUNCTION audit_append_only();

-- Khóa đường vào từ API tự động của Supabase: không có quyền nào được mở. Ứng dụng là chủ bảng nên không bị ảnh hưởng.
DO $$ DECLARE t TEXT;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'fms' LOOP
    EXECUTE format('ALTER TABLE fms.%I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
END $$;
