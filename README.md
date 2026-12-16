# Full Moon Squad · Hack4Biz Round 2

AI Merchant Revenue Assurance Agent, Chủ đề 2.

| Thư mục | Nội dung |
| --- | --- |
| [spec/](spec/) | Đề chính thức, spec MVP, BRD, BPMN và checklist đầu ra nộp bài. |
| [project-plan/](project-plan/) | Timeline theo mã FM, ghi chú mentor và webinar, phân tích dữ liệu tham khảo. |
| [Prototype](docs/index.html) | Demo HTML với bốn ca từ dataset mô phỏng. Tải file xuống và mở bằng trình duyệt. |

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
