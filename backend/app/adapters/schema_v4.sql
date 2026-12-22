-- Bản nâng cấp 4: tiến độ tư vấn dịch vụ của cán bộ VPBank.
-- Chỉ thêm bảng, không sửa gì của các file schema trước, nên bản code cũ vẫn chạy được trên database đã nâng cấp.
-- Chạy một lần lúc khởi động (postgres.py, _upgrade). Đã chạy trên database thật rồi thì KHÔNG sửa file này: viết file nâng cấp mới.
SET LOCAL search_path TO fms;

-- Mỗi shop, mỗi dịch vụ một dòng. Không có số tiền và không có ghi chú tự do, để không lưu nhầm thông tin riêng của shop.
CREATE TABLE bank_leads (
  merchant_id  TEXT NOT NULL REFERENCES merchants (merchant_id),
  product      TEXT NOT NULL CHECK (product IN ('MerchantQR', 'EcomPay', 'SmartPOS', 'ACCOUNT')),
  stage        TEXT NOT NULL CHECK (stage IN ('NEW', 'CONTACTED', 'INTERESTED', 'PILOT', 'ACTIVE', 'DECLINED')),
  updated_by   TEXT NOT NULL REFERENCES users (user_id),
  updated_at   TIMESTAMPTZ NOT NULL,
  details      JSONB NOT NULL,
  PRIMARY KEY (merchant_id, product)
);
ALTER TABLE bank_leads ENABLE ROW LEVEL SECURITY;
