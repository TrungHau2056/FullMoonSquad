# Roadmap

Cập nhật ngày 23/12/2026. Chỉ giai đoạn 1 đã chạy trong MVP. Giai đoạn 2 đến 5 là định hướng, chưa có hợp đồng với đối tác nào và chưa cam kết thời gian.

**Đích đến:** chủ shop theo được dòng tiền xuyên suốt từ lúc bán hàng, qua sàn, cổng thanh toán và hãng vận chuyển, đến khi tiền thật về tài khoản.

| Giai đoạn | Chủ shop nhận được gì | Cần có |
|---|---|---|
| **1. Đối soát từng đơn** (MVP, đang chạy) | Biết mỗi đơn đáng lẽ nhận bao nhiêu, khi nào, lệch ở đâu và ai phải xử lý | Dữ liệu BTC, nhập thêm sao kê bằng file |
| **2. Kết nối thật** | Không phải tải file từ từng nơi | API của ngân hàng, sàn, cổng thanh toán, hãng vận chuyển và sự đồng ý của chủ shop |
| **3. Báo cáo phục vụ thuế** | Cuối kỳ có sẵn bảng doanh thu, phí và thuế sàn đã khấu trừ, không phải gom lại từ từng sàn | Dữ liệu quyết toán đủ cả kỳ, quy định thuế đã được người có chuyên môn rà soát |
| **4. Đối soát gần thời gian thực** | Tiền về là khớp với đơn ngay, thiếu tiền được báo sớm | Báo có tức thời từ ngân hàng, mã tham chiếu đi theo giao dịch từ đầu đến cuối |
| **5. Tài chính nhúng** | Dùng doanh thu đã xác minh để ngân hàng xét hạn mức hoặc ứng trước tiền về | VPBank tham gia, consent còn hiệu lực, cán bộ tín dụng quyết định |

## Giai đoạn 2: Kết nối thật

- Webhook của SePay, VNPAY và GHN đã có bản mô phỏng để thử định dạng và chữ ký. Các bước chuyển sang kết nối thật nằm ở [partner-apis.md](../data/partner-apis.md), mục 6.
- Nếu triển khai cùng VPBank, sao kê lấy thẳng từ ngân hàng.
- Chỉ lấy dữ liệu khi chủ shop đồng ý, có mục đích, phạm vi và thời hạn. Khung tham chiếu cho Open API ngân hàng là Thông tư 64/2024/TT-NHNN.

## Xem lại công nợ tại một ngày trong quá khứ

Góp ý ngày 23/12: kế toán cần số cuối tháng, cuối năm. API `POST /reconcile/merchant` đã nhận `cut_off` nhưng **chưa dùng được**: mới đổi ngày để tính quá hạn, chưa bỏ đơn, tiền về và chứng từ phát sinh sau ngày đó. Thử với ngày 31/10/2026 trên 2.400 đơn: 739 đơn đặt sau ngày chốt vẫn được tính, 79 đơn được khớp với tiền về sau ngày chốt. Cần lọc mọi nguồn theo ngày trước khi đưa lên giao diện.

## Giai đoạn 3: Báo cáo phục vụ thuế

Nối tiếp bước 8 "Report and tax" trong [Business Flow](../../spec/bpmn/merchant-bpmn-as-is-to-be.md).

- **Tổng hợp theo kỳ và theo kênh:** doanh thu gộp, hoàn hàng, phí, thuế sàn đã khấu trừ, tiền thực nhận. Mỗi con số mở được về đơn gốc.
- **Kiểm tra thuế sàn khấu trừ:** so số sàn đã trừ với số dự kiến, chỉ ra đơn lệch và đơn hoàn cần xem lại. MVP đã tính khoản khấu trừ trong số thực nhận dự kiến, theo tỷ lệ giả lập trong hợp đồng của BTC, không phải thuế suất thật.
- **Việc cần làm:** nhắc kỳ báo cáo, liệt kê đơn còn thiếu dữ liệu, xuất file để chủ shop hoặc kế toán kiểm tra và tự khai.
- **Giới hạn:** ứng dụng không tính số thuế phải nộp, không nộp tờ khai và không tư vấn thuế.
- **Trước khi làm:** rà lại quy định đang áp dụng, gồm Nghị định 117/2025/NĐ-CP (sàn khấu trừ, nộp thuế thay) và Nghị định 68/2026/NĐ-CP (thuế với hộ, cá nhân kinh doanh). Tỷ lệ lưu theo loại người bán, ngành hàng và ngày hiệu lực, không ghi cứng trong code.

## Giai đoạn 4: Đối soát gần thời gian thực

- Với tiền khách chuyển qua Napas 247 hoặc VietQR, nhận báo có từ ngân hàng rồi khớp với đơn theo mã tham chiếu. Ứng dụng nhận dữ liệu qua ngân hàng hoặc đơn vị được phép, không tự nối vào Napas.
- Tiền về sẽ làm đơn được đối soát lại. Hiện tiền về qua webhook mô phỏng chỉ đóng đề xuất, kết quả của đơn giữ nguyên.
- Pix (Brazil) và UPI (Ấn Độ) là hai mô hình thanh toán tức thời để tham khảo.

**Tiền chuyển nhanh hơn vẫn cần đối soát.** Thanh toán tức thời rút ngắn khâu chuyển tiền. Nó không tự giải quyết việc sàn giữ tiền theo kỳ, trừ phí sai, hoàn hàng hay hãng vận chuyển chưa nộp COD.

## Giai đoạn 5: Tài chính nhúng

- MVP đã có API doanh thu đã xác minh, `GET /financing/verified-revenue`. Thiếu consent thì API từ chối.
- Agent không duyệt khoản vay hay khoản ứng. Việc đó do cán bộ tín dụng quyết định.

## Giữ nguyên ở mọi giai đoạn

- Rule tính tiền và ngày, AI chỉ điều tra và đề xuất.
- Mọi hành động cần người duyệt có tên. Agent không tự hoàn tiền, ghi sổ hay gửi khiếu nại.
- Sản phẩm theo dõi việc cần làm quanh dòng tiền, không thay phần mềm kế toán.
