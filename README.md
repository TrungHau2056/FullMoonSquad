# Full Moon Squad · Hack4Biz Round 2

AI Merchant Revenue Assurance Agent, Chủ đề 2.

| Thư mục | Nội dung |
| --- | --- |
| [spec/](spec/) | Đề chính thức, spec MVP, BRD, BPMN và checklist đầu ra nộp bài. |
| [project-plan/](project-plan/) | Timeline theo mã FM, ghi chú mentor và webinar, phân tích dữ liệu tham khảo. |
| [Prototype](docs/index.html) | Demo HTML với bốn ca từ dataset mô phỏng. Tải file xuống và mở bằng trình duyệt. |
| [backend/](backend/) | Bộ tính đối soát, duyệt, nhật ký, cổng AI (FastAPI, bản v0 lấy lại từ prototype cũ). Đang chạy trên dữ liệu tự dựng `data/fixture/`, chưa nối dataset đề. |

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
cd backend; ..\.venv\Scripts\python.exe -m pytest -q        # 144 test
..\.venv\Scripts\python.exe -m uvicorn app.api.main:app --port 8000
```

Bấm đúp `kiem-thu.cmd` để chạy 45 kịch bản và mở báo cáo trong `reports/`.

**AI thật:** chép `.env.example` thành `.env`, điền `ANTHROPIC_API_KEY`. File `.env` không lên git. Test và `kiem-thu.cmd` luôn dùng AI giả lập nên không tốn tiền.

**Bốn tình huống của đề:** `.venv\Scripts\python.exe scripts\chay_4_ca.py`. Script gọi Claude API (không cấp tool nào cho model) và ghi báo cáo ở `reports/bon-ca-demo.md`. Thêm `--ai mock` để chạy offline, `--ai claude-cli` để dùng subscription qua lệnh `claude -p`. Bật API với AI thật: đặt `LLM_PROVIDER=anthropic` trong `.env` rồi chạy uvicorn. API v1 theo [Sequence Diagram](docs/tech/Sequence_Diagram.md): mô tả ở [docs/tech/backend/api-spec.md](docs/tech/backend/api-spec.md), Swagger ở `http://127.0.0.1:8000/api/v1/docs`.
