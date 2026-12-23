# UX Feedback Log

Cập nhật: 22/12/2026. Người tổng hợp: Quỳnh (Product & Tech).
Bản demo: https://full-moon-squad-ui.vercel.app (nhánh `feat/ui-demo`).
Chi tiết từng chỗ đã sửa (trước, sau): [Sua_UI_sau_phong_van_18-12.md](Sua_UI_sau_phong_van_18-12.md).

## Nguồn góp ý

| Mã | Nguồn | Ngày | Cách làm |
|---|---|---|---|
| M1 | Phỏng vấn 1 merchant: doanh nghiệp có kế toán lập lệnh và chủ duyệt cuối | 18/12 | Cho dùng thử link demo, người phỏng vấn ghi lại thao tác và câu hỏi. Mới làm phần A (người dùng) và B (ấn tượng đầu); phần C (tự làm nhiệm vụ), D (chấm điểm), E (có muốn dùng không) chưa làm |
| FB | Nút "Góp ý" trên demo | 18/12, 20:33 đến 22:54 | 10 góp ý từ người dùng thử và team, tự ghi kèm màn hình, shop, vai trò, mã đơn |
| AU | Tự audit theo vai chủ shop bán đa kênh (Denim Dust Studio) | 19/12 | Đi lại onboarding, Cài đặt, Tổng quan; hỏi "vì sao" ở mỗi chỗ |
| NG | Ngọ góp ý qua tin nhắn | nhận 22/12 | Xem demo, góp ý về luồng các mục, đăng ký và phân quyền |

Mức độ: **P0** người dùng không hiểu hoặc không làm tiếp được; **P1** hiểu sai hoặc phải hỏi lại; **P2** muốn có thêm.

## Nhật ký góp ý

| ID | Nguồn | Màn | Góp ý | Mức | Xử lý | Trạng thái |
|---|---|---|---|---|---|---|
| UX-01 | M1 | Kết nối dữ liệu | Không hiểu app dùng để làm gì | P0 | Thêm câu mô tả: đối chiếu đơn hàng với tiền về, phát hiện trả thiếu, trả chậm, ghi sổ sai | Đã sửa |
| UX-02 | M1 | Kết nối dữ liệu | Bật nút lên để làm gì, kết nối 5 nguồn để làm gì | P0 | Bỏ nút gạt; mỗi nguồn có "Kết nối" và "Tải file lên", ghi rõ chỉ đọc | Đã sửa |
| UX-03 | M1 | Kết nối dữ liệu | "Hãng giao hàng" là hãng nào | P2 | Mỗi nguồn có ví dụ: J&T, GHN, GHTK; MISA, Fast; KiotViet, Sapo | Đã sửa |
| UX-04 | M1 | Phân quyền duyệt | Thực tế kế toán lập lệnh, chủ duyệt cuối | P1 | Kế toán lập yêu cầu, tự duyệt trong hạn mức; chủ shop duyệt cuối | Đã sửa |
| UX-05 | M1 | Đối soát lần đầu | Câu "59 đơn hàng, dữ liệu đến hết..." khó hiểu | P1 | "Tìm thấy 59 đơn hàng từ 01/09/2026 đến 02/12/2026" | Đã sửa |
| UX-06 | M1 | Đối soát lần đầu | Tưởng các bước là ô phải bấm | P1 | Bước chỉ là chữ đánh số, chạy thì có vòng xoay rồi dấu tick | Đã sửa |
| UX-07 | M1 | Tổng quan | Không hiểu sao 59 đơn thành 8 đơn cần xử lý | P0 | Dòng đầu: "59 đơn đã đối soát. 45 đã khớp, 6 đang về, 8 cần xử lý" | Đã sửa |
| UX-08 | M1 | Tổng quan | "Chưa tới hạn" là gì | P1 | Đổi thành "Đang về", kèm số tiền | Đã sửa |
| UX-09 | M1 | Trang đơn J&T | Đang chờ J&T mà sao kế toán lại duyệt | P0 | "Kế toán duyệt trước khi gửi yêu cầu cho J&T"; bước: Duyệt, Gửi J&T, Nhận tiền | Đã sửa |
| UX-10 | M1 | Trang đơn J&T | "Phải nhận / Thực nhận = 0" khó hiểu | P1 | "J&T phải trả shop", "Đã về tài khoản" | Đã sửa |
| UX-11 | M1 | Trang đơn J&T | "Tổng phí" là phí gì | P1 | Tách phí thu hộ 1,5% và phí cố định mỗi đơn | Đã sửa |
| UX-12 | M1 | Trang đơn J&T | "Hợp đồng CTR-0211" khó hiểu, không phải đơn nào cũng có hợp đồng | P2 | Bỏ dòng; biểu phí xem ở Cài đặt › Biểu phí đối tác | Đã sửa |
| UX-13 | M1 | Trang đơn J&T | Phần thời hạn 4 dòng không biết để làm gì | P1 | Gọn thành Ngày đặt hàng, Hạn thanh toán, Trễ hạn 79 ngày | Đã sửa |
| UX-14 | M1 | Trang đơn J&T | "Dòng tiền" giống theo dõi lịch sử, cần có ngày | P1 | Đổi thành "Lịch sử đơn hàng", mỗi bước có ngày | Đã sửa |
| UX-15 | M1 | Kênh bán | "Thực nhận trên 100,000 doanh thu 97,300" không hiểu | P1 | Bỏ; đầu thẻ là Doanh thu | Đã sửa |
| UX-16 | M1 | Kênh bán | Đánh giá kinh doanh bằng doanh thu, lãi, công nợ | P1 | Thêm Doanh thu, Công nợ chưa thu. Lãi chưa tính được vì dữ liệu đề không có giá vốn | Một phần |
| UX-17 | M1 | Trang đơn J&T | J&T trả tiền rồi thì kế toán có phải lập phiếu thu không, app có tự làm không | P1 | Tiền về thì app soạn sẵn bút toán Nợ 112 / Có 131, 2 người duyệt rồi chép vào phần mềm kế toán | Đã làm, cần người rành kế toán xem lại |
| UX-18 | M1 | Tổng quan, Kênh bán | Khách mua 10 triệu, chuyển khoản 5 triệu, nợ 5 triệu | P2 | Thêm dòng "Trong đó khách còn nợ" ở số tổng | Một phần: chưa có màn chi tiết đơn |
| UX-19 | FB | Kênh bán | Website là kênh của mình, sao lại có công nợ chưa thu | P1 | Đề xuất đổi nhãn thành "Tiền chưa về" và tách theo đối tác (cổng thanh toán, hãng giao hàng, khách) | Mở |
| UX-20 | FB | Kênh bán | Thêm biểu đồ: tỉ trọng doanh thu từng kênh trước và sau phí; đơn thành công, đơn chưa xử lý theo hôm nay, hôm qua, 7 ngày, 30 ngày | P2 | Đưa vào backlog | Mở |
| UX-21 | FB | Thiết lập | Tạo tài khoản và mock kết nối thử (Google Drive, Google Sheet, file Excel mẫu) | P2 | Đã có đăng nhập, màn cấp quyền, tải file giả lập. Chưa có file mẫu để tải về | Một phần |
| UX-22 | FB | Trang đơn J&T | Chưa có link sang dữ liệu đơn trên từng nền tảng, thiếu chi tiết đơn (giá, thanh toán, hàng) | P1 | Đề xuất thêm khối "Chi tiết đơn" và link "Mở trên Sapo / Shopee". Dữ liệu đề chưa có danh sách hàng | Mở |
| UX-23 | FB | Trang đơn J&T | Tiền đã nhận hoặc đã chuyển nhưng lỗi hệ thống, tiền về không theo thứ tự | P1 | Đã có trả một phần, trả nhiều lần, tiền về trước khi duyệt xong. Cần rà thêm ca tiền về rồi bị hoàn | Một phần |
| UX-24 | FB | Trang đơn J&T | Agent dùng để làm gì, guardrails ra sao; không cần model quá cao, cần giải thích lý do chọn model | P0 cho pitch | Chuyển Hậu, Dũng trả lời trong phần How it works của deck | Chuyển team Tech/AI |
| UX-25 | FB | Trang đơn J&T | AI soạn nội dung kèm bằng chứng; kênh gửi khiếu nại (email, kênh hỗ trợ sàn, hãng giao hàng, SĐT, Zalo); gửi kèm PDF đơn hàng | P1 | Đề xuất thêm chọn kênh gửi và tệp bằng chứng đính kèm trong khung "Tin gửi J&T" | Mở |
| UX-26 | FB | Trang đơn J&T | Thay "Duyệt" bằng việc cần làm có tick xác nhận | P2 | Cần team chốt. Đề bài R5 yêu cầu người duyệt có tên, nên tick vẫn phải ghi ai xác nhận | Mở, cần chốt |
| UX-27 | FB | (chung) | Dùng Playwright và ffmpeg để quay video demo sản phẩm | | Ghi chú công cụ, không phải góp ý UI | Chuyển team |
| UX-28 | FB | Kênh bán | Tập trung xu hướng theo tháng: doanh thu và vấn đề hay xảy ra ở đâu, để ra insight cho chủ shop | P2 | Đưa vào backlog cùng UX-20 | Mở |
| UX-29 | AU | Kết nối dữ liệu | Shop bán 2 sàn nhưng chỉ chọn được 1 | P1 | Chọn nhiều sàn, tick sẵn sàn shop đang bán | Đã sửa |
| UX-30 | AU | Kết nối dữ liệu | Ngân hàng không phải VPBank chỉ có nút tải file, không nói vì sao | P1 | "Vietcombank · Tải sao kê Excel, CSV" | Đã sửa |
| UX-31 | AU | Kết nối dữ liệu | File tải lên không tự cập nhật, BPMN cần đối soát hằng ngày | P1 | Ghi chú tải file mới tại Cài đặt; checklist "Kết nối đủ nguồn dữ liệu" | Đã sửa |
| UX-32 | AU | Cài đặt | Không có chỗ xem biểu phí mà app dùng để tính số tiền dự kiến | P1 | Cài đặt › Biểu phí đối tác, nút "Xác nhận biểu phí" | Đã sửa |
| UX-33 | AU | Toàn app | Thiếu đăng nhập, đăng xuất, tài khoản; giao diện dải màu trông như AI làm | P1 | Thêm đăng nhập, menu avatar, Cài đặt kiểu Sapo, Shopify; giao diện phẳng | Đã sửa |
| UX-34 | NG | Đơn hàng, Việc cần làm | Hai mục chồng nhau | P1 | Duyệt chuyển hết sang Đơn hàng, tab "Chờ duyệt". Việc cần làm chỉ còn việc đã duyệt và theo dõi đối tác (hãng vận chuyển, sàn), việc trễ hạn lên đầu | Đã sửa |
| UX-35 | NG | Kênh bán | Chưa làm rõ công dụng chính | P1 | Biểu đồ doanh thu theo kênh ở đầu trang, đề xuất xếp theo doanh thu (bản của Quỳnh); tiền theo kênh nằm ở Tổng quan | Đã sửa |
| UX-36 | NG | Tổng quan | Merchant quan tâm quản lý dòng tiền, nên có mục riêng | P1 | Đã thử mục Dòng tiền riêng nhưng trùng nhiều với Tổng quan, nên gộp lại: Tổng quan có đã về, đang về, còn thiếu theo từng kênh. Chưa có so sánh theo tháng | Đã sửa |
| UX-37 | NG | Onboarding | Merchant có thể chưa có email; phải đăng ký lại nhiều lần | P1 | Hồ sơ shop hỏi số điện thoại thay cho email, có nút điền thông tin mẫu. Bản demo bỏ hẳn màn đăng ký, đăng nhập, vào thẳng onboarding | Đã sửa |
| UX-38 | NG | Onboarding, Nhân viên | Chọn vai trò lúc đăng ký gây rối, chủ shop nên phân quyền | P1 | Người làm onboarding là chủ shop, mời và phân quyền nhân viên ở mục Hệ thống | Đã sửa |
| UX-39 | NG | Đăng ký | Shop chưa đăng ký kinh doanh: cần yêu cầu giấy tờ gì | P2 | Chưa làm, cần chốt yêu cầu pháp lý | Mở, cần team chốt |
| UX-40 | 23/12 | Tổng quan | "Duyệt 8 đơn" và "Mở Việc cần làm" không thấy khác nhau | P1 | Còn một nút chính theo việc đang chờ người xem | Đã sửa |
| UX-41 | 23/12 | Trang đơn | Chủ shop và kế toán đều "tạo việc", nhập nhằng | P1 | Bản mới cho chủ shop hoặc kế toán duyệt trước đều được. Khuê chốt giữ nguyên chữ trên nút | Giữ nguyên |
| UX-42 | 23/12 | Trang đơn | AI soạn tin mẫu mất mấy phút | P0 | Có sẵn tin mẫu từ số liệu đối soát; AI viết lại ở nền, tối đa khoảng 30 giây. Chưa đo với AI thật | Đã sửa, cần đo |
| UX-43 | Cô góp ý | Trang đơn | Đề xuất do app hay người tạo | P1 | Dấu sao ở góc thẻ việc hệ thống tự đề xuất | Đã sửa |
| UX-44 | Cô góp ý | Tổng quan | Tuổi nợ trung bình theo đối tác | P1 | Bảng đối tác có số ngày trễ trung bình và lâu nhất | Đã sửa |
| UX-45 | Cô góp ý | Tổng quan | Số tổng hợp lấy từ nguồn nào | P1 | Mục "Số liệu lấy từ … nguồn", kèm số đơn đủ dữ liệu | Đã sửa |
| UX-46 | Cô góp ý | Trợ lý AI | Gợi ý nhiều lựa chọn hơn | P2 | Gợi ý theo tình trạng đơn, bỏ câu đã hỏi | Đã sửa |
| UX-47 | Cô góp ý | Đối soát | Kết quả tại thời điểm trong quá khứ | P2 | Đưa vào Roadmap, API hiện tính chưa đúng | Mở |
| UX-48 | Cô góp ý | Toàn app | Đổi tên thành "Đối soát công nợ" | P1 | Khuê đang cân nhắc | Mở, cần team chốt |
| UX-49 | 23/12 | Toàn app | Gọi chung là "thiếu" cả tiền quá hạn chưa về ngân hàng, có thể còn ở ví | P1 | Tách "Có chênh lệch", "Quá hạn chưa về", "Đang ở ví". Ứng dụng và app ngân hàng không đọc được số dư ví. Bỏ chữ "đòi", "nợ", dùng từ trung tính | Đã sửa |

## Tổng hợp

| Trạng thái | Số góp ý |
|---|---|
| Đã sửa | 33 (gồm UX-42, còn cần đo; gồm UX-17, còn cần người rành kế toán xem) |
| Một phần | 4 (UX-16, 18, 21, 23) |
| Mở | 6 (UX-19, 20, 22, 25, 28, 47) |
| Mở, cần team chốt | 3 (UX-26, 39, 48) |
| Chuyển team | 2 (UX-24, 27) |

## Đề xuất ưu tiên trước khi nộp (23/12)

1. **UX-24 (P0 cho pitch):** deck cần trả lời rõ agent làm gì, guardrails, vì sao chọn model nhỏ. Hậu, Dũng.
2. **UX-19:** đổi nhãn "Công nợ chưa thu" ở Kênh bán. Sửa chữ, làm nhanh. Quỳnh.
3. **UX-25:** thêm kênh gửi và bằng chứng đính kèm vào tin gửi J&T. Quỳnh, Dũng.
4. **UX-17:** nhờ người rành kế toán xem bút toán 112/131 và 3387.
5. **Phỏng vấn lần 2:** làm nốt phần C, D, E với ít nhất 1 merchant. Giao việc cụ thể (ví dụ "tìm đơn nào chưa nhận đủ tiền và gửi yêu cầu đòi tiền"), ghi thời gian hoàn thành và điểm 1 đến 7, để có số liệu đưa vào deck.

UX-20, 22, 28 để vào roadmap: cần dữ liệu đơn chi tiết và lịch sử nhiều tháng, bộ dữ liệu đề chưa có.
