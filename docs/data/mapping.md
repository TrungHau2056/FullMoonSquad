# Dữ liệu nào dùng cho việc gì

Nguồn gốc là bộ dữ liệu của BTC ở `dataset/ai-merchant-revenue-assurance/`. Lớp chuyển đổi: `backend/app/adapters/official.py`.

## 1. File của BTC

| File | Dùng để |
|---|---|
| `sales_orders`, `order_lines` | Đơn hàng, kênh, giờ đặt, tiền hàng, trợ giá |
| `payments` | Khách trả bao nhiêu, cách trả, giờ trả. Từ đây tính ngày đối tác phải trả shop |
| `refunds` | Đã hoàn khách chưa |
| `cod_shipments` | Hãng giao nào, ngày giao, tiền thu hộ, phí |
| `settlements`, `settlement_lines` | Đối tác đã trả shop khoản nào, trừ phí bao nhiêu |
| `bank_statement`, `bank_accounts` | Tiền đã vào tài khoản chưa |
| `gl_journal`, `ar_subledger` | Sổ kế toán đã ghi gì |
| `cash_drawer_daily` | Kiểm quỹ tại quầy (bản demo không dùng) |
| `ops_tickets` | Ghi chú của nhân viên, chỉ Investigator được đọc |
| `merchant_provider_contracts`, `sla_policies` | Biểu phí và thời hạn trả tiền |
| `root_causes`, `chart_of_accounts` | Danh mục nguyên nhân, tài khoản kế toán |

## 2. Ghép chứng từ với đơn

| Từ | Sang | Bằng |
|---|---|---|
| Đơn | Thanh toán, vận đơn, hoàn tiền, bút toán | Mã đơn |
| Dòng đối tác trả | Đơn | Mã đơn của kênh, không có thì mã giao dịch phía đối tác |
| Đợt đối tác trả | Sao kê | Mã tham chiếu chuyển tiền |
| Mã đơn trên thanh toán khác mã phía cổng | – | Tin mã phía cổng, báo đơn bị gắn nhầm |

## 3. File shop tải lên

Cột tự ghép theo tên, sai thì người dùng chọn lại. Ngày nhận dạng `01/12/2026` và `2026-12-01`; tiền nhận `418.460`, `418,460` và `418460`.

| Nguồn | Dùng ngay để tính lại đơn |
|---|---|
| Sao kê ngân hàng | Có. Dòng tiền vào được nối với đơn qua mã đơn, mã vận đơn hoặc mã đối tác trong nội dung |
| Phần mềm bán hàng, hãng giao, cổng, sàn, sổ kế toán | Chưa. Chỉ kiểm, lưu và chặn trùng |

## 4. Trạng thái trên màn hình

| Trong hệ thống | Trên màn hình |
|---|---|
| `MATCHED` | Đã khớp |
| `WAIT` | Đang về |
| `OPEN`, `NEEDS_REVIEW`, `DATA_MISSING` | Cần xử lý |
