# Tài liệu backend

| Muốn biết | Xem |
|---|---|
| Hệ thống chạy thế nào, có hình và ví dụ một đơn | [kien-truc.html](kien-truc.html), mở bằng trình duyệt |
| Kiến trúc, mẫu thiết kế, chỗ mở rộng | [architecture.md](architecture.md) |
| Từng API, quyền, lỗi, tốc độ | [api-spec.md](api-spec.md), hoặc Swagger ở `/api/v1/docs` |
| Prompt, lớp che dữ liệu, kiểm tra kết quả AI | [prompt-engineering.md](prompt-engineering.md) |
| Cần test những gì, bấm thế nào | [huong-dan-kiem-thu.md](huong-dan-kiem-thu.md) |
| Kết quả test, so sánh model, đo tải | [test-report.md](../../data/test-report.md) |
| Bảng trong database | [schema.md](../../data/schema.md) |
| File nào dùng cho việc gì | [mapping.md](../../data/mapping.md) |
| API của đối tác đang mô phỏng | [partner-apis.md](../../data/partner-apis.md) |
| Luồng chi tiết từng bước | [Sequence_Diagram.md](../Sequence_Diagram.md) |

Quy tắc chung:

- Rule tính tiền và ngày. AI chỉ viết chữ, và chữ đó bị kiểm lại trước khi hiện.
- AI không được duyệt. Kế toán hoặc chủ shop duyệt; trên 1.000.000 ₫ hoặc sửa sổ thì cần cả hai, ai trước cũng được. Shop có thể chọn "Kế toán luôn duyệt trước" khi thiết lập.
- Ứng dụng không chuyển tiền, không ghi sổ, không gửi gì cho đối tác.
- Đẩy code lên `main` là web tự cập nhật.
