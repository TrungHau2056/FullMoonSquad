# Báo cáo kiểm thử

Ngày chạy: 20/12/2026. Dữ liệu: bộ của BTC, chốt ngày 02/12/2026, 2.400 đơn, 40 shop.

## 1. Tóm tắt

| Phần | Kết quả |
|---|---|
| Test tự động trên Postgres 17 | 440/440 đạt |
| Quét giao diện tự động | 103 màn × 4 khổ (1280, 768, 390, 320 px) và 497 nút (1280, 390 px): không lỗi bố cục, không lỗi JavaScript, không lời gọi API hỏng |
| Đối soát 2.400 đơn | 1.813 khớp, 220 đang chờ, 367 lệch |
| 50 đơn mẫu của BTC | Số tiền 41/41, ngày tiền về 42/42 (các ô còn lại BTC để trống) |
| 45 kịch bản tính tay | 45/45 đạt |
| Bốn tình huống của đề | Đúng cả bốn, bảng bên dưới |
| 12 câu hỏi cho AI | Sonnet 5.5 đạt 12/12, Haiku 5.5 đạt 11/12 |
| Nâng cấp database từ bản cũ | 34 lên 45 bảng, việc đã làm và nhật ký còn nguyên |

## 2. Bốn tình huống của đề

| Đơn | Kết luận | Số tiền | Ngày |
|---|---|---|---|
| ORD-00047 | J&T chưa trả tiền COD | Thiếu 418.460 ₫ | Hạn 14/09/2026, ân hạn 15/09, trễ 79 ngày |
| ORD-02186 | Tiền đang về, chưa được đòi | 120.990 ₫, rủi ro 0 | Dự kiến 02/12/2026, ân hạn đến hết 03/12 |
| ORD-00373 | Khách bị trừ tiền hai lần | Hoàn khách 931.000 ₫, sửa sổ 922.807 ₫ | Tiền về 15/09/2026 |
| ORD-00219 | Gắn nhầm mã với ORD-00220 | Sửa liên kết 178.000 ₫, không thu thêm của khách | – |

Cả bốn đơn đều mở được trên web. Bản demo chỉ tính đơn sàn và đơn web; riêng ORD-00219 là đơn tại quầy nhưng vẫn hiện, ở shop Tạp Hóa Cây Xoài (MCH-015).

## 3. So sánh hai model

12 câu hỏi về bốn đơn trên, công nợ COD, phí MoMo và việc chuẩn bị đề xuất. Đáp án lấy từ rule, chấm tự động bằng `scripts/so_sanh_model.py`.

| Chỉ số | Haiku 5.5 | Sonnet 5.5 |
|---|---:|---:|
| Đúng ngay, trước bộ lọc | 11/12 | 11/12 |
| Đạt sau bộ lọc | 11/12 | 12/12 |
| Đã hiện nhưng thiếu ý so với đáp án | 1 | 0 |
| Token vào, token ra | 125.740 / 6.270 | 130.005 / 4.464 |
| Tiền mỗi câu đạt | 0,0011 USD | 0,0187 USD |
| Trễ giữa, p95 | 3,8 và 4,8 giây | 5,2 và 7,8 giây |

Câu thiếu ý của Haiku: giải thích được vì sao có hai lần thanh toán nhưng không nêu hai mã giao dịch.

**Cách hiểu:** Haiku rẻ hơn khoảng 17 lần và nhanh hơn. Mẫu chỉ có 12 câu, chênh nhau một câu, nên chưa đủ để nói model nào đúng hơn. Đội đang dùng Sonnet cho mọi phần.

Lần chạy đầu tìm ra hai lỗi của chính đội, đã sửa trước khi có bảng trên:

- Bộ lọc hiểu nhầm câu đúng "Chưa nên đòi GHTK" thành "đòi GHTK" rồi ẩn đi.
- AI chỉ được biết số người duyệt, nên không nói được ai duyệt trước.

## 4. Đo tải ở máy

Một tiến trình, Postgres trong Docker, không gọi AI, không có lỗi nào ở cả 15 lượt đo. Bảng số: [api-spec.md, mục 5.8](../tech/backend/api-spec.md#58-tốc-độ-đo-được). **Chưa đo tải trên web thật.**

Gọi thử lần lượt 6 lần trên web thật từ Việt Nam: Tổng quan 173 đến 438 ms, riêng lần đầu 1,6 giây.

## 5. Giới hạn của lần kiểm thử

- AI mới được đo trên 12 câu để tiết kiệm chi phí. 50 đơn mẫu đang kiểm bằng rule, chưa cho AI trả lời từng đơn.
- Nội dung AI viết mới chấm bằng máy. Kế toán chưa chấm: xem [câu hỏi cho kế toán](../product/cau-hoi-ke-toan.md).
- Kết nối tới đối tác đang mô phỏng nên chưa kiểm được với API thật.
- Dữ liệu là dữ liệu mô phỏng của BTC.

Cách chạy lại: [huong-dan-kiem-thu.md](../tech/backend/huong-dan-kiem-thu.md).
