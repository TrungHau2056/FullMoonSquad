-- Bản nâng cấp 3: việc shop tự ghi ở màn Việc cần làm.
-- Chỉ thêm bảng, không sửa gì của schema.sql và schema_v2.sql, nên bản code cũ vẫn chạy được trên database đã nâng cấp.
-- Chạy một lần lúc khởi động (postgres.py, _upgrade). Đã chạy trên database thật rồi thì KHÔNG sửa file này: viết file nâng cấp mới.
SET LOCAL search_path TO fms;

-- Tách khỏi actions: không có số tiền, không qua duyệt, không ảnh hưởng kết quả đối soát.
CREATE TABLE own_tasks (
  task_id      TEXT PRIMARY KEY,
  merchant_id  TEXT NOT NULL REFERENCES merchants (merchant_id),
  title        TEXT NOT NULL,
  assignee     TEXT NOT NULL CHECK (assignee IN ('owner', 'accountant')),
  due_on       DATE NOT NULL,
  order_id     TEXT REFERENCES sales_orders (order_id),  -- trống: việc không gắn với đơn nào
  status       TEXT NOT NULL CHECK (status IN ('TODO', 'WAITING', 'DONE')),
  created_by   TEXT NOT NULL REFERENCES users (user_id),
  created_at   TIMESTAMPTZ NOT NULL,
  details      JSONB NOT NULL
);
CREATE INDEX ix_own_tasks_merchant ON own_tasks (merchant_id);
ALTER TABLE own_tasks ENABLE ROW LEVEL SECURITY;
