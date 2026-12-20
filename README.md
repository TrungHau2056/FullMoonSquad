# Full Moon Squad · Hack4Biz Round 2

AI Merchant Revenue Assurance Agent, Chủ đề 2.

| Thư mục | Nội dung |
| --- | --- |
| [spec/](spec/) | Đề chính thức, spec MVP, BRD, BPMN và checklist đầu ra nộp bài. |
| [project-plan/](project-plan/) | Timeline theo mã FM, ghi chú mentor và webinar, phân tích dữ liệu tham khảo. |
| [Prototype](docs/index.html) | Demo HTML với bốn ca từ dataset mô phỏng. Tải file xuống và mở bằng trình duyệt. |
| [docs/tech/backend/](docs/tech/backend/README.md) | Kiến trúc, API, database, hướng dẫn test, kết quả test. |
| [backend/](backend/) | Bộ tính đối soát, duyệt, nhật ký, cổng AI (FastAPI). Chạy trên dữ liệu tự dựng `data/fixture/` hoặc dataset của BTC (xem [Chạy trên dataset của BTC](#chạy-trên-dataset-của-btc)). |

Bản hiện tại dùng dữ liệu dựng sẵn. [Đối chiếu luồng với đề và BRD](spec/prototype-review.md). [Checklist hồ sơ](spec/SPEC.md#5-checklist-hồ-sơ-nộp-89).

## Góp ý prototype

Trên [bản Vercel](https://h4b-full-moon-squad.vercel.app), chọn **Góp ý** rồi bấm vào khối cần nhận xét hoặc chọn từ danh sách. Mỗi phản hồi lưu riêng cùng màn hình, cửa hàng và mã đơn đang xem nếu có. Thành viên có quyền truy cập Vercel xem bản ghi trong [kho h4b-demo-feedback](https://vercel.com/celine-luu-team/~/stores/blob/store_RJePhhh5QsdhIjr1).

Để deploy phiên bản có chức năng gửi góp ý, dùng thư mục `docs/` làm thư mục dự án Vercel và kết nối một Vercel Blob store riêng với môi trường production. Khi mở HTML offline, các luồng demo vẫn dùng được. Gửi góp ý cần bản đang chạy trên Vercel.


## Testing

Mở [prototype](docs/index.html) hoặc [bản Vercel](https://h4b-full-moon-squad.vercel.app/). Chọn người kiểm tiền → Kết nối tất cả → Chạy đối soát mẫu. Xem [bốn tình huống và hai merchant](spec/prototype-review.md#bằng-chứng-và-cách-kiểm-tra-bốn-ca) để kiểm tra kết quả, nguồn, ngưỡng duyệt và các giới hạn. Tải lại trang để đặt lại dữ liệu trong phiên.

Chạy kiểm thử UI từ thư mục gốc bằng Node.js, Edge và Playwright Core. Ví dụ trên PowerShell, cài gói kiểm thử bên ngoài thư mục deploy.

```powershell
npm.cmd install --prefix "$env:TEMP/h4b-test" playwright-core@1.66.0
$env:NODE_PATH="$env:TEMP/h4b-test/node_modules"
node tests/prototype.cjs
node tests/prototype.cjs https://h4b-full-moon-squad.vercel.app/
```

Bài kiểm tra dùng cửa sổ 1366 × 800 và 390 × 800. Có kiểm tra kết nối một phần rồi kết nối tất cả, P0 trước, hồ sơ thiếu chứng từ, duyệt lại từ lượt đầu, khoản lớn, sửa sổ dưới ngưỡng, WAIT, các cột nhật ký và đổi cửa hàng. Thử chọn khối góp ý mà không gửi dữ liệu. Bài kiểm tra chưa chạy thuật toán đối soát trên toàn bộ CSV hoặc xác minh bảo mật máy chủ.

## Backend

Cần Python 3.11. Chạy từ thư mục gốc:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd backend; ..\.venv\Scripts\python.exe -m pytest -q        # 401 test; phần Postgres tự bỏ qua nếu thiếu TEST_DATABASE_URL
..\.venv\Scripts\python.exe -m uvicorn app.api.main:app --port 8000
```

Bấm đúp `kiem-thu.cmd` để chạy 45 kịch bản và mở báo cáo trong `reports/`.

**AI thật:** chép `.env.example` thành `.env`, điền `ANTHROPIC_API_KEY`. File `.env` không lên git. Test và `kiem-thu.cmd` luôn dùng AI giả lập nên không tốn tiền.

**Bốn tình huống của đề:** `.venv\Scripts\python.exe scripts\chay_4_ca.py`. Script gọi Claude API (không cấp tool nào cho model) và ghi báo cáo ở `reports/bon-ca-demo.md`. Thêm `--ai mock` để chạy offline, `--ai claude-cli` để dùng subscription qua lệnh `claude -p`. Bật API với AI thật: đặt `LLM_PROVIDER=anthropic` trong `.env` rồi chạy uvicorn. API v1 theo [Sequence Diagram](docs/tech/Sequence_Diagram.md): mô tả ở [docs/tech/backend/api-spec.md](docs/tech/backend/api-spec.md), Swagger ở `http://127.0.0.1:8000/api/v1/docs`.

### Chạy trên dataset của BTC

Gói dữ liệu giả lập của BTC nằm sẵn ở `dataset/ai-merchant-revenue-assurance/` (thiếu file `revenue_assurance.sqlite` vì trùng nội dung với các file CSV). Không sửa file trong gói. Giữ repo ở chế độ riêng tư.

```powershell
# Kiểm số trên 2.400 đơn: trạng thái, tập luyện tập 50 đơn, bảng mã nguyên nhân, bốn ca demo
.venv\Scripts\python.exe scripts\doi_soat_dataset.py
.venv\Scripts\python.exe scripts\doi_soat_dataset.py --data D:\duong\dan\ai-merchant-revenue-assurance

# API trên dataset BTC
$env:DATA_SOURCE="official"; $env:DATA_DIR="$PWD\dataset\ai-merchant-revenue-assurance"
cd backend; ..\.venv\Scripts\python.exe -m uvicorn app.api.main:app --port 8000
```

Hai biến môi trường chọn nguồn: `DATA_SOURCE=csv` (mặc định, `DATA_DIR=data/fixture`) hoặc `DATA_SOURCE=official` với `DATA_DIR` trỏ vào thư mục gói. Bộ test `backend/tests/test_official_dataset.py` tự chạy khi có gói ở đường dẫn trên, hoặc ở `OFFICIAL_DATASET_DIR`.

Cách nối:

- `backend/app/adapters/official.py` là lớp chuyển đổi. Nó đổi tên cột và mã trạng thái của BTC sang mô hình nội bộ, chỉ đọc file và không ghép chứng từ. Dòng payout giữ `line_type` và số tiền có dấu. Payment có thêm trạng thái HELD, PARTIAL, PENDING. Sổ phải thu, kiểm quỹ, dòng hàng và tài khoản ngân hàng vào các bảng tùy chọn. Fixture không có các bảng này nên phần kiểm tương ứng được bỏ qua.
- Ghép chứng từ nằm trong `backend/app/rules/context.py` và theo khóa của `docs/reconciliation-rules.md`. Payout nối sao kê bằng `bank_reference = end_to_end_id`. Dòng payout nối đơn bằng `channel_order_ref` đã bỏ khoảng trắng, không có thì bằng `provider_txn_id`. Khi `order_id` và `provider_order_ref` lệch nhau, hệ thống tin mã phía cổng. Dòng `adjustment` không có mã đơn là chi phí kỳ, chỉ ghi ở cấp batch và không chia vào đơn. Ghi nợ tranh chấp nối về đơn bằng mã đơn kênh trên lệnh ghi nợ. Sao kê không phải doanh thu được phân loại theo tín hiệu cấu trúc: đối tác là chính ngân hàng thì là lãi hoặc phí tài khoản, đối tác là chủ tài khoản thì là góp vốn.
- PII được token hóa khi nạp, gồm tên và số điện thoại khách, tên người trả, tên người chuyển trên sao kê, số tài khoản, email, địa chỉ merchant. Chữ tự do được quét trước khi ghi xuống SQLite. Tên người chuyển và tên người trả dùng chung một loại token nên vẫn so khớp được.

Kết quả tại ngày chốt 02/12/2026:

| | Số đơn |
| --- | ---: |
| MATCHED | 1.813 |
| WAIT (219 IN_TRANSIT và ORD-02400 chưa được hãng thu COD) | 220 |
| Ngoại lệ (OPEN) | 367 |
| Tập luyện tập khớp net và ngày payout | 50/50 |

Cửa hàng đang thiếu 55.150.719 ₫, đang giữ thừa 17.436.254 ₫. Tiền đang về là 125.672.038 ₫, không tính là ngoại lệ.
