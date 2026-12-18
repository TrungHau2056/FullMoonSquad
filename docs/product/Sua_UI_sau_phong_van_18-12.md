# Sửa UI sau buổi phỏng vấn merchant

Ngày sửa: 18/12/2026. Nguồn góp ý: file "Hack4Biz _ phỏng vấn merchant.pdf" (phần A và B; phần C, D, E chưa làm).
Link demo đã cập nhật: https://full-moon-squad-ui.vercel.app

## 1. Màn kết nối dữ liệu

| Góp ý | Trước | Sau |
|---|---|---|
| Không hiểu app dùng để làm gì | Tiêu đề "Kết nối nguồn dữ liệu", chỉ ghi "Hệ thống chỉ đọc các nguồn được bật" | Tiêu đề "Kết nối dữ liệu", thêm câu mô tả: "Đối chiếu đơn hàng với tiền về tài khoản để phát hiện khoản bị trả thiếu, trả chậm hoặc ghi sổ sai." |
| Không hiểu bật nút để làm gì | Không nói rõ quyền | "Chỉ đọc dữ liệu, không thay đổi phần mềm của shop. Có thể tắt từng nguồn trong Cài đặt." |
| "Hãng giao hàng" là hãng nào | Chỉ ghi "COD, phí giao hàng" | Mỗi nguồn có thêm dòng ví dụ: KiotViet, Sapo, POS365 / MISA, Fast, file Excel / VNPAY, MoMo, ZaloPay, VietQR / J&T, GHN, GHTK / Shopee, TikTok Shop |

## 2. Màn phân quyền duyệt

Theo cách làm của merchant: kế toán lập lệnh, chủ shop duyệt cuối.

| Trước | Sau |
|---|---|
| Kế toán. Duyệt lần 1, mọi yêu cầu | Kế toán. Lập yêu cầu, tự duyệt khoản trong hạn mức |
| Chủ shop. Duyệt lần 2 khi sửa sổ kế toán hoặc vượt hạn mức | Chủ shop. Duyệt cuối khoản vượt hạn mức và mọi lần sửa sổ kế toán |
| Hạn mức duyệt 1 người | Hạn mức kế toán tự duyệt |

Quy tắc duyệt không đổi.

## 3. Màn đối soát lần đầu

| Góp ý | Trước | Sau |
|---|---|---|
| "59 đơn hàng, dữ liệu đến hết..." khó hiểu | "59 đơn hàng, dữ liệu đến hết ngày 02/12/2026" | "Tìm thấy 59 đơn hàng từ 01/09/2026 đến 02/12/2026. Sau lần đầu, hệ thống tự đối soát hằng ngày." |
| Các bước trông như nút bấm, tưởng phải bấm vào | Vòng tròn giống ô chọn | Có tiêu đề "Các bước thực hiện", mỗi bước đánh số 1 đến 5, tự chuyển sang dấu tick khi chạy xong |

## 4. Tổng quan

| Góp ý | Trước | Sau |
|---|---|---|
| Không hiểu sao 59 đơn lại thành 8 đơn cần xử lý | Tổng số đơn chỉ ghi nhỏ ở cuối thẻ | Dòng đầu thẻ: "59 đơn đã đối soát. 45 đã khớp, 6 đang về, 8 cần xử lý." |
| "Chưa tới hạn" là gì | Ô "Chưa tới hạn" | Đổi thành "Đang về", ghi "1,511,869 VND, chưa đến hạn thanh toán" |
| | "Đã khớp: Không cần kiểm tra" | "Đã khớp: Đã nhận đủ tiền, sổ ghi đúng" |

Chữ "Chưa tới hạn" cũng đổi thành "Đang về" ở trạng thái đơn và màn kênh bán.

## 5. Trang đơn (ví dụ ca J&T, ORD-00047)

| Góp ý | Trước | Sau |
|---|---|---|
| "Đang chờ J&T mà sao kế toán lại duyệt?" | "Cần 1 người duyệt (đến 1,000,000 VND...)"; các bước "Duyệt, Gửi, Nhận tiền" | "Kế toán duyệt trước khi gửi yêu cầu cho J&T"; các bước "Duyệt, Gửi J&T, Nhận tiền". Các việc khác ghi tương tự: trước khi hoàn tiền, gắn lại đơn, sửa sổ kế toán |
| "Phải nhận / Thực nhận = 0" khó hiểu | Phải nhận, Thực nhận | "J&T phải trả shop", "Đã về tài khoản". Danh sách đơn đổi cột thành "Phải về", "Đã về" |
| "Tổng phí" là phí gì | Một dòng "Tổng phí -17,540" | Tách: Phí thu hộ 1,5%: -6,540; Phí cố định mỗi đơn: -11,000. Dòng đầu đổi thành "Tiền thu hộ (COD)" |
| "Hợp đồng" khó hiểu, không phải đơn nào cũng có hợp đồng | Dòng "Hợp đồng CTR-0211, phí 1,5% + 11,000" | Bỏ dòng này |
| Phần thời hạn không biết để làm gì | 4 dòng: Đặt hàng, Tính từ ngày làm việc, Hạn trả (7 ngày làm việc), Quá hạn sau ngày | Đổi tên thành "Hạn thanh toán", còn: Ngày đặt hàng, Hạn thanh toán, Trễ hạn 79 ngày; thêm một dòng giải thích "J&T thanh toán trong 7 ngày làm việc, tính từ ngày 03/09/2026." Đơn đang về có thêm "Kiểm tra lại" |
| "Dòng tiền" không hợp, giống theo dõi lịch sử, cần có thời gian | Tiêu đề "Dòng tiền", chỉ có mã chứng từ | Đổi tên thành "Lịch sử đơn hàng", mỗi bước đã có thêm ngày (lấy từ dữ liệu đề) |

## 6. Màn kênh bán

| Góp ý | Trước | Sau |
|---|---|---|
| "Thực nhận trên 100,000 doanh thu 97,300" không hiểu | Dòng này ở đầu mỗi kênh | Bỏ, thay bằng "Doanh thu" của kênh |
| Merchant đánh giá kinh doanh bằng doanh thu, lãi, công nợ | Thứ tự: đơn hoàn tất, chưa tới hạn, cần xử lý, tổng phí... | Đầu thẻ là Doanh thu, tiếp theo Công nợ chưa thu, Trong đó quá hạn trên 60 ngày, Phí, Thời gian tiền về, rồi mới tới số đơn |
| | | Mục "Cách tính" ghi rõ lãi chưa tính được vì dữ liệu đề không có giá vốn hàng bán |

## 7. Bút toán ghi sổ khi đối tác trả tiền (thêm sau, cùng ngày)

Góp ý: "Kế toán phải lập phiếu thu thì mới nhảy vào phần mềm kế toán? Phần mềm tự động có hay chưa?"

- Khi J&T trả tiền (trả đủ, trả một phần, hoặc tiền về trước khi duyệt xong), app tự tạo việc "Ghi sổ tiền J&T trả" kèm bút toán soạn sẵn: Nợ 112 (tiền gửi ngân hàng) / Có 131 (phải thu khách hàng) đúng số tiền đã về, ghi chú "Báo Có ngân hàng, đơn ORD-00047".
- Vì sao là 112/131: lúc bán, sổ đã ghi Nợ 131 (J&T còn phải trả). Tiền về thì chuyển từ 131 sang 112. Bộ dữ liệu đề ghi đúng như vậy (`gl_journal.csv`, `ar_subledger.csv`).
- Trả nhiều lần thì mỗi lần một bút toán ("lần 2"...).
- Kế toán và chủ shop cùng duyệt như mọi bút toán khác. Duyệt xong kế toán mới sao chép được, nhập vào phần mềm kế toán rồi bấm "Xác nhận đã ghi sổ". Đơn chỉ hoàn tất sau bước này, nên không còn chuyện tiền đã về mà sổ vẫn ghi J&T còn nợ.
- Lúc chờ ghi sổ, đầu trang đơn hiện "Cần ghi sổ 418,460 VND". Lịch sử đơn hàng chuyển "J&T chuyển tiền" và "Ngân hàng" sang "Đã nhận"; "Đã về tài khoản" cập nhật theo số đã nhận.
- Chỉ áp dụng cho ca đối tác chậm trả (COD chưa nộp, sàn hoặc cổng thanh toán trả trễ).

Cách demo (ORD-00047, vai Kế toán):

1. Bấm "Duyệt".
2. Bấm "Xác nhận đã gửi", nhập mã yêu cầu bất kỳ.
3. Bấm "Trả đủ". App tạo việc "Ghi sổ tiền J&T trả" 418,460, đầu trang đổi thành "Cần ghi sổ". Muốn demo trả nhiều lần thì bấm "Trả một phần".
4. Kế toán duyệt, đổi vai Chủ shop rồi duyệt tiếp.
5. Đổi lại vai Kế toán, bấm "Sao chép", rồi "Xác nhận đã ghi sổ". Đơn hoàn tất, Tổng quan còn 7 đơn cần xử lý.

Cần người rành kế toán xem: bút toán Nợ 112 / Có 131 có khớp cách shop đang ghi không. Có shop ghi phí J&T lúc nhận tiền chứ không ghi lúc bán; khi đó bút toán sẽ khác.

## 8. Khách còn nợ (thêm sau, cùng ngày)

Góp ý: khách mua đơn 10 triệu, chuyển khoản 5 triệu, nợ 5 triệu.

- Tổng quan, ô "Cần xử lý" có thêm dòng "Trong đó khách còn nợ ..." (MCH-018: 23,000; MCH-011: 100,000; MCH-015: 58,000).
- Màn kênh bán có thêm dòng "Trong đó khách còn nợ" dưới "Công nợ chưa thu". Mục "Cách tính" ghi rõ công nợ gồm tiền đối tác chưa trả và tiền khách còn nợ.
- Số liệu lấy từ các đơn đề bài xếp loại "khách thanh toán thiếu" (đã giao hàng, khách mới trả một phần), mỗi shop 1 đơn. Các đơn này không nằm trong 5 mã đơn demo nên chỉ hiện ở số tổng, không mở chi tiết được.
- Khi pitch: ca khách nợ thường gặp ở shop bán cho doanh nghiệp, còn khách mục tiêu là shop bán lẻ online. Nên nói đây là phần mở rộng, không đưa vào ca demo chính.

## 9. Nút (thêm sau, cùng ngày)

- Nút gạt ở màn Kết nối dữ liệu và Cài đặt: bên cạnh mỗi nút có chữ "Đã kết nối" (xanh) hoặc "Chưa kết nối" (xám), để biết bật nút là cho app đọc nguồn đó.
- Danh sách bước ở màn Đối soát lần đầu: bước chưa chạy là ô trống, bước đang chạy viền xanh, chạy xong thành ô xanh có dấu tick (bỏ số 1 đến 5).
- Nút "Bắt đầu đối soát": khi bấm, nút giữ màu và đổi thành "Đang đối soát…" có vòng xoay, thay vì mờ đi như đang bị khóa.
- Ô "Tiền về trước khi duyệt xong" chỉ dùng cho demo, đã chuyển từ khung Xử lý lên thanh demo trên cùng, đổi tên thành "Giả lập tiền về trước khi duyệt xong". Chỉ hiện ở trang đơn có yêu cầu đòi tiền đang chờ duyệt. Trên điện thoại, thanh demo ẩn các ô giả lập như trước.

## Chưa làm

- Màn chi tiết cho đơn khách còn nợ (ghi nhận khoản nợ theo thỏa thuận, hạn trả, nhắc khách): cần mở thêm 1 mã đơn ngoài 5 mã của đề.
- Cho xem 1 đơn mẫu ngay ở bước đầu để người dùng hiểu app nhanh hơn.

## Kiểm tra đã chạy

- Bấm thử cả 3 shop: số đơn ở Tổng quan cộng đủ (59, 59, 61), không có lỗi hiển thị.
- Quy trình 2 người duyệt ở ORD-00219 và ORD-00373 vẫn chạy đúng, bút toán soạn sẵn vẫn hiện.
- Số phí tách ra cộng lại đúng tổng: 6,540 + 11,000 = 17,540 (J&T); 2,010 + 11,000 = 13,010 (GHTK).
- Xem trên máy tính và điện thoại, không vỡ bố cục. Link Vercel đã giống bản trên máy, không có lỗi trên trang.
- Mục 7: thử đủ 3 đường J&T trả đủ, trả một phần rồi trả nốt (2 bút toán: 200,000 và 218,460), tiền về trước khi duyệt xong. Sau khi ghi sổ, MCH-018 thành 46 đã khớp, 7 cần xử lý.
- Mục 7 và 8 đã đưa lên Vercel, chưa đưa lên GitHub.

## File đã sửa

`hackathon-h4b/ui/app.js`, `app.css`, `build_data.py`, `data.js` (tạo lại từ `build_data.py`).
