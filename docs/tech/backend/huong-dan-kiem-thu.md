# Hướng dẫn kiểm thử

Web: https://full-moon-squad-mvp.vercel.app

Có hai cách: bấm tay trên web theo danh sách dưới đây, hoặc để máy chạy (cuối trang).

## Trước khi test

- Thanh **Bản demo** trên cùng dùng để đổi vai trò (kế toán Lan Phương, chủ shop Hoàng Nam), đổi shop và **Đặt lại**.
- Mọi người mở web đều dùng chung một bộ dữ liệu. **Đặt lại** xóa việc đã duyệt, file đã nhập, mức phí và cài đặt của shop đang chọn, với tất cả mọi người. Báo nhóm trước khi bấm.
- Đổi sang shop chưa thiết lập thì web mở màn thiết lập. Bấm **Bỏ qua thiết lập** trên thanh Bản demo để vào thẳng.
- Các con số dưới đây là lúc shop vừa được đặt lại. Nên test theo thứ tự.

## Danh sách tính năng

Phần A đến D dùng shop **Organic Góc Bếp**. Phần E đến F dùng shop **Denim Dust Studio**.

### A. Thiết lập lần đầu

| # | Tính năng | Cách bấm | Phải thấy |
|---|---|---|---|
| 1 | Điều khoản và chia sẻ dữ liệu | Bấm **Đặt lại**, đọc bước 1, tích ô đồng ý, bấm **Đồng ý và tiếp tục** | Chưa tích thì nút xám. Thanh tiến độ chuyển sang bước 2/3 |
| 2 | Kết nối API, nhiều hãng giao | Bấm **Kết nối API**, cuộn xuống, bật GHN và J&T | Bật được cả hai, màn hình không nhảy về đầu |
| 3 | Đối soát lần đầu | Sang bước 3, bấm **Đối soát lần đầu** | Vào thẳng Tổng quan: 32 đơn, 22 đã khớp, 2 đang về, 8 cần xử lý |
| 4 | Giữ trạng thái | Tải lại trang (F5) | Vẫn ở Tổng quan, không phải thiết lập lại |

### B. Đơn hàng và duyệt

| # | Tính năng | Cách bấm | Phải thấy |
|---|---|---|---|
| 5 | Đơn COD quá hạn | Mở ORD-00047 | Thiếu 418,460 VND, hạn 14/09/2026, trễ 79 ngày, có tin nhắn soạn sẵn gửi J&T |
| 6 | Đơn chưa tới hạn | Mở ORD-02186 | Dự kiến 02/12/2026, ân hạn đến hết 03/12/2026, rủi ro 0, không có nút đòi tiền |
| 7 | Đối chiếu phí | Kéo xuống phần **Đối chiếu phí** của một đơn | Ba dòng: theo hợp đồng, đối tác đã trừ, đã ghi sổ |
| 8 | Duyệt một người | Vai trò kế toán, mở ORD-00047, bấm **Duyệt**, tích **Đã kiểm tra người nhận** rồi duyệt | Chưa tích thì không duyệt được. Duyệt xong đơn chuyển sang bước gửi J&T |

### C. Trợ lý AI (gọi AI thật)

| # | Tính năng | Cách bấm | Phải thấy |
|---|---|---|---|
| 9 | Hỏi về một đơn | Bấm **Trợ lý AI**, hỏi "Đơn ORD-00710 thiếu bao nhiêu, vì sao?" | Chữ hiện dần. Trả lời GHN chưa trả 743.510 ₫, trễ 56 ngày |
| 10 | Không giục đòi sớm | Hỏi "Có nên đòi GHTK đơn ORD-02186 hôm nay không?" | Trả lời chưa nên đòi, kiểm tra lại ngày 04/12/2026 |
| 11 | AI chuẩn bị việc | Hỏi "Chuẩn bị giúp tôi việc đòi tiền đơn ORD-00710", rồi bấm **Tạo việc** | Trước khi bấm chưa có gì được lưu. Bấm xong nút đổi thành "Đã tạo việc, mở để duyệt", nhật ký có dòng mới, việc vẫn chờ duyệt |
| 12 | Kế toán chấm AI | Vai trò kế toán, bấm **Đánh giá câu trả lời**, trả lời 4 câu hỏi | Kết quả hiện ở Hệ thống → Chất lượng AI |
| 13 | AI ngừng hoạt động | Trên thanh Bản demo, tích **Giả lập AI lỗi**, mở một đơn | Nhãn xám "AI tạm ngừng" và nút **Thử lại**. Số tiền và hạn trả vẫn còn |

### D. Nhập file

| # | Tính năng | Cách bấm | Phải thấy |
|---|---|---|---|
| 14 | Tải file sao kê | Kết nối dữ liệu → **Thêm dữ liệu** → **Tải file lên**, chọn tài khoản ngân hàng. Bấm **Tải file ví dụ để thử** rồi chọn chính file đó | Màn kiểm tra: 1 dòng mới, 1 dòng trùng, 1 dòng lỗi |
| 15 | Sửa dòng lỗi | Gõ số tiền vào ô báo lỗi, bấm kiểm tra lại | Dòng lỗi chuyển thành dòng mới |
| 16 | Nhập và tính lại | Bấm nút nhập | Đơn thiếu nhiều tiền nhất chuyển sang "Đã khớp", số việc cần xử lý giảm 1 |
| 17 | Không cộng tiền hai lần | Chọn lại đúng file đó | 0 dòng mới, 2 dòng trùng, nút nhập bị xám |

### E. Biểu phí và đối soát lại

| # | Tính năng | Cách bấm | Phải thấy |
|---|---|---|---|
| 18 | Kế toán sửa phí | Vai trò kế toán: Kênh bán → Biểu phí → **Sửa biểu phí**. Chọn MoMo, 1,9%, từ 01/11/2026 | Trước khi lưu báo ảnh hưởng 5 đơn. Lưu xong ghi "chờ chủ shop xác nhận" |
| 19 | Chặn trùng kỳ | Nhập thêm một mức MoMo cũng từ 01/11/2026 | Bị từ chối, nói rõ trùng với mức nào |
| 20 | Chủ shop xác nhận | Đổi sang chủ shop, bấm **Xác nhận biểu phí** | Hết chữ "chờ xác nhận". Kết quả đơn chưa đổi |
| 21 | Đối soát lại | Bấm **Đối soát lại**, xem số đếm trước, rồi chạy | Tính 17 đơn, bỏ qua 42 đơn, 5 đơn đổi kết quả |
| 22 | Lịch sử phí | Bấm **Lịch sử thay đổi** | Mức cũ, mức mới, ngày áp dụng, ai nhập, ai xác nhận |

### F. Duyệt hai người, phân quyền, nhật ký

| # | Tính năng | Cách bấm | Phải thấy |
|---|---|---|---|
| 23 | Khách bị trừ tiền hai lần | Mở ORD-00373 | Hoàn khách 931,000 cần một người duyệt. Sửa sổ 922,807 cần hai người |
| 24 | Thứ tự duyệt | Vai trò chủ shop, mở ORD-00373 khi chưa ai duyệt | Bấm được "Tạo việc, gửi kế toán đồng ý"; sau đó đổi vai kế toán để đồng ý. Đổi sang "Kế toán luôn duyệt trước" trong Cài đặt thì chủ shop chỉ thấy "Chờ kế toán tạo việc" |
| 25 | Thêm kênh bán | Kênh bán → **Thêm kênh bán** → Lazada | Có trong danh sách. Thêm lần nữa thì không được |
| 26 | Mời nhân viên, đổi hạn mức | Vai trò chủ shop: Hệ thống → Nhân viên và phân quyền → **Mời nhân viên**, rồi **Sửa quy tắc** | Số điện thoại bị che. Hạn mức không đặt được quá 1,000,000 |
| 27 | Nhật ký | Hệ thống → Nhật ký | Có đủ việc vừa làm: ai, lúc nào, đổi gì |
| 28 | Rút lại đồng ý chia sẻ | Vai trò chủ shop: Hệ thống → Điều khoản và chia sẻ dữ liệu → **Rút lại đồng ý** | Ghi đã rút, có dòng trong nhật ký |

Test thêm trên điện thoại: mục 3, 5, 9 và 14.

## Chưa có, không cần test

- Kết nối API tới đối tác đang mô phỏng: bật được nhưng không kéo dữ liệu thật về.
- Đăng nhập dùng tài khoản mẫu, không có mật khẩu.
- Không gửi tin thật cho đối tác hay nhân viên được mời.
- Đơn tại quầy và tiền mặt đã bỏ khỏi bản demo. Riêng ORD-00219 vẫn hiện vì là tình huống của đề, nên shop Tạp Hóa Cây Xoài chỉ có một đơn.

## Để máy chạy

```powershell
cd backend
..\.venv\Scripts\python.exe -X utf8 -m pytest -q        # toàn bộ test, dùng AI giả lập nên không tốn tiền
cd ..
.venv\Scripts\python.exe scripts\doi_soat_dataset.py    # 2.400 đơn của BTC và 50 đơn mẫu có đáp án
.venv\Scripts\python.exe scripts\kiem_thu.py            # 45 kịch bản tính tay
.venv\Scripts\python.exe scripts\do_tai.py              # đo tải ở máy
.venv\Scripts\python.exe scripts\so_sanh_model.py       # so sánh hai model, gọi AI thật, khoảng 0,25 USD một lần
```

Nếu `.env` ở máy có dòng `DATABASE_URL` thì xóa đi trước, để không ghi vào dữ liệu thật của web.

Kết quả lần chạy gần nhất: [test-report.md](../../data/test-report.md).

### Thêm kịch bản tính tay

1. Mở `data/scenarios/kich_ban_kiem_thu.csv` bằng Excel, thêm một dòng gồm dữ liệu đầu vào, kết quả đúng và phép tính tay. Ô để trống thì không kiểm. Khi lưu, chọn CSV UTF-8.
2. Cần dữ liệu mới thì thêm đơn vào `scripts/make_fixture.py` rồi chạy file đó.
3. Chạy lại `scripts/kiem_thu.py`. Có test cố tình sửa sai một đáp án để chắc rằng bộ so sánh bắt được lỗi.
