# Kiến trúc

Tài liệu này mô tả code đang chạy. Bản có hình và ví dụ từng bước: [kien-truc.html](kien-truc.html).

## 1. Các khối

```mermaid
flowchart LR
  UI["Giao diện<br/>ui/, backend/app/web/"] -->|HTTPS, token| GW["Cửa vào<br/>api/"]
  SRC["Nguồn dữ liệu<br/>bộ của BTC, file shop tải lên"] --> ING["Nạp, che thông tin cá nhân<br/>ingest/, adapters/, services/imports.py"]
  ING --> LOCAL[("Kho đọc<br/>SQLite cạnh máy chủ")]
  LOCAL --> RULES["Rule đối soát<br/>rules/"]
  RULES --> LOCAL
  GW --> LOCAL
  GW --> SVC["Biểu phí, đối soát lại, cài đặt<br/>services/"]
  SVC --> RULES
  GW --> APR["Đề xuất và duyệt<br/>approvals/"]
  GW --> CHAT["Trợ lý hỏi đáp<br/>chat/"]
  GW --> AGENT["Investigator, Advisor<br/>agents/"]
  AGENT --> AIGW["AI gateway<br/>ai_gateway/"]
  CHAT --> AIGW
  AIGW --> LLM["Claude Sonnet 5.5"]
  AIGW --> VAL["Kiểm kết quả AI<br/>validator/, chat/checks.py"]
  VAL --> APR
  APR --> PG[("Kho việc đã làm và nhật ký<br/>Supabase Postgres")]
  SVC --> PG
  CHAT --> PG
```

| Khối | Thư mục | Việc chính | Không được làm |
|---|---|---|---|
| Cửa vào | `api/` | Kiểm token, quyền, shop, dữ liệu gửi lên; chặn gửi trùng | Tính tiền |
| Nạp dữ liệu | `ingest/`, `adapters/official.py` | Đọc file, bỏ dòng trùng, thay tên và số điện thoại bằng mã | Đưa tên khách vào kho chính |
| Rule | `rules/` | Tiền phải nhận, hạn trả, trạng thái, nguyên nhân, việc đề xuất | Gọi AI |
| Dịch vụ | `services/` | Nhập file, biểu phí, đối soát lại, cài đặt shop, chấm AI | Sửa dữ liệu gốc |
| Agent | `agents/` | Gom chứng từ, giữ prompt, cho viết lại một lần | Duyệt |
| Trợ lý | `chat/` | 7 hàm tra cứu, 1 hàm chuẩn bị việc, trả lời dần | Tự tạo việc |
| AI gateway | `ai_gateway/` | Nơi duy nhất gọi model; lọc trường, chặn thông tin cá nhân | Gửi dữ liệu shop khác |
| Kiểm kết quả | `validator/`, `chat/checks.py` | So số tiền, ngày, mã, ý nghĩa câu với kết quả của rule | Sửa hộ AI |
| Duyệt | `approvals/` | Ai được duyệt, cần mấy người, đóng ca, consent | Chuyển tiền, ghi sổ |
| Nhật ký | `events.py`, `audit/` | Ghi sự kiện, mỗi dòng có mã băm của dòng trước | Sửa, xóa dòng cũ |
| Lắp ráp | `container.py` | Chọn nguồn dữ liệu, kho, model theo biến môi trường | Chứa nghiệp vụ |

## 2. Dữ liệu nằm ở đâu

| Dữ liệu | Nơi lưu | Vì sao |
|---|---|---|
| Đơn, chứng từ, kết quả của rule | SQLite cạnh máy chủ, có bản sao ở Postgres | Tính lại được bất cứ lúc nào, đọc nhanh |
| Đề xuất, chữ ký, nhật ký, consent, hỏi đáp, file đã nhập, mức phí, cài đặt | Supabase Postgres | Không tính lại được. Vercel chạy nhiều máy chủ nên cần kho chung |
| Tên, số điện thoại gốc của khách | Kho riêng `vault.db` trên máy chủ | Không đưa lên Supabase |

Mỗi request kiểm dấu thay đổi của shop: máy chủ khác vừa nhập file hoặc đối soát lại thì máy này tính lại shop đó trước khi trả lời. Chi tiết bảng: [schema.md](../../data/schema.md).

## 3. Kết quả đổi khi nào

```mermaid
sequenceDiagram
  actor K as Kế toán
  actor C as Chủ shop
  participant API
  participant R as Rule
  participant P as Postgres
  K->>API: Tải sao kê, confirm = false
  API->>R: Tính thử
  API-->>K: Dòng mới, trùng, lỗi, đơn sẽ đổi
  K->>API: Gửi lại, confirm = true
  API->>P: Lưu dòng mới, ghi nhật ký
  API->>R: Đối soát lại shop
  API-->>K: Số đơn đổi kết quả
  K->>API: Nhập mức phí mới
  API->>P: Lưu, chờ xác nhận
  C->>API: Xác nhận biểu phí
  K->>API: Đối soát lại, dry_run = true
  API-->>K: Số đơn sẽ tính, số đơn bỏ qua
  K->>API: Đối soát lại
  API->>R: Tính với mức phí đã xác nhận
  API->>P: Lưu lần chạy, đơn nào đổi, trước và sau
```

Dữ liệu gốc không bị sửa. File nhập thêm và mức phí mới nằm ở bảng riêng, ghép vào lúc tính. Vì vậy luôn biết kết quả đổi do đâu, và hủy một mức phí thì lần chạy sau trở về như cũ.

## 4. Mẫu thiết kế

| Mẫu | Ở đâu | Vì sao |
|---|---|---|
| Ports and adapters | `ports.py`, `adapters/`, `container.py` | Đổi nguồn dữ liệu, kho hoặc model mà không sửa rule |
| Chuỗi trách nhiệm | `rules/classifiers.py`, 20 luật theo thứ tự | Mỗi đơn nhận đúng một kết luận. Thêm luật là thêm một lớp, không sửa luật cũ |
| Máy trạng thái | `approvals/fsm.py` | Mọi đường tới "Đã duyệt" đều qua kiểm người lập khác người duyệt |
| Phát sự kiện | `events.py` | Nghiệp vụ chỉ phát sự kiện, nhật ký tự nhận |
| Kho theo shop | `repository.py`, `db.MerchantScope` | Mọi câu đọc đều cần mã shop lấy từ phiên đăng nhập |
| Bọc lỗi giả | `adapters/llm/faulty.py` | Cho AI trả lời sai có chủ đích để chứng minh lớp kiểm tra chặn được |

## 5. Muốn thêm thì làm gì

| Thêm | Làm |
|---|---|
| Nguồn dữ liệu | Viết một lớp có `ingest()`, đăng ký ở `adapters/sources.py`, chọn bằng `DATA_SOURCE` |
| Nguyên nhân mới | Một lớp `@register(order=…)` trong `rules/classifiers.py` và một dòng trong `rules/routing.py` |
| Model khác | Một lớp có `complete()`, chọn bằng `LLM_PROVIDER` |
| Hàm cho trợ lý | Một hàm `@tool` trong `chat/tools.py` |
| Nhóm dữ liệu trợ lý được đọc | Biến `CHAT_DATA` |
| Đơn tại quầy | Có sẵn trong demo. Đặt `ONLINE_ONLY=1` để chỉ xem online và ca ORD-00219. |
| Đăng nhập thật | Thay `Sessions` trong `api/security.py`, giữ `Gate.check` |

## 6. Chưa có

- Kết nối API thật tới đối tác: đang mô phỏng.
- Lịch tự chạy mỗi đêm: đang chạy khi khởi động, khi nhập sao kê và khi bấm "Đối soát lại".
- Đăng nhập thật: đang dùng tài khoản mẫu.
- Chỉ sao kê ngân hàng nhập thêm mới đổi kết quả đơn; các nguồn khác mới lưu lại.

## 7. Tham khảo

1. Hexagonal architecture: https://en.wikipedia.org/wiki/Hexagonal_architecture_(software)
2. Martin Fowler, Rules Engine: https://www.martinfowler.com/bliki/RulesEngine.html
3. Evans, Fowler, Specifications: https://martinfowler.com/apsupp/spec.pdf
