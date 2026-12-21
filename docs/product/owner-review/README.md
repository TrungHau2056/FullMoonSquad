# Chủ shop kiểm tiền cuối ngày

Đánh giá ngày 21/12/2026, trên `main` tại `319a92e`. Các ảnh bên dưới là kết quả trên nhánh đề xuất. Phạm vi gồm ứng dụng FastAPI ở đường dẫn gốc, giao diện trong `ui/` và các lớp nối API trong `backend/app/web/`. Bản HTML trong `docs/` là prototype cũ.

**Kết luận.** Có thể dùng để diễn tập kiểm tiền với shop có kế toán. Chưa nên giao cho một chủ hộ tự vận hành. Bản gốc đã đối soát được và có bằng chứng, nhưng chủ shop dễ bỏ sót khoản cần hoàn, không biết ai đang giữ việc, hoặc hiểu nhầm số đơn hiển thị là toàn bộ cửa hàng.

## Cách đánh giá

Đối chiếu [đề chính thức](../../../spec/brief/round-2-topic-2.pdf) §2–3, §5–7, Phụ lục A, [BRD](../../../spec/brd/revenue-assurance-brd-external.docx) §4–12 và [nhật ký UX](../UX_Feedback_Log.md). Nguồn M1 mới có một merchant có kế toán, chỉ hoàn thành phần A và B. Các nhận xét dưới đây là đánh giá qua thao tác và dữ liệu giả lập. Chưa có kết quả đo khả năng sử dụng theo độ tuổi hoặc ngành hàng.

Với chủ shop sinh trong các thập niên 1970–1990, tiêu chí chung là đọc được số tiền trên điện thoại, hiểu từ ngữ khi không biết nghiệp vụ kế toán, tìm đúng đơn và biết bước tiếp theo mà không phải hỏi AI. Cần kiểm tra cả chủ tự làm và chủ có kế toán bán thời gian hoặc toàn thời gian.

## Ba tình huống sử dụng

| Người kiểm tiền | Bằng chứng tại ngày chốt 02/12/2026 | Quyết định trên giao diện |
|---|---|---|
| Chủ shop thời trang · Denim Dust Studio | 59 đơn, 8 ngoại lệ. ORD-00373 bị thu hai lần và ORD-00700 đã hủy. Hai đề xuất hoàn cộng 1.854.000 đ, shop giữ thừa 1.720.047 đ sau phí. Ba đơn thiếu 1.838.585 đ. | Hiện số đề xuất hoàn đầu tiên. Một lần bấm để mở đúng hai đơn cần hoàn hoặc đúng ba đơn thiếu. Chỉ ghi nhận quyết định, việc hoàn thực hiện ở cổng thanh toán. |
| Chủ cửa hàng bán lẻ · Tạp Hóa Cây Xoài | 61 đơn đều tại quầy. Cấu hình cũ chỉ hiện ORD-00219. Tổng cộng 11 ngoại lệ, trong đó ORD-00219 và ORD-00220 liên quan cùng khoản 178.000 đ. | Demo mặc định hiện đủ 61 đơn. Có đường vào nhóm ghép đơn, hiển thị cả hai mã và khoản tiền chỉ tính một lần. Đơn tiền mặt đã khớp hiển thị kiểm quỹ. |
| Chủ shop điện máy · Điện Máy Mini Tân Bình | MCH-031 có 61 đơn, 18 đơn tại quầy và 10 ngoại lệ. Trong hai ca P0, ORD-01390 thu trùng trên web, ORD-02043 đã hủy tại quầy nhưng chưa hoàn. Giữ thừa ròng lần lượt 2.195.336 đ và 3.227.184 đ. | Cần thấy kênh, chứng từ, người ký, và phân biệt duyệt với thực hiện. Bỏ POS sẽ bỏ sót ca thứ hai. Đã đối chiếu bằng bộ tính. UI hiện chỉ chọn được MCH-018, 011, 015 nên chưa xác nhận được luồng với tài khoản điện máy. |

Ngưỡng hai người duyệt áp dụng cho **giá trị hành động** trên 1.000.000 đ hoặc bất kỳ thay đổi sổ nào. Ví dụ bút toán 922.807 đ của ORD-00373 vẫn qua hai lượt. Giá trị đơn cao chưa đủ để quyết định số người duyệt.

![Tổng quan shop thời trang sau khi sửa](overview.png)

![Mở thẻ Hoàn tiền khách để xem hai giao dịch](refunds.png)

## Phần cắt giảm và phần giữ lại

| Thành phần | Quyết định và lý do |
|---|---|
| Hộp AI lớn và nút AI nổi trùng nhau | Giữ một nút trên đầu trang, dùng cùng hội thoại và ngữ cảnh đơn. Trả lại chỗ cho việc cần xử lý. Góp ý khi đã vào app nằm ở menu tài khoản. |
| Mời nhân viên, kết nối và biểu phí | Thu gọn cuối Tổng quan. Không ép xử lý cấu hình mỗi lần vào xem tiền. |
| Chia sẻ doanh thu xét tín dụng | Tách khỏi đồng ý sử dụng. Chỉ ghi chấp thuận chia sẻ khi chủ chọn trong Hệ thống. Giữ mục đích, phạm vi, thời hạn và khả năng rút lại theo §6.4. |
| Đồ thị tháng, lãi, quản lý tồn, gửi khiếu nại tự động | Không thêm. Thiếu giá vốn để kết luận lãi. Gửi khiếu nại tự động trái với §6.4. |
| Tiền của khách, khoản thiếu, khoản đang về, sai sổ | Giữ riêng. Không bù trừ khoản thiếu với tiền của khách. ORD-02186 phải nhận 120.990 đ và đang trong ân hạn, không tạo yêu cầu đòi. |
| Tìm đơn và chứng từ | Gõ mã đơn, vận đơn hoặc mã bằng chứng để tìm trên các trạng thái. Bộ lọc kênh và đối tác vẫn có hiệu lực. Chủ có thể xem mã để tự kiểm tra trước khi duyệt. |
| Kênh bán và lựa chọn VPBank | Giữ theo §6.2–6.3 và §7. Thêm phần mở bằng chạm để đọc số tiền thiếu theo bên liên quan, tuổi khoản, phí, tốc độ và điều kiện đổi. Không dùng phí hợp đồng giả lập làm giá VPBank. |
| Lượt duyệt, nhật ký và phân vai | Giữ theo §6.4. Tách việc chờ chủ ký với việc kế toán phụ trách. Lấy tên theo tài khoản demo và cửa hàng. Không dùng nút đánh dấu hoàn thành thay cho ký duyệt. |

## Việc còn thiếu trước khi dùng thật

1. **Chủ hộ tự làm.** Luồng giao diện mặc định vẫn cần kế toán ở lượt đầu. Cần cho chủ xử lý khoản được phép, mời người duyệt độc lập cho khoản bắt buộc hai lượt, kiểm tra quyền tại API và chặn tự ký hai lần. Không bỏ quy tắc duyệt để giảm số lần bấm.
2. **Phạm vi và cách ly dữ liệu.** Bộ tính chạy 40 merchant, UI chọn được 3. Chế độ demo tải nhiều shop và cho đổi vai. Đây chưa phải bằng chứng cách ly người dùng thật. Kiểm thử thêm quyền truy cập từng shop, thông tin người mua trong câu hỏi, log và video.
3. **Phân tích.** Thông tin theo kênh đã có phần mở chi tiết. Cần bổ sung phân nhóm tuổi nợ đầy đủ, tách báo có ngoài bán hàng ngay trên màn hình, và chỉ rõ phần số liệu chưa đủ khi một nguồn bị tắt. Kiểm chứng mẫu số và thời gian quyết toán sau mỗi lần nhập lại.
4. **Vận hành.** Cần kiểm thử PostgreSQL dùng chung, dữ liệu sau khi tải lại, AI thật và cách xử lý khi AI gợi ý sai. Chưa thử với tiền hay hệ thống bán hàng thật.

## Kiểm thử và điều kiện lặp lại

- Python 3.11, dữ liệu chính thức, SQLite riêng, AI mô phỏng. Chạy `python scripts/doi_soat_dataset.py` cho 2.400 đơn, 40 merchant. 50/50 đơn practice khớp net và ngày. Bộ kiểm thử backend có 429 bài đạt, 11 bỏ qua.
- Chạy từ gốc qua `python -m uvicorn api.index:app --port 8000`, dùng thư mục VAR_DIR mới và không kết nối database dùng chung. Bản demo mặc định gồm POS và tiền mặt. `ONLINE_ONLY=1` giữ phạm vi web và sàn cùng ngoại lệ ORD-00219. Không đổi mặc định bên ngoài chế độ demo.
- Cài Playwright Core như hướng dẫn README rồi chạy `node tests/owner-flow.cjs` với Edge và API local. Đã thử 1366, 390, 360 px. Bài tự động kiểm tra màn hình và không gửi quyết định duyệt. Trong phiên local riêng, đã chạy bước đối soát lần đầu không phát sinh POST /consent, kiểm tra kế toán duyệt bút toán ORD-00373 và chủ nhận lượt hai.
- Phỏng vấn tiếp theo nên giao ba việc không gợi ý đường đi. Tìm số tiền hoàn cho khách, xác minh 178.000 đ có thiếu thật không và quyết định có đòi GHTK hôm nay không. Ghi lại số lần cần trợ giúp, thời gian tìm và các lần nhầm số tiền hoặc thao tác. Chưa có các số đo này.
