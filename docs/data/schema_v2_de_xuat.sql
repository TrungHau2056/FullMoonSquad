-- ĐỀ XUẤT, chưa chạy trên database thật. Chạy sau schema.sql (34 bảng đang dùng), chỉ thêm, không xóa hay sửa dữ liệu đang có.
-- Phục vụ các màn hiện mới lưu trong trình duyệt: nhập file, kết nối, biểu phí, đối soát lại, kênh bán, phân quyền, liên hệ đối tác.

BEGIN;
SET LOCAL search_path TO fms;
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;   -- để chặn hai mức phí trùng kỳ
SET LOCAL search_path TO fms, public;

-- ============================================================ 1. Nhập dữ liệu
CREATE TABLE source_connections (          -- mỗi nguồn của shop đang lấy dữ liệu bằng cách nào, tới đâu rồi
  connection_id    TEXT PRIMARY KEY,
  merchant_id      TEXT NOT NULL REFERENCES merchants (merchant_id),
  source_type      TEXT NOT NULL CHECK (source_type IN ('oms', 'bank', 'books', 'gateway', 'carrier', 'marketplace')),
  mode             TEXT NOT NULL CHECK (mode IN ('api', 'file')),
  partner_name     TEXT NOT NULL,          -- KiotViet, MISA, VPBank...
  status           TEXT NOT NULL CHECK (status IN ('ACTIVE', 'PAUSED', 'ERROR', 'DISCONNECTED')),
  secret_ref       TEXT,                   -- tên khóa trong kho bí mật, không phải khóa thật
  sync_cursor      TEXT,                   -- mốc của lần đồng bộ thành công gần nhất, lần sau lấy từ đây
  last_success_at  TIMESTAMPTZ,
  last_error       TEXT,
  created_by       TEXT NOT NULL REFERENCES users (user_id),
  created_at       TIMESTAMPTZ NOT NULL,
  UNIQUE (connection_id, merchant_id),
  CHECK (mode = 'api' OR sync_cursor IS NULL)
);
CREATE UNIQUE INDEX ux_connection_live ON source_connections (merchant_id, source_type, partner_name)
  WHERE status <> 'DISCONNECTED';

CREATE TABLE import_batches (              -- một lần tải file hoặc một lần đồng bộ API
  batch_id         TEXT PRIMARY KEY,
  merchant_id      TEXT NOT NULL REFERENCES merchants (merchant_id),
  connection_id    TEXT NOT NULL,
  status           TEXT NOT NULL CHECK (status IN ('PREVIEW', 'CONFIRMED', 'CANCELLED', 'FAILED')),
  file_name        TEXT,
  file_sha256      TEXT,
  column_map       JSONB,                  -- cột trong file → trường chuẩn, người dùng sửa được
  period_from      DATE,
  period_to        DATE,
  rows_total       INTEGER NOT NULL DEFAULT 0 CHECK (rows_total >= 0),
  rows_valid       INTEGER NOT NULL DEFAULT 0,
  rows_error       INTEGER NOT NULL DEFAULT 0,
  rows_duplicate   INTEGER NOT NULL DEFAULT 0,
  created_by       TEXT NOT NULL REFERENCES users (user_id),
  created_at       TIMESTAMPTZ NOT NULL,
  confirmed_at     TIMESTAMPTZ,
  UNIQUE (batch_id, merchant_id),
  FOREIGN KEY (connection_id, merchant_id) REFERENCES source_connections (connection_id, merchant_id),
  CHECK (rows_total = rows_valid + rows_error + rows_duplicate),
  CHECK ((status = 'CONFIRMED') = (confirmed_at IS NOT NULL)),
  CHECK (period_to >= period_from)
);
CREATE INDEX ix_batches_merchant ON import_batches (merchant_id, created_at);
-- Cùng một file chỉ được xác nhận một lần.
CREATE UNIQUE INDEX ux_batch_file ON import_batches (connection_id, file_sha256)
  WHERE status = 'CONFIRMED' AND file_sha256 IS NOT NULL;

CREATE TABLE import_rows (                 -- từng dòng của lần nhập, để xem trước và tra lại dòng bị bỏ
  batch_id     TEXT NOT NULL REFERENCES import_batches (batch_id),
  row_no       INTEGER NOT NULL CHECK (row_no > 0),
  result       TEXT NOT NULL CHECK (result IN ('VALID', 'ERROR', 'DUPLICATE')),
  natural_key  TEXT,                       -- mã giao dịch của đối tác, dùng để phát hiện trùng
  error_code   TEXT,
  error_field  TEXT,
  data         JSONB NOT NULL,             -- đã chuẩn hóa ngày, tiền và che thông tin người mua
  PRIMARY KEY (batch_id, row_no),
  CHECK (result <> 'ERROR' OR error_code IS NOT NULL)
);

-- ============================================================ 2. Biểu phí
-- merchant_provider_contracts giữ hợp đồng gốc. Mức phí shop nhập thêm nằm ở đây và được ưu tiên trong thời hạn của nó.
-- Không sửa dòng cũ: đổi phí là thêm dòng mới, nhập sai thì hủy (voided_at) rồi thêm dòng khác.
CREATE TABLE fee_versions (
  fee_version_id    TEXT PRIMARY KEY,
  merchant_id       TEXT NOT NULL REFERENCES merchants (merchant_id),
  base_contract_id  TEXT NOT NULL REFERENCES merchant_provider_contracts (contract_id),  -- đối tác, cách trả, loại thẻ, SLA lấy từ đây
  fee_scope         TEXT NOT NULL,         -- đối tác|cách trả|loại thẻ, do backend ghép từ hợp đồng gốc
  percent_bps       INTEGER NOT NULL CHECK (percent_bps BETWEEN 0 AND 3000),
  fixed_fee_vnd     BIGINT NOT NULL DEFAULT 0 CHECK (fixed_fee_vnd >= 0),
  commission_bps    INTEGER NOT NULL DEFAULT 0 CHECK (commission_bps BETWEEN 0 AND 5000),
  payment_fee_bps   INTEGER NOT NULL DEFAULT 0 CHECK (payment_fee_bps BETWEEN 0 AND 3000),
  withholding_bps   INTEGER NOT NULL DEFAULT 0 CHECK (withholding_bps BETWEEN 0 AND 3000),
  effective_from    DATE NOT NULL,
  effective_to      DATE,                  -- trống: áp dụng tới khi có bản mới
  source            TEXT NOT NULL CHECK (source IN ('CONTRACT', 'PARTNER_NOTICE', 'MANUAL')),
  source_ref        TEXT,                  -- số hợp đồng, số thông báo
  created_by        TEXT NOT NULL REFERENCES users (user_id),
  created_at        TIMESTAMPTZ NOT NULL,
  verified_by       TEXT REFERENCES users (user_id),  -- chưa xác nhận thì chưa dùng để tính
  verified_at       TIMESTAMPTZ,
  voided_at         TIMESTAMPTZ,
  CHECK (effective_to >= effective_from),
  CHECK ((verified_by IS NULL) = (verified_at IS NULL)),
  CHECK (source = 'MANUAL' OR source_ref IS NOT NULL),
  CONSTRAINT ex_fee_period EXCLUDE USING gist (
    merchant_id WITH =, fee_scope WITH =, daterange(effective_from, effective_to, '[]') WITH &&
  ) WHERE (voided_at IS NULL)
);

-- ============================================================ 3. Đối soát lại
CREATE TABLE reconciliation_runs (
  run_id            TEXT PRIMARY KEY,
  merchant_id       TEXT NOT NULL REFERENCES merchants (merchant_id),
  trigger           TEXT NOT NULL CHECK (trigger IN ('MANUAL', 'IMPORT', 'FEE_CHANGE', 'REFUND', 'SCHEDULED')),
  import_batch_id   TEXT,
  fee_version_id    TEXT REFERENCES fee_versions (fee_version_id),
  scope             TEXT NOT NULL CHECK (scope IN ('CHANGED', 'ALL')),  -- CHANGED: đơn mới, đơn chưa khớp, đơn có thay đổi
  date_from         DATE NOT NULL,
  date_to           DATE NOT NULL,
  status            TEXT NOT NULL CHECK (status IN ('QUEUED', 'RUNNING', 'DONE', 'FAILED')),
  orders_total      INTEGER NOT NULL DEFAULT 0,
  orders_processed  INTEGER NOT NULL DEFAULT 0,
  orders_skipped    INTEGER NOT NULL DEFAULT 0,
  orders_changed    INTEGER NOT NULL DEFAULT 0,
  rule_version      TEXT NOT NULL,
  requested_by      TEXT REFERENCES users (user_id),  -- trống khi hệ thống tự chạy
  started_at        TIMESTAMPTZ NOT NULL,
  finished_at       TIMESTAMPTZ,
  error_code        TEXT,
  FOREIGN KEY (import_batch_id, merchant_id) REFERENCES import_batches (batch_id, merchant_id),
  CHECK (date_to >= date_from),
  CHECK (orders_processed + orders_skipped <= orders_total),
  CHECK (trigger <> 'MANUAL' OR requested_by IS NOT NULL),
  CHECK ((status IN ('DONE', 'FAILED')) = (finished_at IS NOT NULL))
);
CREATE INDEX ix_runs_merchant ON reconciliation_runs (merchant_id, started_at);
-- Mỗi shop chỉ có một lần chạy tại một thời điểm.
CREATE UNIQUE INDEX ux_run_live ON reconciliation_runs (merchant_id) WHERE status IN ('QUEUED', 'RUNNING');

CREATE TABLE reconciliation_run_items (    -- kết quả từng đơn thay đổi thế nào sau mỗi lần chạy
  run_id               TEXT NOT NULL REFERENCES reconciliation_runs (run_id),
  order_id             TEXT NOT NULL REFERENCES sales_orders (order_id),
  status_before        TEXT,               -- trống: đơn mới
  status_after         TEXT NOT NULL,
  exposure_before_vnd  BIGINT,
  exposure_after_vnd   BIGINT NOT NULL,
  net_before_vnd       BIGINT,
  net_after_vnd        BIGINT,
  reason               TEXT NOT NULL CHECK (reason IN ('NEW', 'UNMATCHED', 'FEE_CHANGED', 'REFUND', 'NEW_EVIDENCE', 'FULL_RUN')),
  PRIMARY KEY (run_id, order_id)
);
CREATE INDEX ix_run_items_order ON reconciliation_run_items (order_id);

-- ============================================================ 4. Cài đặt của shop
CREATE TABLE merchant_channels (           -- thay cho chuỗi merchants.channels
  merchant_id  TEXT NOT NULL REFERENCES merchants (merchant_id),
  channel      TEXT NOT NULL,
  data_source  TEXT NOT NULL CHECK (data_source IN ('oms', 'marketplace', 'file')),
  active       BOOLEAN NOT NULL DEFAULT TRUE,
  created_by   TEXT REFERENCES users (user_id),  -- trống: có sẵn trong dữ liệu gốc
  created_at   TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (merchant_id, channel)
);

CREATE TABLE approval_settings (
  merchant_id                TEXT PRIMARY KEY REFERENCES merchants (merchant_id),
  single_approver_limit_vnd  BIGINT NOT NULL DEFAULT 1000000 CHECK (single_approver_limit_vnd BETWEEN 0 AND 1000000),
  second_approver_id         TEXT REFERENCES users (user_id),  -- người được chỉ định khi shop không có kế toán
  updated_by                 TEXT NOT NULL REFERENCES users (user_id),
  updated_at                 TIMESTAMPTZ NOT NULL
);

CREATE TABLE staff_invitations (
  invitation_id  TEXT PRIMARY KEY,
  merchant_id    TEXT NOT NULL REFERENCES merchants (merchant_id),
  contact_token  TEXT NOT NULL,            -- mã thay thế của số điện thoại hoặc email
  role           TEXT NOT NULL CHECK (role IN ('accountant', 'approver2', 'viewer')),
  invited_by     TEXT NOT NULL REFERENCES users (user_id),
  created_at     TIMESTAMPTZ NOT NULL,
  expires_at     TIMESTAMPTZ NOT NULL,
  accepted_by    TEXT REFERENCES users (user_id),
  accepted_at    TIMESTAMPTZ,
  revoked_at     TIMESTAMPTZ,
  CHECK (expires_at > created_at),
  CHECK ((accepted_by IS NULL) = (accepted_at IS NULL))
);
CREATE UNIQUE INDEX ux_invitation_live ON staff_invitations (merchant_id, contact_token)
  WHERE accepted_at IS NULL AND revoked_at IS NULL;

ALTER TABLE users DROP CONSTRAINT users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
  CHECK (role IN ('owner', 'accountant', 'approver2', 'viewer', 'rm', 'agent'));

-- ============================================================ 5. Liên hệ đối tác
CREATE TABLE partner_contacts (
  contact_id   TEXT PRIMARY KEY,
  merchant_id  TEXT REFERENCES merchants (merchant_id),  -- trống: đầu mối chung của đối tác
  provider     TEXT NOT NULL REFERENCES providers (provider),
  purpose      TEXT NOT NULL CHECK (purpose IN ('COD_CLAIM', 'FEE_DISPUTE', 'PAYOUT', 'REFUND')),
  method       TEXT NOT NULL CHECK (method IN ('email', 'phone', 'portal')),
  address      TEXT NOT NULL,              -- địa chỉ của bộ phận hỗ trợ, không phải cá nhân người mua
  source_ref   TEXT NOT NULL,              -- lấy từ hợp đồng hay trang nào
  verified_by  TEXT REFERENCES users (user_id),
  verified_at  TIMESTAMPTZ,
  active       BOOLEAN NOT NULL DEFAULT TRUE,
  CHECK ((verified_by IS NULL) = (verified_at IS NULL))
);
CREATE INDEX ix_contacts_lookup ON partner_contacts (provider, purpose) WHERE active;

ALTER TABLE actions ADD COLUMN contact_id TEXT REFERENCES partner_contacts (contact_id);
ALTER TABLE actions ADD COLUMN contact_confirmed_by TEXT REFERENCES users (user_id);
ALTER TABLE actions ADD COLUMN contact_confirmed_at TIMESTAMPTZ;

-- ============================================================ 6. Tổng quan theo kênh
CREATE TABLE business_holidays (           -- hiện ngày lễ nằm trong code (rules/calendar.py)
  holiday  DATE PRIMARY KEY,
  name     TEXT NOT NULL
);
INSERT INTO business_holidays VALUES ('2026-09-02', 'Quốc khánh');

CREATE VIEW v_channel_overview WITH (security_invoker = true) AS
WITH payout AS (                           -- ngày tiền của từng đơn vào ngân hàng
  SELECT p.merchant_id, p.order_id, MIN(b.booking_date) AS paid_on
  FROM payments p
  JOIN settlement_lines l ON l.merchant_id = p.merchant_id AND l.provider_txn_id = p.provider_txn_id
  JOIN settlements s ON s.settlement_id = l.settlement_id
  JOIN bank_statement b ON b.merchant_id = s.merchant_id AND b.end_to_end_id = s.bank_reference
  WHERE l.net_vnd > 0
  GROUP BY p.merchant_id, p.order_id),
orders AS (
  SELECT o.merchant_id, o.channel, o.gmv_vnd, o.customer_payable_vnd, f.status, f.open_exposure_vnd, f.in_transit_vnd,
         CASE WHEN f.details ->> 'contractual_net_vnd' IS NOT NULL THEN  -- đơn chưa thu được tiền thì chưa có phí
           (f.details -> 'net_breakdown' ->> 'processing_fee')::bigint
           + (f.details -> 'net_breakdown' ->> 'commission')::bigint
           + (f.details -> 'net_breakdown' ->> 'withholding')::bigint END AS fee_vnd,
         CASE WHEN y.paid_on IS NOT NULL THEN
           (SELECT COUNT(*) FROM generate_series((o.order_time AT TIME ZONE 'Asia/Ho_Chi_Minh')::date + 1, y.paid_on, '1 day') d
            WHERE EXTRACT(ISODOW FROM d) < 6 AND NOT EXISTS (SELECT 1 FROM business_holidays h WHERE h.holiday = d::date))
         END AS days_to_cash
  FROM sales_orders o
  JOIN findings f ON f.order_id = o.order_id
  LEFT JOIN payout y ON y.merchant_id = o.merchant_id AND y.order_id = o.order_id)
SELECT merchant_id, channel,
       COUNT(*)                                                              AS orders,
       COUNT(*) FILTER (WHERE status = 'MATCHED')                            AS matched_orders,
       ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'MATCHED') / COUNT(*), 1) AS match_rate_pct,
       SUM(gmv_vnd)                                                          AS gmv_vnd,
       SUM(fee_vnd)                                                          AS fee_vnd,
       ROUND(100.0 * SUM(fee_vnd) / NULLIF(SUM(customer_payable_vnd) FILTER (WHERE fee_vnd IS NOT NULL), 0), 2)  AS fee_rate_pct,
       SUM(GREATEST(open_exposure_vnd, 0))                                   AS receivable_vnd,
       SUM(in_transit_vnd)                                                   AS in_transit_vnd,
       ROUND(AVG(days_to_cash), 2)                                           AS avg_business_days_to_cash
FROM orders
GROUP BY merchant_id, channel;

DO $$ DECLARE t TEXT;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'fms' AND NOT rowsecurity LOOP
    EXECUTE format('ALTER TABLE fms.%I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
END $$;
COMMIT;
