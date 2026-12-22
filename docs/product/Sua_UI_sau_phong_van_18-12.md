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

- Màn Kết nối dữ liệu bỏ nút gạt. Mỗi nguồn có nút "Kết nối" (mở màn cấp quyền chỉ đọc, chọn phần mềm như KiotViet, Sapo, MISA) và "Tải file lên" (CSV hoặc Excel). Tài khoản VPBank có "Kết nối qua VPBank NEO"; ngân hàng khác chỉ tải file sao kê. Kết nối xong hiện "Đã kết nối KiotViet", "Đã tải file 01/09–02/12" hoặc "Đã kết nối qua VPBank NEO", có nút "Gỡ". Khớp với BPMN To-Be bước 5, 7 (kết nối từng nguồn, đồng ý chia sẻ) và Sequence Diagram (bản đầu tải file lên). Nút "Dùng dữ liệu mẫu cho cả 5 nguồn" giữ lại để demo nhanh. Bản demo không đọc nội dung file và bỏ qua bước đăng nhập phần mềm.
- Màn Cài đặt vẫn dùng nút gạt để tắt từng nguồn, bên cạnh có chữ "Đã kết nối" hoặc "Chưa kết nối".
- Danh sách bước ở màn Đối soát lần đầu: tiêu đề đổi thành "Hệ thống sẽ thực hiện", trước khi chạy là chữ đánh số 1 đến 5 (không có ô để bấm). Khi chạy, bước đang làm có vòng xoay, xong thì thành dấu tick xanh. Lý do: mẹ tưởng ô tròn, ô vuông là chỗ phải bấm.
- Nút "Bắt đầu đối soát": khi bấm, nút giữ màu và đổi thành "Đang đối soát…" có vòng xoay, thay vì mờ đi như đang bị khóa.
- Ô "Tiền về trước khi duyệt xong" chỉ dùng cho demo, đã chuyển từ khung Xử lý lên thanh demo trên cùng, đổi tên thành "Giả lập tiền về trước khi duyệt xong". Chỉ hiện ở trang đơn có yêu cầu đòi tiền đang chờ duyệt. Trên điện thoại, thanh demo ẩn các ô giả lập như trước.

## 10. Nút góp ý cho người dùng thử (thêm sau, cùng ngày)

- Nút "Góp ý" cố định ở góc phải dưới, ở mọi màn. Bấm vào mở khung: tự ghi màn hình, shop, vai trò đang xem (và mã đơn nếu đang ở trang đơn), người dùng gõ nội dung, tên không bắt buộc.
- Góp ý lưu riêng tư vào kho Vercel Blob `full-moon-squad-feedback` (khu vực Singapore) của project full-moon-squad-ui. Chỉ nhận gửi từ chính trang demo, tối đa 2.000 ký tự.
- Xem góp ý: chạy `hackathon-h4b/ui/xem_gop_y.sh` (cần Vercel CLI đã đăng nhập), in ra danh sách theo giờ Việt Nam.
- Code: `ui/api/feedback.js`, `ui/package.json`.

## 11. Audit onboarding và làm lại Cài đặt (19/12)

Đóng vai chủ shop Denim Dust Studio (bán TikTok Shop, Shopee, website; ngân hàng Vietcombank), đi lại từ đầu và hỏi "vì sao" ở mỗi chỗ.

### Lỗi tìm thấy ở onboarding và cách sửa

| Chỗ | Vấn đề | Đã sửa |
|---|---|---|
| Kết nối sàn | Shop bán cả Shopee và TikTok Shop nhưng chỉ chọn được 1 sàn. Mỗi sàn là một tài khoản người bán riêng. | Chọn nhiều sàn cùng lúc, mặc định tick sẵn các sàn shop đang bán. |
| Tài khoản ngân hàng (không phải VPBank) | Chỉ có nút "Tải file lên", người dùng không biết vì sao không kết nối được. | "Vietcombank · Tải sao kê Excel, CSV". VPBank ghi "VPBank · Kết nối trực tiếp". |
| Nguồn tải file | Không nói file chỉ có dữ liệu đến ngày tải. BPMN yêu cầu đối soát hằng ngày. | "File không tự cập nhật. Tải file mới tại Cài đặt › Kết nối dữ liệu." |
| Biểu phí đối tác | App tính số tiền đáng lẽ nhận từ biểu phí (đề bài R2), nhưng onboarding không nhắc tới và không có chỗ xem. | Bước đối soát ghi "Tính số tiền dự kiến nhận theo biểu phí đối tác". Cài đặt có mục Biểu phí đối tác. |
| Hạn mức tự duyệt | Ghi "Tối đa 1,000,000" mà không nói để làm gì. | "Vượt hạn mức cần chủ shop duyệt. Tối đa 1,000,000 VND" (theo R5). |
| Nút "Bỏ qua" | Người dùng thật không có lý do bỏ qua cả thiết lập. Đây là nút cho người demo. | Chuyển lên thanh demo, đổi tên "Bỏ qua thiết lập". |
| Tên bước | Thanh bước ghi "Nguồn dữ liệu", tiêu đề ghi "Kết nối dữ liệu". | Thống nhất "Kết nối dữ liệu". |

### Còn để ngỏ, cần team chốt

- Shop không có kế toán (hộ kinh doanh, chủ tự đối soát, đề bài có nhắc): R5 cần người duyệt thứ hai độc lập. Ai là người thứ hai? Hiện app luôn có kế toán Lan Phương.
- Nguồn kết nối bằng API cần sàn và phần mềm duyệt app làm đối tác (Sapo Partner, Shopee Open Platform). Khi pitch nói đây là bước triển khai thật, bản đầu chạy bằng VPBank và file.

### Màn Cài đặt mới (theo cách sắp xếp của Sapo, Shopify)

Chữ viết ngắn kiểu nhãn phần mềm, mỗi mục tối đa một dòng mô tả. Menu bên trái chia 2 nhóm; trên điện thoại thành hàng nút cuộn ngang.

**Tài khoản** (mỗi người tự sửa của mình)
- Hồ sơ: họ tên, vai trò, email và số điện thoại (che bớt), đổi mật khẩu (tối thiểu 8 ký tự, có chữ và số; không lưu mật khẩu).
- Bảo mật đăng nhập: xác thực 2 bước, danh sách thiết bị đang đăng nhập, đăng xuất từng thiết bị hoặc tất cả thiết bị khác (Sapo có tính năng tương tự).
- Thông báo: tóm tắt hằng ngày, việc chờ duyệt, khoản quá hạn, tiền về khác dự kiến; kênh nhận ứng dụng, email, Zalo.

**Cửa hàng** (chủ shop sửa, kế toán chỉ xem)
- Thông tin cửa hàng: tên, loại hình, mã, ngân hàng nhận tiền, kênh bán; cấu hình đối soát (giờ chốt 23:59, ngày làm việc thứ 2 đến thứ 6 trừ ngày lễ, GMT+7, VND) theo quy tắc của đề.
- Nhân viên và phân quyền: danh sách, mời nhân viên (Kế toán hoặc Người xem), hạn mức kế toán tự duyệt, sửa sổ kế toán luôn cần 2 người.
- Kết nối dữ liệu: trạng thái từng nguồn (Đang hoạt động, Cần file mới, Đã cập nhật, Tạm dừng, Chưa kết nối), tải file mới, tạm dừng, bật lại.
- Biểu phí đối tác: phí và thời gian tiền về theo hợp đồng, lịch sử đổi phí, thêm biểu phí có ngày áp dụng. Lấy từ `reference/merchant_provider_contracts.csv` (biểu phí giả lập).
- Chia sẻ dữ liệu: chia sẻ doanh thu với VPBank, ẩn thông tin người mua (luôn bật).

**Khác:** Nhật ký hoạt động, Đăng xuất.

### Đăng nhập, đăng xuất
- Cài đặt không còn nằm trên menu trái và thanh dưới (điện thoại). Bấm avatar góc phải trên mở menu tài khoản kiểu Shopify, Google: tên và email; danh sách cửa hàng để chuyển nhanh (chủ có nhiều shop); Cài đặt (mở trang đầy đủ), Nhật ký hoạt động, Gửi góp ý; Đăng xuất. Chọn mục hoặc bấm ra ngoài thì menu đóng. Cán bộ VPBank không có Cài đặt, chuyển cửa hàng.
- Đã sửa lỗi trên màn hẹp: bấm avatar không hiện gì do một dòng CSS cũ ẩn mất khung menu.
- Màn Đăng nhập: email hoặc số điện thoại, mật khẩu, Quên mật khẩu, Đăng nhập bằng VPBank NEO. Bản demo nhận mọi giá trị, không gửi đi đâu, và ghi rõ trên màn.
- Mọi thao tác đổi mật khẩu, bật xác thực 2 bước, đăng xuất thiết bị, mời nhân viên, đổi biểu phí đều ghi vào Nhật ký, không lưu mật khẩu, email hay số điện thoại.

## 12. Đồng bộ giao diện, bỏ các chi tiết trông "AI" (19/12)

Soát lại từ Đăng nhập, 3 bước onboarding tới Tổng quan (máy tính và điện thoại). Sửa chung một lần trong CSS để mọi màn giống nhau.

| Chỗ | Trước | Sau |
|---|---|---|
| Thanh đầu trang | Dải màu chuyển xanh dương sang xanh lá | Nền trắng, viền mảnh; logo xanh, tên shop tách bằng vạch dọc |
| Menu trái, mục đang chọn | Ô dải màu chuyển, chữ trắng | Ô trắng có viền, chữ xanh đậm |
| Thẻ (card) | Bo góc 14px, đổ bóng | Bo 10px, viền 1px, không đổ bóng; nút và ô nhập bo 8px |
| 3 ô số liệu ở Tổng quan | Nền cam, xanh lá, xanh da trời nhạt | Nền trắng có viền, chấm màu cạnh nhãn, số cùng cỡ |
| Ghi chú | Mọi ghi chú nền cam | Ghi chú thông tin nền xám nhạt; chỉ cảnh báo (file cũ, AI lỗi, quá hạn) nền cam |
| Trạng thái trống | Icon to ở giữa thẻ | Icon nhỏ, canh trái, một dòng |
| Nút Đối soát lại | Chữ xanh dạng link | Nút viền như các nút phụ khác |
| Nhãn nhóm (Tài khoản, Cửa hàng…) | Chữ in hoa giãn cách | Chữ thường, đậm vừa |
| Menu avatar | Avatar mất nền, nút to có viền, ô xám | Danh sách gọn có icon, chuyển cửa hàng, vạch chia nhóm |

## 13. Khung "Hoàn tất thiết lập" ở Tổng quan (19/12)

Theo cách Sapo làm checklist cho shop mới. Onboarding 3 bước giữ nguyên; những việc không xong được ngay lúc đầu chuyển thành checklist ở Tổng quan.

- Chỉ chủ shop thấy. Thanh tiến độ "Đã hoàn thành x/6 bước", thu gọn được, xong hết thì tự ẩn.
- Mỗi lần mở một việc: một dòng mô tả và một nút dẫn tới đúng thẻ trong Cài đặt.

| Việc | Xong khi | Nút |
|---|---|---|
| Đối soát lần đầu | Đã chạy (luôn xong khi vào Tổng quan) | |
| Kết nối đủ nguồn dữ liệu | Mọi nguồn shop dùng đều đang hoạt động (hiện x/y nguồn) | Kết nối dữ liệu |
| Kiểm tra biểu phí đối tác | Chủ shop bấm "Xác nhận biểu phí" ở Cài đặt › Biểu phí đối tác | Xem biểu phí |
| Nhận thông báo qua Zalo | Bật kênh Zalo | Cài thông báo |
| Bật xác thực 2 bước | Bật ở Bảo mật đăng nhập | Bật xác thực |
| Chia sẻ doanh thu với VPBank | Đã đồng ý chia sẻ (không bắt buộc) | Xem chi tiết |

Thêm nút "Xác nhận biểu phí" ở thẻ Biểu phí đối tác; xác nhận xong ghi ngày và ghi vào Nhật ký.

## 14. Sửa theo feedback mentor V2 (20/12)

Nguồn: "[H4B] Full Moon Squad _ Feedback V2 – Wireframe, API và xử lý đối soát". Chỉ làm phần UI và tài liệu; phần backend (Swagger, SQLite views, so sánh model, load test) để Hậu, Dũng.

| Màn | Trước | Sau |
|---|---|---|
| Menu chính | Tổng quan, Việc cần làm, Đơn hàng, Kênh bán, Nhật ký. Cài đặt nằm sau avatar | Tổng quan, Việc cần làm, Đơn hàng, Kênh bán, Kết nối dữ liệu, Hệ thống. Avatar còn Tài khoản, Hệ thống, Nhật ký. Trên điện thoại, Hệ thống nằm trong avatar |
| Kết nối dữ liệu | Nằm trong Cài đặt, nút "Kết nối" | Trang riêng. Mỗi nguồn: "Kết nối API" và "Tải file lên" có icon; đã kết nối thì "Thêm dữ liệu" (Đồng bộ ngay hoặc Tải file lên). Hiện "Đồng bộ lần cuối". Có khung quy tắc nhập dữ liệu |
| Thiết lập › Bước 1 (sửa lại theo Quỳnh) | Mỗi nguồn có 2 nút Kết nối API, Tải file lên; chữ dài | Tiêu đề "Nhập dữ liệu". Trên cùng là khung xanh nổi bật "Kết nối API" (icon đồng bộ, nút chính "Kết nối"; đã kết nối thì "Đã kết nối API x/5 nguồn" và nút "Quản lý"). Dưới là "Hoặc tải file lên", mỗi nguồn một nút "Tải lên". Vào màn là tự mở cửa sổ Kết nối API; "Để sau" thì đóng, mở lại bằng khung xanh |
| Cửa sổ Kết nối API | Ô chọn phần mềm + nút Kết nối | Làm theo kiểu trang Tích hợp của các phần mềm lớn: chia nhóm theo nguồn, mỗi phần mềm là một thẻ có logo chữ viết tắt, tên, nút "Kết nối". Đã kết nối thì thẻ viền xanh, "Đồng bộ 23:59 02/12", nút "Ngắt"; nhóm có nhãn "Đã kết nối". Ngân hàng không phải VPBank: thẻ mờ "Chưa hỗ trợ kết nối API", không có nút (cửa sổ này chỉ để kết nối API; tải sao kê ở màn Nhập dữ liệu). Sàn TMĐT chỉ hiện sàn shop đang bán. Chân cửa sổ: "Quyền chỉ đọc", số nguồn đã kết nối, nút Để sau / Xong |
| Nhập file | Chọn file là xong | 3 bước: chọn file và tải file mẫu, ghép cột (gợi ý sẵn, chuẩn hóa ngày và số tiền), xem trước (dòng hợp lệ, dòng trùng bỏ qua, dòng lỗi sửa được), rồi xác nhận |
| Thiết lập | Ba bước tròn, có bước Người duyệt | Thanh tiến độ "Bước x/3". Bước: Kết nối dữ liệu, Đối soát lần đầu, Kết quả. Màn Kết quả hiện số đơn khớp, đang về, cần xử lý, tiền thiếu, bảng "Quy tắc duyệt" (Đến 1,000,000 VND: Kế toán; Trên 1,000,000 VND và Sửa sổ kế toán: Kế toán › Chủ shop) có link "Chỉnh sửa" mở hộp đổi hạn mức, rồi nút "Hoàn thành thiết lập" mở Tổng quan |
| Tổng quan › Hoàn tất thiết lập | Mở sẵn danh sách 6 bước | Mặc định chỉ là một thanh: tiêu đề, "Đã hoàn thành 2/6 bước", thanh tiến độ. Bấm vào mới mở danh sách, để số liệu đối soát nằm ngay dưới |
| Tổng quan | Không có số theo kênh | Bảng "Theo kênh bán": đơn, tỷ lệ khớp, phí, tiền về sau, công nợ chưa thu. Bấm kênh mở Đơn hàng đã lọc kênh đó. Ghi "Demo hiển thị 1/8 đơn cần xử lý" |
| Đơn hàng | Số trên tab là số đơn demo | Số trên tab là tổng đơn thật; ghi "Demo hiển thị 1/6 đơn". Đổi tab không mất bộ lọc kênh |
| ORD-02186 | "Hạn 03/12" | Danh sách và chi tiết cùng ghi "Dự kiến 02/12", "Ân hạn đến hết 03/12". Chi tiết có Rủi ro 0 VND, kiểm tra lại 04/12 |
| Trang đơn | Không so phí | Khung "Đối chiếu phí": theo hợp đồng, đối tác đã trừ, đã ghi sổ. ORD-00373: VNPAY trừ 16,386, hợp đồng 8,193 vì trừ phí cả 2 giao dịch. Bước Ngân hàng chưa có giao dịch hiện màu xám |
| Việc cần làm | Bấm vào mở đơn | Bấm vào mở đơn và cuộn tới đúng việc, có viền đánh dấu |
| Tin soạn sẵn | Không ghi người nhận | Ghi "Gửi tới" lấy từ hồ sơ đối tác hoặc phần mềm bán hàng. Khi duyệt phải tick "Đã kiểm tra người nhận" |
| ORD-00373 tin gửi khách | "Shop đang hoàn 931,000…" | Khi chờ duyệt: "Shop đang kiểm tra giao dịch trùng và sẽ báo lại". Sau khi duyệt mới đổi sang tin đã hoàn tiền |
| ORD-00219 | Không có nhãn | Nhãn "Cần kiểm tra", ghi chứng từ cần xem và "Khoản 178,000 chỉ tính một lần" |
| Lịch sử đơn hàng (ORD-00047) | Bước J&T chuyển tiền "Chưa có" màu đỏ | Ghi "Trễ hạn 79 ngày" màu đỏ. Bước Ngân hàng "Chưa có giao dịch" màu xám |
| Tin soạn sẵn | Nhãn "AI soạn" | Nhãn "Gợi ý" |
| Trợ lý AI (mới) | Chỉ có Hỏi AI trong từng đơn | Khung chat nhỏ kiểu Messenger, Shopee: nút tròn xanh góc phải dưới (kế toán, chủ shop), bấm mở cửa sổ 340×460. Đầu khung "Trợ lý AI · Dữ liệu đến 02/12/2026"; lời chào "Xin chào, bạn cần hỗ trợ gì?"; tin nhắn dạng bong bóng; gợi ý nhanh: Việc cần xử lý, Số tiền còn thiếu, Phí theo kênh, Tiền sắp về; ô "Nhập tin nhắn" với nút gửi (mũi tên, xám khi chưa nhập). Hỏi theo mã đơn ORD-xxxxx. Câu trả lời lấy từ dữ liệu của shop, có link "Xem tất cả", "Xem chi tiết" hoặc mã đơn. AI lỗi: "Trợ lý tạm ngừng. Vui lòng thử lại sau." Nút Góp ý dời sang trái nút chat |
| Hỏi AI | 3 nút trả lời cố định | Khung chat theo đơn: gợi ý "Vì sao thiếu tiền?", "Cần xem chứng từ nào?", "Ai duyệt?" và ô nhập câu hỏi. 5 lượt mỗi đơn mỗi ngày; hết lượt hiện giờ mở lại và nút "Liên hệ kinh doanh" |
| AI lỗi | Ô cam "AI đang lỗi", ẩn Hỏi AI | Nhãn xám "AI tạm ngừng" và nút "Thử lại", số liệu giữ nguyên |
| Tổng quan › nút góc phải (sửa lại theo Quỳnh) | "Đối soát lại" | "Cập nhật dữ liệu": mở danh sách nguồn, nguồn API có "Đồng bộ ngay" và giờ đồng bộ lần cuối, nguồn file có "Tải file mới" và khoảng ngày của file. Dòng phụ ghi "· x nguồn từ file". Sau khi đồng bộ hoặc nhập file, hệ thống tự đối soát đơn mới và đơn chưa khớp, thông báo "Đã đối soát lại x đơn" và ghi nhật ký "Đối soát tự động". Đối soát lại theo khoảng ngày chỉ còn ở trang Kết nối dữ liệu |
| Đối soát lại | Bấm là chạy | Hộp chọn khoảng ngày và phạm vi (đơn mới, chưa khớp, có thay đổi / tất cả), xem trước số đơn sẽ chạy và số bỏ qua, rồi mới chạy |
| Kênh bán (làm lại theo Quỳnh) | Khung biểu đồ, thẻ từng kênh, Biểu phí, Giao dịch ngoài bán hàng, Cách tính: 5 khung riêng | Một dashboard duy nhất, 2 tab: Hiệu quả, Biểu phí (tab dạng gạch chân như Shopify, Stripe). Bỏ tab "Ngoài bán hàng" (lãi ngân hàng, phí tài khoản): không phải kênh bán; hệ thống vẫn tự loại các giao dịch này khỏi doanh thu. Tab Hiệu quả: hàng số tổng (Doanh thu, Công nợ chưa thu, Phí, Đã khớp), rồi mỗi kênh một hàng: thanh Doanh thu, thanh Tình trạng (Đã khớp / Đang về / Cần xử lý), thanh Phí, Đề xuất. Di chuột hoặc chạm vào hàng thì hiện số đầy đủ và lý do đề xuất. Cách tính nằm trong nút ⓘ. Nút "Thêm kênh bán" ở góc phải, kế toán và chủ shop đều thấy. Tên trang đổi thành "Kênh bán" |
| Quản trị kênh bán | Trang Kênh bán chỉ xem | Thêm "Thêm kênh bán", "Sửa biểu phí". Biểu phí chuyển từ Cài đặt sang đây. Sửa biểu phí có phí cũ và mới, từ ngày, đến ngày, nguồn, số đơn bị ảnh hưởng. Có lịch sử thay đổi (MoMo 1,1% → 1,5% từ 15/10/2026, 4 đơn của Organic Góc Bếp). Ghi quy tắc "Giả định thẻ nội địa", COD, ví sàn |
| Hệ thống › Nhân viên và phân quyền | Hạn mức và sửa sổ | Thêm: mặc định 1 người duyệt; vượt hạn mức hoặc sửa sổ: kế toán trước, chủ shop sau; không có kế toán: chủ shop trước, người được chỉ định sau (chọn trong danh sách, mời với vai trò Quản lý) |
| Nhật ký | Danh sách hoạt động | Nằm trong Hệ thống. Lọc: Nhập dữ liệu, Biểu phí, Đối soát, Duyệt, Kết quả, Khác. Mỗi dòng ghi ai, lúc nào (giờ và ngày), thay đổi gì và căn cứ |

Tài liệu: Sequence Diagram lên V1.2 (sơ đồ 2 vẽ lại phần đồng bộ, tải file, đối soát lại; ghi `store.db`; thêm các endpoint mentor đề xuất, ghi "Planned"; ghi chú Hỏi AI và quy tắc duyệt).

Kiểm tra trên bản ở máy: tải file 3 bước (ghép trùng cột báo lỗi, sửa dòng lỗi tăng số dòng hợp lệ), thiết lập đến màn Kết quả rồi Tổng quan, bấm kênh lọc đơn, ORD-02186, duyệt ORD-00047 phải tick người nhận, ORD-00373 đổi tin sau duyệt, ORD-00219 Cần kiểm tra, AI tạm ngừng, sửa biểu phí MoMo từ 01/11 (ảnh hưởng 2 đơn) rồi đối soát lại, lọc nhật ký, Hệ thống, Tài khoản. Không có lỗi console. Điện thoại 375px không tràn ngang.

### Rà lại chữ toàn app (20/12)

Bỏ các câu giải thích dưới tiêu đề và trong hộp thoại, theo cách các app lớn làm (tiêu đề ngắn, không dòng mô tả nếu tiêu đề đã đủ nghĩa). Một số ví dụ:

| Trước | Sau |
|---|---|
| Nhật ký: "Ghi tự động: ai làm, lúc nào, thay đổi gì và căn cứ. Không chỉnh sửa được." | Bỏ |
| Kênh bán: "Di chuột hoặc chạm vào từng kênh để xem số liệu." | Bỏ |
| Tổng quan › Theo kênh bán: "Chọn kênh để xem đơn hàng. Tiền về sau: số ngày làm việc trung bình. Đơn vị: VND" | Bỏ |
| Nhập dữ liệu: "Kết nối hoặc tải lên dữ liệu từng nguồn để bắt đầu đối soát." | Bỏ |
| Kết nối API: "Chọn phần mềm shop đang dùng. Dữ liệu tự đồng bộ hằng ngày." | Bỏ |
| Kết nối dữ liệu: khung "Quy tắc nhập dữ liệu" 3 dòng | Nút ⓘ cạnh "Quyền chỉ đọc" |
| Cập nhật dữ liệu: "Hệ thống tự đối soát sau mỗi lần cập nhật." | Bỏ |
| Ghép cột: "Ngày đổi về dạng năm-tháng-ngày. Số tiền bỏ dấu phân cách, đơn vị VND." | Bỏ (bảng ghép cột đã có ví dụ) |
| Các câu "Bản demo bỏ qua bước đăng nhập", "Bản demo không đọc nội dung file…", "Bản demo: nhập bất kỳ…", "Bản demo không gửi lời mời." | Bỏ (thanh demo trên cùng đã ghi "Bản demo") |
| Hỏi AI: "Hỏi về số tiền, phí, hạn thanh toán, chứng từ hoặc người duyệt của đơn này." | Bỏ |
| AI lỗi: "AI tạm ngừng. Số liệu và đề xuất vẫn dùng được." | "AI tạm ngừng" và nút "Thử lại" |
| Tin soạn sẵn: "AI tổng hợp từ chứng từ của đơn. Kiểm tra trước khi gửi." | "Kiểm tra trước khi gửi." |
| Đơn không mở được: "Đơn không tồn tại hoặc không thuộc shop này." | "Không tìm thấy đơn hàng." |
| Gợi ý gắn đơn: "Gợi ý theo số tiền và thời gian, chưa có mã đơn xác nhận. Kế toán kiểm tra trước khi gắn." | "Gợi ý theo số tiền và thời gian. Kiểm tra trước khi gắn." |
| Các bước đối soát: "Tải đơn hàng, sao kê và sổ kế toán", "Tính số tiền dự kiến nhận theo biểu phí đối tác", "Phân loại chênh lệch, lập đề xuất xử lý" | "Tải dữ liệu", "Tính số tiền dự kiến nhận", "Phân loại chênh lệch" |
| Toast hoàn thành thiết lập: "Đã hoàn thành thiết lập. Chọn vai trò Kế toán để duyệt." | "Đã hoàn thành thiết lập." |

## 15. Đề xuất theo kênh ở màn Kênh bán (22/12)

Sửa trên code mới nhất của team (`main`, commit `512d430`). Đã lên full-moon-squad-ui.vercel.app ngày 22/12. Code ở nhánh `feat/channel-page`, chưa gộp vào `main` và chưa có trên link MVP.

| Chỗ | Trước | Sau |
|---|---|---|
| Quyết định | Nhãn màu "Thêm kênh", "Giữ kênh" cạnh câu đề xuất | Bỏ nhãn, quyết định nằm ở đầu câu: "Giữ kênh, khuyến khích khách thanh toán trước" |
| Lý do | Một đoạn văn gộp nhiều đối tác | Một dòng: "10/32 đơn thu COD, 2 đơn quá hạn 1,161,970 VND" |
| VPBank | Đoạn "Phương án VPBank" kèm câu ghi chú giả định | Một dòng "Tham khảo thêm", bấm "Xem chi tiết" mở bảng so với phương thức đang dùng (phí, tiền về) |
| Phí VPBank | "là giả định" | "Chưa có biểu phí", "Chưa có số liệu", ghi nguồn và ngày |

**Bố cục trang, làm lại cùng ngày** (tham khảo Shopify Analytics, Stripe, HubSpot):

| Chỗ | Trước | Sau |
|---|---|---|
| Phần trên | 4 ô số và bảng 6 cột | 4 biểu đồ: Doanh thu theo kênh (tròn), Đơn hàng theo trạng thái (tròn), Phí theo kênh (thanh), Tiền quá hạn chưa về theo bên phải trả, chia đến 60 và trên 60 ngày (thanh). Di chuột để xem số chi tiết |
| Đề xuất theo kênh | Thẻ mở sẵn hết | Danh sách, mỗi kênh một dòng: số đơn, câu đề xuất, đánh giá. Bấm vào mới mở Vấn đề, Đề xuất, Tham khảo thêm |
| "Tiền quá hạn theo bên phải trả" trong từng thẻ | Có | Bỏ, đã có biểu đồ |

- Câu đề xuất tính từ các đơn còn mở của kênh. Đề xuất "Đổi" hoặc "Bỏ kênh" vẫn lấy nguyên câu từ backend.
- TikTok Shop, Shopee không có dòng tham khảo vì sàn tự thanh toán.
- Backend vẫn trả lời câu cũ và loại ADD, cần sửa cho khớp.

## Chưa làm

- Màn chi tiết cho đơn khách còn nợ (ghi nhận khoản nợ theo thỏa thuận, hạn trả, nhắc khách): cần mở thêm 1 mã đơn ngoài 5 mã của đề.
- Cho xem 1 đơn mẫu ngay ở bước đầu để người dùng hiểu app nhanh hơn.

## Kiểm tra đã chạy

- Bấm thử cả 3 shop: số đơn ở Tổng quan cộng đủ (59, 59, 61), không có lỗi hiển thị.
- Quy trình 2 người duyệt ở ORD-00219 và ORD-00373 vẫn chạy đúng, bút toán soạn sẵn vẫn hiện.
- Số phí tách ra cộng lại đúng tổng: 6,540 + 11,000 = 17,540 (J&T); 2,010 + 11,000 = 13,010 (GHTK).
- Xem trên máy tính và điện thoại, không vỡ bố cục. Link Vercel đã giống bản trên máy, không có lỗi trên trang.
- Mục 7: thử đủ 3 đường J&T trả đủ, trả một phần rồi trả nốt (2 bút toán: 200,000 và 218,460), tiền về trước khi duyệt xong. Sau khi ghi sổ, MCH-018 thành 46 đã khớp, 7 cần xử lý.
- Mục 7, 8 đã đưa lên Vercel và GitHub. Mục 9 (màn kết nối mới, danh sách bước) và mục 10 đã lên Vercel, chưa lên GitHub.
- Mục 10: gửi thử một góp ý trên link thật, lưu được và đọc lại được, sau đó đã xóa bản gửi thử.

## File đã sửa

`hackathon-h4b/ui/app.js`, `app.css`, `build_data.py`, `data.js` (tạo lại từ `build_data.py`).

## 16. Sửa khung trắng che cột Việc cần làm (22/12)

Đã lên full-moon-squad-ui.vercel.app và nhánh `feat/channel-page`, chưa có trên `main` và link MVP. Tạo việc xong ở ORD-00047, nút "Sao chép nội dung" bị phóng thành khung trắng che cột Việc cần làm, vì trùng tên lớp CSS `.cp` với khung Trợ lý AI. Đổi lớp của nút thành `.copy` trong `ui/app.js` và `ui/app.css`.
