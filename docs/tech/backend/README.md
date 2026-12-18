# Thiết kế backend v0

Bốn tài liệu trong thư mục này viết cho prototype cũ (trước 16/12). Phần lõi vẫn đúng: rule tính tiền, che dữ liệu cá nhân, cổng AI, kiểm tra kết quả AI, nhật ký chuỗi hash, cô lập merchant.

Các phần sẽ đổi theo [Sequence Diagram](../Sequence_Diagram.md) và [Use Cases](../../product/Use_Cases.md):

- Trạng thái ca: MATCHED, WAIT, OPEN, NEEDS_REVIEW, DATA_MISSING.
- Trạng thái đề xuất: thêm REVIEWED, CANCELLED, COMPLETED_EXTERNALLY, PARTLY_RECOVERED, CLOSED và "yêu cầu bổ sung".
- Kế toán lập và tự duyệt trong hạn mức, chủ shop duyệt cuối khi vượt hạn mức hoặc sửa sổ.
- App không gửi hồ sơ cho đối tác. Người làm ngoài app rồi ghi kết quả.
- API mới: `/imports`, `/findings/{id}/draft`, `/actions/{id}/outcome`.
- ORD-00219 exposure phải là 0.
