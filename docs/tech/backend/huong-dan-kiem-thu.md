# Hướng dẫn kiểm thử

Có ba cách kiểm thử, xếp từ nhanh nhất tới kỹ nhất. Chọn cách nào cũng được; cả ba dùng chung một bảng đáp án.

Bảng đáp án là `data/scenarios/kich_ban_kiem_thu.csv` và mở được bằng Excel. Mỗi dòng là một kịch bản gồm:

- dữ liệu đầu vào, kể bằng lời;
- kết quả đúng (nguyên nhân, tình trạng, số tiền shop đáng lẽ nhận, ngày tiền phải về, số tiền lệch, số ngày trễ, số người phải duyệt);
- phép tính tay chứng minh kết quả đó, theo Phụ lục A của đề.

Có **45 kịch bản**, chia nhóm:

| Nhóm | Số kịch bản | Kiểm cái gì |
|---|---|---|
| Bắt buộc của đề | 8 | 4 tình huống ORD-00047, ORD-00373, ORD-02186, ORD-00219/00220, kèm số người duyệt |
| Tiền về đúng | 10 | COD, thẻ nội địa và quốc tế, VietQR, sàn có trợ giá, khấu trừ hộ kinh doanh, chuyển khoản có mã |
| Thiếu tiền | 4 | Phí thu cao hơn hợp đồng, sàn trả trễ, sàn giữ tiền, POS báo thành công nhưng không có tiền |
| Tiền của khách | 2 | Đơn hủy chưa hoàn; hoàn trên 1 triệu cần 2 người |
| Chỉ sai sổ sách | 2 | Sổ chưa ghi phí; chuyển khoản không có mã tham chiếu |
| Chưa về nhưng trong hạn | 3 | Tiền đang về, không được đòi |
| Chưa phát sinh tiền | 1 | COD chưa giao xong |
| Kịch bản bổ sung | 12 | Các ca sát biên, liệt kê ngay dưới bảng |
| Không phải doanh thu | 3 | Lãi tiền gửi, chủ tự nạp tiền, báo có chờ gắn đơn |

Các ca sát biên là chỗ dễ sai nhất:

- KB-32 và KB-33: thanh toán lúc 22:00 và lúc 21:59, cách nhau 1 phút, nên ngày tiền phải về lệch nhau 1 ngày.
- KB-35 và KB-36: hết ân hạn đúng ngày chốt thì chưa trễ; sớm hơn 1 ngày là đã trễ.
- KB-37: thời hạn vắt qua ngày lễ 02/09.
- KB-40: phí lẻ đúng 0,5 ₫ thì làm tròn lên.
- KB-34: thanh toán vào ngày cuối của biểu phí cũ, rơi đúng thứ Bảy.
- KB-31, KB-39, KB-42: có giảm giá, phí ship hai chiều, trợ giá sàn.
- KB-38: đơn hủy đã hoàn đủ thì không báo lỗi.

## Cách 1. Một lệnh, xem ✓ và ✗

Trên Windows, bấm đúp file `kiem-thu.cmd` ở thư mục gốc. Hoặc chạy lệnh:

```bash
.venv/Scripts/python scripts/kiem_thu.py
```

Màn hình in từng kịch bản, ví dụ:

```
Bắt buộc của đề
  ✓ KB-01  COD quá hạn chưa chuyển tiền  (ORD-00047)
  ✓ KB-02  Hồ sơ đòi tiền hãng cần 1 người duyệt  (ACT-ORD-00047-1)
...
Kết quả: 45/45 kịch bản khớp
Báo cáo: reports/bao-cao-kiem-thu.html
```

Kịch bản nào lệch thì có dấu ✗, kèm dòng `Shop đáng lẽ nhận: mong đợi 418.460 ₫, thực tế 418.461 ₫`. Báo cáo HTML mở bằng trình duyệt: kịch bản lệch tự mở sẵn, có cả phép tính tay để đối chiếu.

Muốn chạy mọi thứ, gồm 150 test backend và test giao diện tự bấm, thì thêm `--tat-ca` (khoảng 3 phút; cổng 8000 và 5173 phải trống):

```bash
.venv/Scripts/python scripts/kiem_thu.py --tat-ca
```

## Cách 2. Xem trên web

1. Chạy backend và frontend theo README, mục 1.
2. Đăng nhập bằng một người của merchant, ví dụ Anh Tú (kế toán MCH-018).
3. Mở **Kịch bản kiểm thử** trong menu. Số lớn ở đầu trang cho biết bao nhiêu kịch bản khớp; số chuyển đỏ nếu có kịch bản lệch.
4. Bấm vào một kịch bản để xem: dữ liệu đầu vào, từng ô kết quả (✓ là khớp; ô đỏ ghi "Đáp án" và "Hệ thống" khi lệch), và phép tính tay.
5. Bấm mã đơn ở cuối để mở trang đơn và tự đối chiếu với màn hình thật.

Mỗi người chỉ thấy kịch bản của merchant mình. Muốn xem hết thì đổi người dùng:

| Merchant | Người dùng | Số kịch bản |
|---|---|---|
| MCH-018 | Anh Tú | 21 |
| MCH-011 | Chị Mai | 14 |
| MCH-015 | Anh Bình | 10 |

## Cách 3. Tự bấm tay 5 việc chính

Khởi động lại backend trước khi làm, để trạng thái về như ban đầu.

| # | Làm gì | Phải thấy |
|---|---|---|
| 1 | Anh Tú mở ORD-00047, bấm **Lập đề xuất**, rồi thử **Duyệt** | Bị từ chối: người lập không được tự duyệt |
| 2 | Đổi sang Chị Lan (chủ shop), duyệt rồi **Gửi** | Trạng thái "Đã gửi bên ngoài"; nhật ký audit có đủ các bước |
| 3 | Chị Mai mở ORD-00373 | Tiền của khách 922.807 ₫, P0. Hoàn 931.000 ₫ cần 1 người; sửa sổ cần 2 người khác nhau |
| 4 | Anh Tú mở ORD-02186 | "Đang về, trong hạn", kiểm lại ngày 04/12/2026, không có nút đòi tiền |
| 5 | Anh Bình mở ORD-00220, bấm **Chạy Investigator** | Kết quả "Hợp lệ", đề xuất sửa liên kết chuyển sang chờ lập |

Trang **Thử các lớp bảo vệ** có nút **Chạy tất cả**. Phải ra 10/10 lượt bị chặn đúng: đọc dữ liệu merchant khác, agent tự duyệt, AI trả số sai, lọt số điện thoại, v.v.

## Thêm kịch bản mới

1. Mở `data/scenarios/kich_ban_kiem_thu.csv` bằng Excel, thêm 1 dòng. Ô nào để trống thì không kiểm. Khi lưu, chọn CSV UTF-8.
2. Nếu cần dữ liệu mới, thêm đơn vào `scripts/make_fixture.py` (có sẵn các hàm `card_settled`, `captured_only`, `cod`) rồi chạy `python scripts/make_fixture.py`.
3. Chạy lại `scripts/kiem_thu.py`. pytest cũng tự nhận dòng mới, vì `backend/tests/test_scenarios.py` đọc thẳng từ file CSV.

Bộ so sánh có test tự kiểm (`test_checker_catches_a_wrong_answer`): cố tình sửa sai một đáp án thì kịch bản phải trượt. Nhờ vậy, kết quả xanh không phải do bộ so sánh lúc nào cũng báo đúng.

## Khi có dataset thật của đề

Đặt `DATA_DIR` trỏ tới thư mục dataset rồi chạy `scripts/kiem_thu.py`. Bước "Đối chiếu với phân tích của đội" sẽ so số đơn theo từng mã nguyên nhân với `data/analysis/A2_3_RootCause.csv`. Trên fixture, bước này được bỏ qua và có ghi rõ lý do.

Các kịch bản đang có dùng mã đơn của fixture. Riêng ORD-00047, ORD-00373, ORD-02186, ORD-00219 và ORD-00220 có cùng mã và cùng số tiền với dataset thật.
