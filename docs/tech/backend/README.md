# Thiết kế backend v0

Bốn tài liệu trong thư mục này viết cho prototype cũ (trước 16/12). Phần lõi vẫn đúng: rule tính tiền, che dữ liệu cá nhân, cổng AI, kiểm tra kết quả AI, nhật ký chuỗi hash, cô lập merchant.

Ngày 18/12 đã đổi theo [Sequence Diagram](../Sequence_Diagram.md):

- [api-spec.md](api-spec.md) viết lại cho API v1 (`/api/v1`, lỗi RFC 9457, `Idempotency-Key`, phân trang, `X-Request-ID`).
- Trạng thái ca: MATCHED, WAIT, OPEN, NEEDS_REVIEW, DATA_MISSING.
- Trạng thái đề xuất: PROPOSED, REVIEWED, APPROVED, REJECTED, CANCELLED, COMPLETED_EXTERNALLY, PARTLY_RECOVERED, CLOSED; có "yêu cầu bổ sung" và đề xuất xóa nợ.
- Hành động chỉ được lưu khi AI viết bản nháp qua kiểm tra, hoặc người tự lập. Lượt 1: kế toán; shop không có kế toán khác người lập thì chủ shop ký. Lượt 2 (trên 1.000.000 ₫ hoặc sửa sổ): chủ shop hoặc người duyệt thứ hai. Người duyệt luôn khác người lập; riêng ghi lỗ do kế toán lập và duyệt lượt 1, chủ shop duyệt lượt 2.
- App không gửi hồ sơ cho đối tác. Người làm ngoài app rồi ghi kết quả; ca đóng khi thấy tiền về, bản ghi hoàn hoặc bút toán.
- API mới: `/imports`, `/findings/{id}/draft`, `/actions/{id}/outcome`.

Còn lại: [architecture.md](architecture.md) và [prompt-engineering.md](prompt-engineering.md) đã sửa phần luồng duyệt; số liệu trên dataset chính thức đang làm.
