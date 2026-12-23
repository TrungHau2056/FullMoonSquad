-- Bản nâng cấp 5: cán bộ VPBank gửi đề xuất dịch vụ tới chủ shop.
-- Chỉ thêm bảng, không sửa gì của các file schema trước, nên bản code cũ vẫn chạy được trên database đã nâng cấp.
-- Chạy một lần lúc khởi động (postgres.py, _upgrade). Đã chạy trên database thật rồi thì KHÔNG sửa file này: viết file nâng cấp mới.
SET LOCAL search_path TO fms;

CREATE TABLE service_offers (
  offer_id     TEXT PRIMARY KEY,
  merchant_id  TEXT NOT NULL REFERENCES merchants (merchant_id),
  product      TEXT NOT NULL CHECK (product IN ('MerchantQR', 'EcomPay', 'SmartPOS', 'ACCOUNT')),
  message      TEXT NOT NULL,             -- đã che số điện thoại và email
  status       TEXT NOT NULL CHECK (status IN ('SENT', 'READ', 'INTERESTED', 'DECLINED')),
  sent_by      TEXT NOT NULL REFERENCES users (user_id),
  sent_at      TIMESTAMPTZ NOT NULL,
  answered_by  TEXT REFERENCES users (user_id),
  answered_at  TIMESTAMPTZ,
  details      JSONB NOT NULL,
  CHECK ((answered_at IS NOT NULL) = (status IN ('INTERESTED', 'DECLINED')))
);
CREATE INDEX ix_offers_merchant ON service_offers (merchant_id, sent_at);
-- Mỗi dịch vụ chỉ có một đề xuất đang chờ shop trả lời.
CREATE UNIQUE INDEX ux_offers_open ON service_offers (merchant_id, product) WHERE status IN ('SENT', 'READ');
ALTER TABLE service_offers ENABLE ROW LEVEL SECURITY;
