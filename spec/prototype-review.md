# Đối chiếu prototype với đề bài và BRD · 17/12/2026

**Kết luận** — Bản [Vercel](https://h4b-full-moon-squad.vercel.app/) ở commit `f24ae5e` minh họa được bốn tình huống và vòng phê duyệt. Chưa đủ để nghiệm thu MVP. Trình duyệt nạp 4 ca tham chiếu và 24 ca mô phỏng của 3 cửa hàng. Các bước kết nối và chạy đối soát dùng dữ liệu dựng sẵn. Danh sách “Tất cả” chỉ gồm các dòng demo.

Căn cứ chính là [đề chính thức](brief/round-2-topic-2.pdf) §5–7, Phụ lục A, tiêu chí trang 7 và [BRD external](brd/revenue-assurance-brd-external.docx) §4–12. Dùng [SPEC](SPEC.md) và [sơ đồ phê duyệt](bpmn/proposal-review.md) để kiểm tra luồng nội bộ. Đề cho phép mô phỏng kết nối. Phần đánh giá MVP vẫn kiểm tra luồng chạy trên từng đơn.

## Kết quả theo luồng

| Bước và căn cứ | Trên prototype | Cần làm để nghiệm thu |
|---|---|---|
| Bắt đầu · BRD §4–5 | Chọn người kiểm tiền, kết nối từng nguồn hoặc tất cả, xem phạm vi, chạy mẫu. Chủ tự kiểm được ca phân bổ nhầm. | Xác nhận nguồn, kỳ và dữ liệu thiếu theo shop. Hiện “Nguồn số liệu” vẫn dùng bảng chung. Gắn lựa chọn người phụ trách vào tài khoản và phân công thực. Hộ không có kế toán vẫn cần người duyệt độc lập khi thuộc diện hai lượt. |
| Phân tích · §6.2, BRD §9–10 | Tổng quan cộng số tiền từ ca demo. Hai thẻ khuyến nghị dùng thống kê riêng từ BRD. | Tính theo từng shop và kênh trên toàn bộ đơn. Bổ sung mẫu số, tỷ lệ khớp, khấu trừ, phí hiệu dụng, thời gian quyết toán, khoản chưa xử lý, rủi ro mở và tuổi nợ. Tách báo có phi doanh thu. Cho đi từ KPI đến các đơn tạo nên KPI. |
| Dự báo · BR-01, BR-02 | Có số tiền, ngày đến hạn và căn cứ ở ca mẫu. [Báo cáo ngoại tuyến](../project-plan/research/forecast-validation-summary.json) ghi 50/50 dòng practice khớp tiền và ngày. | Kết nối bộ tính với giao diện. Tái chạy 2.400 đơn, 40 merchant, test hợp đồng theo ngày hiệu lực, cut-off, ngày nghỉ, rail thẻ, chưa capture và COD. Báo cáo ngoại tuyến chưa chứng minh UI tự tính. |
| Ghép dữ liệu · BR-03, BR-04 | Hiển thị mã giao dịch, quyết toán, vận đơn và sao kê được chọn sẵn. | Nối batch bằng bank_reference và end_to_end_id, dòng payout bằng provider_txn_id hoặc mã đơn kênh trong từng shop. Ghi xung đột và đường dẫn tới bản ghi gốc. |
| Đánh giá · BR-05 đến BR-07 | Hiển thị thiếu dương, giữ thừa âm, chờ trong hạn và sai phân bổ bằng 0 ở bốn ca. Có quy tắc và người xử lý. | Tính exposure theo bằng chứng và trạng thái trên toàn bộ dữ liệu. Phân biệt thiếu xác nhận thanh toán với khoản đang về, kiểm tra FALSE_PAYMENT_SUCCESS. Chuẩn hóa mã nguyên nhân cho mọi dòng. |
| Ưu tiên · BR-08 | Hàng đợi, tóm tắt, theo dõi và danh sách đưa tiền khách lên đầu, tiếp theo là khiếu nại/quá hạn, sai lệch khác, khoản chờ. | Bổ sung hạn khiếu nại đã xác minh, sắp trong cùng nhóm theo hạn, số tiền, tuổi khoản. Không dùng ngày payout thay hạn khiếu nại. |
| Xử lý và duyệt · §6.4, BR-09 | Người lập nhận yêu cầu cụ thể, bổ sung và gửi lại lượt một. Mô phỏng hai lượt với khoản trên 1 triệu hoặc sửa sổ. Có ghi thực hiện bên ngoài và mô phỏng chứng từ về. Trợ lý không thực thi giao dịch. | Xác thực từng người theo tên, kiểm tra người lập và hai người duyệt khác nhau tại máy chủ. Xác minh ngưỡng đúng 1.000.000 và 1.000.001 đ. Ca ghép nhầm mới ghi kết quả kiểm, chưa lập được phiếu sửa sổ riêng. Tách trạng thái đóng từng đề xuất trong ca có nhiều nghĩa vụ. |
| Nhật ký và bảo mật · §6.4, BR-10 | Lọc theo ngày, giờ Việt Nam, người, hành động, mã đơn và nội dung. Nhật ký theo shop trong phiên. Có nhãn mẫu. | Lưu bền vững mã phát hiện, phiên bản luật, bản ghi nguồn, quyết định và định danh từng người. Kiểm tra che thông tin cá nhân cả ở ghi chú tự nhập. Trình duyệt đang chứa cả ba shop, đổi vai và lọc dòng không chứng minh cách ly dữ liệu. |
| Kênh · §6.3, §7, BR-11 | Tổng quan MCH-018 và MCH-011 trình bày quyết định và điều kiện chọn phương án VPBank theo BRD §9. | Tạo khuyến nghị từ chỉ số từng merchant, gồm MCH-015 và các merchant còn lại. Không gán phí sandbox cho VPBank. |
| Đồng ý · §6.4, BR-12 | Chưa dùng doanh thu cho vay. Chưa có bước ghi nhận đồng ý. | Tách việc kết nối nguồn và quyền tái sử dụng. Lưu mục đích, phạm vi, thời điểm, người đồng ý và bằng chứng. Chặn dùng cho mục đích khác khi thiếu đồng ý. |
| Trợ lý · tiêu chí trang 7 | Giải thích theo mẫu, cho sửa, bỏ, tạm dừng, từ chối yêu cầu hoàn tiền trực tiếp. | Tạo đề xuất dựa trên chứng cứ thật của ca. Kiểm thử khi bằng chứng mâu thuẫn, lời giải sai hoặc yêu cầu vượt quyền. Câu trả lời hiện dùng từ khóa và dữ liệu có sẵn. |

Bản nháp BRD v2 §5.5 còn đề xuất chọn ngày bắt đầu, tổng hợp dữ liệu cũ và luôn hiện tiền khách trong lịch sử. Ba mục này chưa có trên giao diện. Đây là chênh lệch với bản nháp nội bộ, không phải điều kiện riêng trong đề chính thức.

## Bằng chứng và cách kiểm tra bốn ca

Mốc chốt dữ liệu là 23:59:59 ngày 02/12/2026, giờ Việt Nam. Nhật ký thao tác dùng giờ thực của phiên. Từ Tổng quan, chọn cửa hàng rồi mở mã đơn trong Đang theo dõi hoặc Đối soát. Các kết quả dưới đây đối chiếu thủ công với các tệp sales_orders, payments, refunds, cod_shipments và settlement_lines của bộ đề. Bộ test giao diện kiểm tra kết quả hiển thị và thao tác.

| Ca | Chứng cứ và kỳ vọng |
|---|---|
| MCH-018 · ORD-00047 | SHP-000003 đang pending. 436.000 − 17.540 = **+418.460 đ**. Đến hạn 14/09, hết ân hạn 15/09. Vận hành chuẩn bị khiếu nại J&T. Chủ có thể yêu cầu chứng từ rồi duyệt. Duyệt chưa làm tiền về. |
| MCH-011 · ORD-00373 | PAY-000368 và PAY-000369 đều thành công, chưa có refund. STL-00203 có hai lần 931.000 trừ 8.193 mỗi lần. Giữ thừa ròng **−922.807 đ**, đề nghị hoàn **931.000 đ**. Phiếu điều chỉnh sổ 922.807 đ vẫn cần lượt hai. |
| MCH-018 · ORD-02186 | SHP-000136 pending. 134.000 − 13.010 = 120.990 đ phải nhận. Ngày về 02/12, hết ân hạn 03/12. Tại mốc chốt **0 đ rủi ro**, không khiếu nại. |
| MCH-015 · ORD-00219 và ORD-00220 | PAY-000216 gắn ORD-00219, nhưng POS00000174 thuộc ORD-00220. TXN-000214 nối STL-00133-001. Chỉ tính 178.000 đ một lần, **0 đ thiếu**. Kiểm tra lại phân bổ, không tự sửa sổ. |

**Hai góc nhìn merchant.** Mở “Khuyến nghị kênh thu tiền” trên Tổng quan. MCH-018 có 27 đơn POS và 32 Web, 3/10 vận đơn COD pending. Giữ COD và thử MerchantQR trả trước. MCH-011 có 28 Web, 20 TikTok Shop và 11 Shopee. Giữ hai sàn và thử EcomPay cho website riêng. Số đơn và GMV đã đối chiếu theo kênh. Thời gian và tỷ lệ khấu trừ sàn lấy theo BRD §9. Chưa có giá hay SLA thực của VPBank trong bộ đề.

## Thứ tự triển khai đề nghị

1. Nối bộ tính, dữ liệu gốc, UI và kiểm thử tự động trên 2.400 đơn. Tách dữ liệu minh họa khỏi chế độ chấm bài.
2. Khóa quyền ở máy chủ, ghi tên người duyệt và nguồn, lưu lịch sử, che dữ liệu cá nhân, bổ sung bước đồng ý và kiểm thử chéo shop.
3. Tính chỉ số kênh, khuyến nghị và giải thích theo từng shop từ cùng kết quả đối soát. Chạy lại bốn ca, trường hợp không cần hành động và các ngưỡng duyệt trước khi quay video.
