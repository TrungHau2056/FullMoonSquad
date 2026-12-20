-- Bản nâng cấp 2: việc shop tự cài đặt (biểu phí, đối soát lại, hạn mức duyệt, kênh, nhân viên, nguồn dữ liệu).
-- Chỉ thêm bảng, không sửa và không xóa gì của schema.sql, nên bản code cũ vẫn chạy được trên database đã nâng cấp.
-- Chạy một lần lúc khởi động (postgres.py, _upgrade). Đã chạy trên database thật rồi thì KHÔNG sửa file này: viết file nâng cấp mới.
SET LOCAL search_path TO fms;

-- Mức phí shop nhập thêm, được ưu tiên hơn hợp đồng gốc trong thời hạn của nó. Không sửa dòng cũ: đổi phí là thêm dòng.
CREATE TABLE fee_versions (
  fee_version_id    TEXT PRIMARY KEY,
  merchant_id       TEXT NOT NULL REFERENCES merchants (merchant_id),
  base_contract_id  TEXT NOT NULL REFERENCES merchant_provider_contracts (contract_id),  -- đối tác, cách trả, loại thẻ, hạn trả lấy từ đây
  percent_bps       INTEGER NOT NULL CHECK (percent_bps BETWEEN 0 AND 3000),
  fixed_fee_vnd     BIGINT NOT NULL CHECK (fixed_fee_vnd BETWEEN 0 AND 10000000),
  commission_bps    INTEGER NOT NULL CHECK (commission_bps BETWEEN 0 AND 5000),
  effective_from    DATE NOT NULL,
  effective_to      DATE,                  -- trống: áp dụng tới khi có mức mới
  source            TEXT NOT NULL CHECK (source IN ('CONTRACT', 'PARTNER_NOTICE', 'MANUAL')),
  affected_orders   INTEGER NOT NULL CHECK (affected_orders >= 0),  -- số đơn dùng mức này, tính lúc nhập
  created_by        TEXT NOT NULL REFERENCES users (user_id),
  created_at        TIMESTAMPTZ NOT NULL,
  verified_by       TEXT REFERENCES users (user_id),  -- chủ shop chưa xác nhận thì chưa dùng để tính
  verified_at       TIMESTAMPTZ,
  voided_by         TEXT REFERENCES users (user_id),
  voided_at         TIMESTAMPTZ,
  details           JSONB NOT NULL,
  CHECK (effective_to IS NULL OR effective_to >= effective_from),
  CHECK ((verified_by IS NULL) = (verified_at IS NULL)),
  CHECK ((voided_by IS NULL) = (voided_at IS NULL))
);
CREATE INDEX ix_fee_versions ON fee_versions (merchant_id, base_contract_id, effective_from);

-- Mỗi lần đối soát lại. Mức phí mới chỉ có hiệu lực với đơn nằm trong một lần chạy sau khi nhập.
-- Đơn được tính theo lần chạy gần nhất có ngày đơn trong khoảng, với đúng các mức phí ghi ở fee_version_ids.
CREATE TABLE reconciliation_runs (
  run_id            TEXT PRIMARY KEY,
  merchant_id       TEXT NOT NULL REFERENCES merchants (merchant_id),
  run_no            INTEGER NOT NULL CHECK (run_no > 0),
  scope             TEXT NOT NULL CHECK (scope IN ('CHANGED', 'ALL')),  -- CHANGED: đơn chưa khớp và đơn có thay đổi
  date_from         DATE NOT NULL,
  date_to           DATE NOT NULL,
  orders_total      INTEGER NOT NULL,
  orders_processed  INTEGER NOT NULL,
  orders_changed    INTEGER NOT NULL,
  fee_version_ids   JSONB NOT NULL,
  rule_version      TEXT NOT NULL,
  requested_by      TEXT NOT NULL REFERENCES users (user_id),
  started_at        TIMESTAMPTZ NOT NULL,
  finished_at       TIMESTAMPTZ NOT NULL,
  details           JSONB NOT NULL,
  UNIQUE (merchant_id, run_no),
  CHECK (date_to >= date_from),
  CHECK (orders_changed <= orders_processed AND orders_processed <= orders_total)
);

CREATE TABLE reconciliation_run_items (    -- đơn có kết quả thay đổi sau lần chạy
  run_id               TEXT NOT NULL REFERENCES reconciliation_runs (run_id),
  order_id             TEXT NOT NULL REFERENCES sales_orders (order_id),
  fee_version_id       TEXT REFERENCES fee_versions (fee_version_id),
  status_before        TEXT NOT NULL,
  status_after         TEXT NOT NULL,
  exposure_before_vnd  BIGINT NOT NULL,
  exposure_after_vnd   BIGINT NOT NULL,
  net_before_vnd       BIGINT,
  net_after_vnd        BIGINT,
  details              JSONB NOT NULL,
  PRIMARY KEY (run_id, order_id)
);

CREATE TABLE approval_settings (
  merchant_id                TEXT PRIMARY KEY REFERENCES merchants (merchant_id),
  single_approver_limit_vnd  BIGINT NOT NULL CHECK (single_approver_limit_vnd BETWEEN 1 AND 1000000),
  second_approver_invite_id  TEXT,         -- người được chỉ định duyệt thay, trong staff_invitations
  updated_by                 TEXT NOT NULL REFERENCES users (user_id),
  updated_at                 TIMESTAMPTZ NOT NULL,
  details                    JSONB NOT NULL
);

CREATE TABLE merchant_channels (           -- kênh shop thêm; kênh có sẵn nằm ở merchants.channels
  merchant_id  TEXT NOT NULL REFERENCES merchants (merchant_id),
  channel      TEXT NOT NULL CHECK (channel IN ('WEB', 'POS', 'SHOPEE', 'TIKTOK', 'LAZADA', 'FACEBOOK')),
  data_source  TEXT NOT NULL CHECK (data_source IN ('oms', 'marketplace', 'file')),
  created_by   TEXT NOT NULL REFERENCES users (user_id),
  created_at   TIMESTAMPTZ NOT NULL,
  details      JSONB NOT NULL,
  PRIMARY KEY (merchant_id, channel)
);

CREATE TABLE staff_invitations (
  invitation_id   TEXT PRIMARY KEY,
  merchant_id     TEXT NOT NULL REFERENCES merchants (merchant_id),
  display_name    TEXT NOT NULL,
  contact_token   TEXT NOT NULL,           -- mã thay thế, không lưu số điện thoại hay email thật
  contact_masked  TEXT NOT NULL,
  role            TEXT NOT NULL CHECK (role IN ('accountant', 'approver2', 'viewer')),
  invited_by      TEXT NOT NULL REFERENCES users (user_id),
  created_at      TIMESTAMPTZ NOT NULL,
  details         JSONB NOT NULL
);
CREATE UNIQUE INDEX ux_invitation_contact ON staff_invitations (merchant_id, contact_token);

CREATE TABLE source_connections (          -- shop đang lấy dữ liệu từng nguồn bằng cách nào (kết nối API đang mô phỏng)
  merchant_id   TEXT NOT NULL REFERENCES merchants (merchant_id),
  source_type   TEXT NOT NULL CHECK (source_type IN ('oms', 'bank', 'books', 'gateway', 'carrier', 'marketplace')),
  mode          TEXT NOT NULL CHECK (mode IN ('api', 'file', 'sample')),
  partner_names JSONB NOT NULL,            -- một nguồn có thể nối nhiều đối tác: ["GHN", "J&T"]
  status        TEXT NOT NULL CHECK (status IN ('ACTIVE', 'PAUSED', 'DISCONNECTED')),
  updated_by    TEXT NOT NULL REFERENCES users (user_id),
  last_synced_at TIMESTAMPTZ,              -- mốc của lần đồng bộ thành công gần nhất; lần sau chỉ lấy thay đổi từ đây
  updated_at    TIMESTAMPTZ NOT NULL,
  details       JSONB NOT NULL,
  PRIMARY KEY (merchant_id, source_type)
);

-- Mỗi lần shop tải một file lên và xác nhận nhập.
CREATE TABLE import_batches (
  import_id       TEXT PRIMARY KEY,
  merchant_id     TEXT NOT NULL REFERENCES merchants (merchant_id),
  source_type     TEXT NOT NULL CHECK (source_type IN ('oms', 'bank', 'books', 'gateway', 'carrier', 'marketplace')),
  file_name       TEXT NOT NULL,
  rows_total      INTEGER NOT NULL,
  rows_new        INTEGER NOT NULL CHECK (rows_new > 0),
  rows_duplicate  INTEGER NOT NULL,
  rows_error      INTEGER NOT NULL,
  rows_matched    INTEGER NOT NULL,        -- dòng nhận ra được đơn hàng
  created_by      TEXT NOT NULL REFERENCES users (user_id),
  created_at      TIMESTAMPTZ NOT NULL,
  details         JSONB NOT NULL,
  CHECK (rows_matched <= rows_new AND rows_new + rows_duplicate + rows_error <= rows_total)
);

-- Từng dòng đã nhập. Khóa chính bảo đảm một giao dịch chỉ ghi nhận một lần, kể cả khi hai người cùng nhập một file.
CREATE TABLE import_rows (
  merchant_id  TEXT NOT NULL REFERENCES merchants (merchant_id),
  source_type  TEXT NOT NULL,
  row_key      TEXT NOT NULL,              -- mã giao dịch, hoặc mã băm của ngày + tiền + nội dung khi file không có mã
  import_id    TEXT NOT NULL REFERENCES import_batches (import_id),
  line_no      INTEGER NOT NULL,
  order_id     TEXT REFERENCES sales_orders (order_id),
  record_date  DATE,
  amount_vnd   BIGINT,
  details      JSONB NOT NULL,
  PRIMARY KEY (merchant_id, source_type, row_key)
);
CREATE INDEX ix_import_rows_batch ON import_rows (import_id);

-- Kế toán chấm câu trả lời và bản nháp của AI: bốn câu hỏi có/không, để đo AI đúng bao nhiêu khi dùng thật.
CREATE TABLE ai_reviews (
  review_id      TEXT PRIMARY KEY,
  merchant_id    TEXT NOT NULL REFERENCES merchants (merchant_id),
  subject_type   TEXT NOT NULL CHECK (subject_type IN ('chat', 'draft')),
  subject_id     TEXT NOT NULL,            -- mã lượt hỏi hoặc mã đề xuất
  amounts_ok     BOOLEAN NOT NULL,
  cause_ok       BOOLEAN NOT NULL,
  evidence_ok    BOOLEAN NOT NULL,
  action_ok      BOOLEAN NOT NULL,
  reviewed_by    TEXT NOT NULL REFERENCES users (user_id),
  created_at     TIMESTAMPTZ NOT NULL,
  details        JSONB NOT NULL,
  UNIQUE (subject_id, reviewed_by)
);

CREATE TABLE shop_setup (
  merchant_id       TEXT PRIMARY KEY REFERENCES merchants (merchant_id),
  completed_by      TEXT REFERENCES users (user_id),
  completed_at      TIMESTAMPTZ,
  fee_confirmed_by  TEXT REFERENCES users (user_id),
  fee_confirmed_at  TIMESTAMPTZ,
  details           JSONB NOT NULL
);

-- Số liệu Tổng quan theo kênh và đối tác: một câu đọc thay vì tải hết các đơn.
CREATE VIEW shop_overview WITH (security_invoker = true) AS
SELECT merchant_id, details->>'channel' AS channel, details->>'provider' AS provider,
       COUNT(*)                                                                            AS orders,
       COUNT(*) FILTER (WHERE status = 'MATCHED')                                          AS matched,
       COUNT(*) FILTER (WHERE status IN ('OPEN', 'NEEDS_REVIEW', 'DATA_MISSING'))          AS need_action,
       SUM(received_vnd)                                                                   AS received_vnd,
       SUM(in_transit_vnd)                                                                 AS in_transit_vnd,
       SUM(GREATEST(open_exposure_vnd, 0)) FILTER (WHERE status NOT IN ('MATCHED', 'WAIT')) AS missing_vnd,
       COUNT(*) FILTER (WHERE days_overdue > 0 AND open_exposure_vnd > 0)                  AS overdue_orders
FROM findings
GROUP BY merchant_id, details->>'channel', details->>'provider';

DO $$ DECLARE t TEXT;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'fms' AND NOT rowsecurity LOOP
    EXECUTE format('ALTER TABLE fms.%I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
END $$;
