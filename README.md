# Full Moon Squad · Hack4Biz Round 2

AI Merchant Revenue Assurance Agent, Chủ đề 2.

| Thư mục | Nội dung |
| --- | --- |
| [spec/](spec/) | Đề chính thức, spec MVP, BRD, BPMN và checklist đầu ra nộp bài. |
| [project-plan/](project-plan/) | Timeline theo mã FM, ghi chú mentor và webinar, phân tích dữ liệu tham khảo. |
| [Prototype](docs/index.html) | Demo HTML với bốn ca từ dataset mô phỏng. Tải file xuống và mở bằng trình duyệt. |

Phần setup và kiểm thử sản phẩm sẽ được bổ sung khi MVP có trong repo. [Checklist hồ sơ](spec/SPEC.md#5-checklist-hồ-sơ-nộp-89).

## Góp ý prototype

Trên [bản Vercel](https://h4b-full-moon-squad.vercel.app), chọn **Góp ý** rồi bấm vào khối cần nhận xét hoặc chọn từ danh sách. Mỗi phản hồi lưu riêng cùng màn hình, cửa hàng và mã đơn đang xem nếu có. Thành viên có quyền truy cập Vercel xem bản ghi trong [kho h4b-demo-feedback](https://vercel.com/celine-luu-team/~/stores/blob/store_RJePhhh5QsdhIjr1).

Để deploy phiên bản có chức năng gửi góp ý, dùng thư mục `docs/` làm thư mục dự án Vercel và kết nối một Vercel Blob store riêng với môi trường production. Khi mở HTML offline, các luồng demo vẫn dùng được. Gửi góp ý cần bản đang chạy trên Vercel.
