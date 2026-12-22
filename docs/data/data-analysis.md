# Phân tích dữ liệu

Full Moon Squad · Topic 2 · AI Merchant Revenue Assurance Agent. Chốt dữ liệu: 23:59:59 ngày 02/12/2026, giờ Việt Nam.

| File | Nội dung |
|---|---|
| [data-analysis.html](data-analysis.html) | Bản trình bày, có biểu đồ. Tải xuống rồi mở bằng trình duyệt |
| [data-analysis.xlsx](../../data/analysis/data-analysis.xlsx) | Bảng số theo kênh, đối tác, merchant, ngành và kết luận của từng đơn |
| [kiem_so_phan_tich.py](../../scripts/kiem_so_phan_tich.py) | Tính lại các số chính bằng rule engine |

**Cách đọc.** *Quan sát* là số tính từ dữ liệu. *Đề xuất* là diễn giải của đội. *Giả thuyết* là điều chưa kiểm chứng. Dữ liệu do BTC giả lập, có chủ ý nhiều lỗi hơn thực tế, nên không dùng làm bằng chứng về thị trường hay hành vi merchant (đề, mục 4). Nghiên cứu thị trường nằm riêng trong BRD.

## 1. Kết quả chính

| Chỉ số | Mọi kênh | Chỉ online (không POS) |
|---|---:|---:|
| Đơn | 2.400 | 1.229 |
| Ngoại lệ | 367 (15,3%) | 196 (15,9%) |
| Merchant đang thiếu | 55.150.719 ₫ | 38.267.413 ₫ |
| Merchant đang giữ thừa | 17.436.254 ₫ | 10.223.964 ₫ |
| Đang trong hạn, không phải ngoại lệ | 125.672.038 ₫ | 84.322.117 ₫ |
| Phần thiếu nằm ở bên thứ ba | 72,5% | 92,4% |

Trong 367 ngoại lệ, 203 đơn lệch tiền và 164 đơn (45%) chỉ lệch sổ. Bản demo hiển thị đơn online; các phần dưới tính trên mọi kênh.

## 2. Phương pháp

1. **Forecast.** Net hợp đồng và ngày trả dự kiến theo Appendix A. Phí xử lý = (số khách trả × (`percent_bps` + `payment_fee_bps`) + 5000) // 10000 + `fixed_fee_vnd`. Thẻ chọn loại có phí khớp với phí đã trừ thật.
2. **Evaluate.** Ghép payment, settlement, sao kê, COD, tiền mặt và sổ bằng mã tham chiếu, không dựa vào mô tả hay thứ tự dòng. Khi hai mã đơn mâu thuẫn, tin mã phía cổng.
3. **Quá hạn** khi ngày chốt muộn hơn ngày dự kiến cộng một ngày làm việc ân hạn.
4. **Mỗi đơn một mã** trong `root_causes.csv`. Số dương là merchant đang thiếu, số âm là đang giữ thừa.

**Kiểm chứng.** 50/50 đơn mẫu của BTC khớp cả các ô để trống (số tiền 41/41, ngày 42/42). Appendix A không quy định cách đếm số ngày trễ, nên tài liệu này ghi rõ mốc: ORD-00047 quá hạn 78 ngày sau ân hạn (15/09), tức 79 ngày sau hạn trả (14/09).

## 3. Năm insight

Câu hỏi mở đầu của chủ shop: *đã bán, đã giao, sao tiền chưa về đủ?*

### 1. Hai đơn cùng chưa có tiền, nhưng chỉ một đơn đáng lo

Chủ shop MCH-018 mở sổ và thấy hai đơn COD chưa có đồng nào về. ORD-02186 dự kiến 2/12 mới tới hạn, chỉ cần chờ. ORD-00047 đã hết ân hạn từ 15/9.

- **Quan sát từ dữ liệu:** Toàn bộ dữ liệu cũng vậy: 219 đơn (125,7 tr) vẫn đang trong hạn, còn tiền thiếu thật là 55,15 tr. Gộp hai loại làm một, con số lo lắng thành 180,8 tr, trong đó 69,5% là báo động giả.
- **Đề xuất:** Kiểm tra hạn trả và ân hạn trước khi báo động hoặc đi đòi.
- **Lưu ý:** ORD-02186, ORD-00047. Tỷ lệ phụ thuộc ngày chốt và dữ liệu giả lập.
- **Vấn đề trong BRD:** P03 · BR-06

*Bỏ báo động giả đi, 55,15 tr còn lại đang nằm ở đâu?*

### 2. Tiền không biến mất, nó đang nằm ở người khác

ORD-00047 đã giao, J&T đã thu tiền của khách, nhưng 418.460 đ chưa về shop sau 78 ngày hết ân hạn.

- **Quan sát từ dữ liệu:** COD chưa nộp 19,66 tr + provider giữ 10,56 tr + settlement trễ 9,74 tr = 39,96 tr, bằng 72,5% tiền thiếu. Cả 65 đơn trong nhóm đều quá hạn trên 14 ngày.
- **Đề xuất:** Cảnh báo ngay khi hết ân hạn và chuẩn bị hồ sơ đòi đúng bên, kèm bằng chứng.
- **Lưu ý:** Quá hạn chưa chắc là mất. 15 đơn provider giữ dùng lịch dự kiến nội bộ vì theo Appendix A chưa có ngày trả.
- **Vấn đề trong BRD:** P02

*Nhưng có những khoản đi theo chiều ngược lại: shop đang giữ tiền không phải của mình.*

### 3. Có lúc shop không mất tiền, mà khách mất

Ở MCH-011, khách của đơn ORD-00373 bị trừ 931.000 đ hai lần. Nhìn vào tài khoản, shop chỉ thấy tiền về nhiều hơn, nên rất dễ bỏ qua.

- **Quan sát từ dữ liệu:** Có 30 đơn như vậy: 15 thu trùng và 15 đơn hủy chưa hoàn tiền. Shop đang giữ thừa 17,44 tr và chưa đơn nào có bản ghi hoàn tiền.
- **Đề xuất:** Đưa tiền của khách lên đầu hàng đợi. AI chỉ đề xuất, người có thẩm quyền duyệt.
- **Lưu ý:** 17,44 tr là số net shop giữ thừa. Số hoàn cho khách tính theo số khách đã trả nên có thể lớn hơn.
- **Vấn đề trong BRD:** P01

*Vậy nên bắt đầu tìm từ nhóm shop nào?*

### 4. Điều đáng hỏi là shop bán qua kênh nào, không phải shop là ai

Dễ đoán rằng hộ kinh doanh gặp nhiều lỗi hơn doanh nghiệp. Dữ liệu không ủng hộ: tỷ lệ ngoại lệ là 15,8% và 15,0%, tiền thiếu là 3,46% và 3,53% GMV.

- **Quan sát từ dữ liệu:** Khác biệt nằm ở kênh. Đơn COD thiếu 17,1% GMV, đơn Web không COD chỉ 1,2%. COD không lỗi thường xuyên hơn (17,1% so với 18,9% số đơn), nhưng mỗi lần lỗi mất nhiều tiền hơn.
- **Đề xuất:** Chọn trọng tâm theo kênh và nguyên nhân, bắt đầu từ COD và tiền sàn giữ.
- **Lưu ý:** Mẫu nhỏ theo từng ô. Riêng ORD-01187 chiếm 4,17 trong 5,53 tr thiếu của hộ kinh doanh trên Shopee.
- **Vấn đề trong BRD:** Phân khúc, kênh (BRD 1.1)

*Biết chỗ cần tìm rồi, mỗi sáng nên mở đơn nào trước?*

### 5. Nơi nhiều ticket nhất không phải nơi mất nhiều tiền nhất

Nếu mở việc theo ticket, đội sẽ bận rộn mà vẫn bỏ sót tiền: 193/226 ticket (85%) nằm ở đơn không có ngoại lệ.

- **Quan sát từ dữ liệu:** Ngược lại, chỉ 16/203 đơn lệch tiền (7,9%) có ticket. Trong khi đó, 20 đơn lệch tiền lớn nhất đã chiếm 47,7% tổng tiền lệch; xử lý 20 đơn cũ nhất chỉ chạm tới 7,9%.
- **Đề xuất:** Xếp việc theo tiền của khách, số tiền và số ngày quá hạn, không theo số ticket.
- **Lưu ý:** Mọi ticket đều ở mức ưu tiên thấp và ghi số tiền yêu cầu bằng 0.
- **Vấn đề trong BRD:** P08

Từ câu hỏi “tiền đâu rồi?”, chủ shop cần ba câu trả lời: khoản nào chỉ cần chờ, khoản nào phải đòi và đòi ai, khoản nào phải trả lại khách.

## 4. Ba đơn bắt buộc

| Đơn | Kết luận | Số tiền | Việc nên làm |
|---|---|---|---|
| ORD-00047 · MCH-018 | `COD_NOT_REMITTED`, J&T đã thu nhưng chưa nộp, quá hạn 78 ngày sau ân hạn | Thiếu 418.460 ₫ | Đòi hãng kèm bằng chứng, `carrier_ops`, một người duyệt |
| ORD-00373 · MCH-011 | `DUPLICATE_CAPTURE`, khách bị trừ hai lần | Giữ thừa 922.807 ₫ net | Hoàn khách 931.000 ₫; phần điều chỉnh sổ cần hai người duyệt |
| ORD-02186 · MCH-018 | `IN_TRANSIT`, dự kiến 02/12, ân hạn đến 03/12 | Rủi ro 0, đang về 120.990 ₫ | Chờ, không đòi |

Tình huống thứ tư do đội chọn (ORD-00219 và ORD-00220) nằm trong [báo cáo kiểm thử](test-report.md).

## 5. Giả thuyết cần kiểm chứng

Đây là điều cần kiểm chứng, không phải kết luận. Dữ liệu giả lập không cho biết hành vi của merchant thật. Ngưỡng ủng hộ và bác bỏ là đề xuất, nhóm nên chốt trước khi phỏng vấn.

| ID | Từ insight | Giả thuyết | Dữ liệu đã nói gì | Cách kiểm | Ủng hộ khi | Bác bỏ khi | Trạng thái |
|---|---|---|---|---|---|---|---|
| H1 | I1 | Chủ shop và kế toán hiện chưa phân biệt được tiền đang về với tiền quá hạn. | Có 219 đơn dễ bị hiểu nhầm. Chưa biết người dùng có nhầm thật không. | Cho 8–10 merchant xem 10 đơn mẫu từ dữ liệu giả lập, hỏi đơn nào cần đòi. | Từ một nửa số người sai 3 đơn trở lên | Dưới 1/4 số người sai như vậy | Chưa kiểm |
| H2 | I2 | Tiền quá hạn lâu vì shop phát hiện muộn, không chỉ vì đối tác chậm trả. | 65/65 đơn quá hạn trên 14 ngày. Dữ liệu không ghi shop phát hiện lúc nào. | Hỏi ca trả chậm gần nhất: ngày tới hạn, ngày phát hiện, ngày đòi. | Từ một nửa số ca phát hiện muộn hơn 7 ngày | Đa số phát hiện trong 2 ngày | Chưa kiểm, ưu tiên 1 |
| H3 | I2 | Hồ sơ có sẵn bằng chứng giúp đòi tiền nhanh hơn cách làm hiện tại. | Không có dữ liệu kết quả đòi tiền. | Chạy thử 4 tuần: một nửa số ca dùng hồ sơ của app, một nửa làm như cũ. | Thời gian trung vị tới khi tiền về giảm từ 30% | Không khác biệt, hoặc đối tác không nhận hồ sơ | Chưa kiểm, ưu tiên 2 |
| H4 | I3 | Shop không biết mình đang giữ tiền của khách, và sẽ hoàn nếu được báo. | 30 đơn chưa có bản ghi hoàn tiền. Không rõ shop không biết hay chưa làm. | Hỏi lần thu trùng hoặc hủy đơn gần nhất: ai phát hiện, sau bao lâu. | Đa số ca do khách báo trước | Đa số ca shop tự phát hiện và đã hoàn | Chưa kiểm |
| H5 | I4 | Shop bán đa kênh có COD cần sản phẩm hơn shop không có COD, dù là hộ kinh doanh hay doanh nghiệp. | Đơn COD thiếu 17,1% GMV, Web không COD 1,2%. Hai loại hình gần như nhau. | Phỏng vấn 4 nhóm (có/không COD × hộ/doanh nghiệp), mỗi nhóm 3–4 shop; so số giờ đối soát và mức muốn dùng thử. | Nhóm có COD cao hơn rõ ở cả hai loại hình | Khác biệt đi theo loại hình, không theo COD | Có tín hiệu trong dữ liệu giả lập |
| H6 | I5 | Xếp việc theo số tiền giúp xử lý được nhiều tiền hơn với cùng số việc. | 20 đơn lớn nhất chiếm 47,7% tiền lệch; 20 đơn cũ nhất chiếm 7,9%. | Cho kế toán xử lý 20 đơn theo hai cách xếp; đo tiền xử lý được và thời gian. | Số tiền xử lý được gấp đôi trở lên với cùng thời gian | Đơn lớn tốn nhiều thời gian đến mức mất lợi thế | Đúng trên dữ liệu giả lập, chưa thử với người dùng |

## 6. Giả định và giới hạn

- **Ngày dự kiến nội bộ.** 15 đơn provider giữ và 18 đơn trả một phần không có ngày trả theo Appendix A. Tuổi nợ của nhóm này dùng lịch nội bộ. Bỏ nhóm này, 122/125 đơn quá hạn trên 14 ngày (36,20 tr).
- **Mỗi đơn một mã,** nên lỗi chồng nhau có thể bị bỏ sót. BTC không cung cấp nhãn nguyên nhân để đối chiếu.
- **Mẫu nhỏ.** ORD-01187 chiếm 4,17 trong 5,53 tr thiếu của hộ kinh doanh trên Shopee. Không kết luận thống kê theo từng ô.
- **Lý do trả chậm.** Dữ liệu chỉ ghi trạng thái `pending` và `RISK_REVIEW`, không ghi nguyên nhân từ phía hãng hay provider.
- **VPBank.** Không dùng phí trong hợp đồng giả lập cho dịch vụ VPBank.
- **Chủ góp vốn.** 4 khoản 80.000.000 ₫ ngày 15/09/2026 được tách khỏi doanh thu và ghi nhận là tín hiệu cần rà soát.

## 7. Kiểm lại số

```powershell
.venv\Scripts\python.exe scripts\kiem_so_phan_tich.py   # số chính trong báo cáo này
.venv\Scripts\python.exe scripts\doi_soat_dataset.py     # toàn bộ 2.400 đơn và 50 đơn mẫu
```
