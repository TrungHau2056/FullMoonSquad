# API đối tác và cách ghép vào dữ liệu đối soát

Tra cứu ngày 20/12/2026. Nhóm chưa có hợp đồng hay tài khoản với đối tác nào: mọi tin trong bản này do máy mình tự dựng, không gọi ra mạng.

## 1. Tài liệu đọc được tới đâu

| Đối tác | Dùng cho | Mức tin cậy | Nguồn |
|---|---|---|---|
| SePay (báo biến động số dư) | Sao kê ngân hàng | Đã đọc tài liệu chính thức | [webhook](https://developer.sepay.vn/en/sepay-webhooks/tich-hop-webhook), [chữ ký](https://developer.sepay.vn/en/sepay-webhooks/xac-thuc), [danh sách giao dịch](https://developer.sepay.vn/en/sepay-api/v2/giao-dich/danh-sach) |
| VNPAY | Kết quả thanh toán | Đã đọc tài liệu chính thức | [IPN](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html), [truy vấn, hoàn tiền](https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr&refund.html), [mã lỗi](https://sandbox.vnpayment.vn/apis/docs/bang-ma-loi/) |
| GHN | Vận đơn, COD | Đã đọc tài liệu chính thức | [webhook](https://developer.ghn.vn/en/docs/webhook/callback-order-status), [chi tiết đơn](https://developer.ghn.vn/en/docs/order/info) |
| Shopee | Phí và tiền thực nhận theo đơn | **Chưa xác minh.** Trang chính thức không đọc được, tên trường lấy từ SDK mã mở | [shopee-sdk](https://github.com/congminh1254/shopee-sdk), [go-shopee](https://pkg.go.dev/github.com/ultramcu/go-shopee) |
| MoMo | | **Chưa dựng.** Trang tài liệu lỗi chứng chỉ, không đọc được | |
| ZaloPay, OnePay, GrabFood, ShopeeFood, TikTok Shop, Lazada, GHTK, J&T | | Chưa dựng, vẫn đọc từ file | |

Nếu triển khai cùng VPBank thì phần sao kê lấy thẳng từ ngân hàng, SePay chỉ là mẫu định dạng. Chưa tìm thấy tài liệu API công khai của VPBank Việt Nam (trang `developer.vpbank.com` là VP Bank của Liechtenstein, không phải VPBank).

## 2. Cách kết nối

| | SePay | VNPAY | GHN | Shopee |
|---|---|---|---|---|
| Ai gọi ai | Họ gọi mình (POST) | Họ gọi mình (GET) | Họ gọi mình (POST) | Mình hỏi họ (GET) |
| Xác thực | HMAC-SHA256 trên `thời_điểm.nội_dung_gốc`, lệch tối đa 300 giây | HMAC-SHA512 trên tham số `vnp_` xếp theo tên | Không có chữ ký, chỉ có header bí mật tự đặt | HMAC-SHA256 cho từng lần hỏi |
| Mình phải trả | `{"success": true}`, HTTP 200 hoặc 201 | `{"RspCode","Message"}` | HTTP 2xx | |
| Khóa chống trùng | `id` | `vnp_TxnRef` + trạng thái | `OrderCode` + `Type` + `Time` | |
| Họ gửi lại khi | Lỗi kết nối; lỗi HTTP nếu bật tùy chọn | Mã 01, 04, 97, 99 hoặc quá hạn: tối đa 10 lần, cách 5 phút | 5xx, 408, 429, quá hạn | |

## 3. Ghép trường

### SePay → `bank_statement`

| SePay | Cột BTC | Đổi |
|---|---|---|
| `id` | `statement_line_id` | Số → `BNK-000000` |
| `accountNumber` | `account_no`, tìm ra `merchant_id` | Token hóa rồi mới so và lưu |
| `transferType` + `transferAmount` | `amount_vnd` | `out` thành số âm |
| `transactionDate` | `booking_date`, `value_date` | Lấy phần ngày, giờ Việt Nam |
| `accumulated` | `balance_after_vnd` | |
| `content` | `description` | Quét che dữ liệu cá nhân |
| `referenceCode` | `bank_ref`, `end_to_end_id` | Bắt đầu bằng `E2E` thì là mã lô quyết toán |
| Không có | `counterparty` | Vẫn lấy từ file |

Thiếu tên đối tác chuyển tiền thì khó phân biệt doanh thu với tiền chủ shop tự góp vào. Đây là dữ liệu ngân hàng có sẵn, nên kết nối trực tiếp với ngân hàng tốt hơn đi qua bên thứ ba.

### VNPAY → `payments`

| VNPAY | Cột BTC | Đổi |
|---|---|---|
| `vnp_TxnRef` | `payment_id` | Bỏ dấu gạch khi gửi |
| `vnp_TransactionNo` | `provider_txn_id` | |
| `vnp_Amount` | `amount_vnd` | **Chia 100** |
| `vnp_PayDate` | `completed_at` | `yyyyMMddHHmmss`, giờ Việt Nam |
| `vnp_ResponseCode` và `vnp_TransactionStatus` | `status` | Thành công chỉ khi cả hai là `00`; `07` là bị giữ |
| **Không có** | `fee_vnd`, `net_vnd` | Không thấy API phí hay quyết toán trong các trang đã đọc: vẫn lấy từ file |

### GHN → `cod_shipments`

| GHN | Cột BTC | Đổi |
|---|---|---|
| `OrderCode` | `tracking_no` | |
| `ClientOrderCode` | `order_id` | |
| `CODAmount`, `TotalFee` | `cod_amount_vnd`, `carrier_fee_vnd` | |
| `Time` khi `Status` là `picked`, `delivered` | `picked_at`, `delivered_at` | Giờ UTC → giờ Việt Nam |
| `CODTransferDate` khi `Type` là `cod` | `remitted_at`, `remittance_status` | |
| **Không có** | `expected_remit_date` | Tính theo hợp đồng và SLA |
| **Không có** | phiên chuyển COD gồm những đơn nào | Chỉ thấy một khoản gộp ở sao kê ngân hàng |

### Shopee → `settlement_lines` (chưa xác minh)

| Shopee (`order_income`) | `line_type` |
|---|---|
| `voucher_from_shopee` | `platform_subsidy` |
| `commission_fee` | `commission` |
| `seller_transaction_fee` | `payment_fee` |
| `withholding_vat_tax` + `withholding_pit_tax` | `withholding` |
| `actual_shipping_fee` − `buyer_paid_shipping_fee` − `shopee_shipping_rebate` | `shipping_fee` |
| `escrow_amount` trừ các dòng trên | `sale` (suy ngược) |
| Chưa rõ trường | `refund`, `penalty`, `adjustment`: vẫn lấy từ file |

## 4. Nguyên tắc xử lý

- **Chỉ tiền về tài khoản ngân hàng mới đổi trạng thái đề xuất.** GHN báo "đã chuyển COD" hay VNPAY báo "thành công" chỉ được ghi nhận.
- Nội dung chuyển khoản phải chứa đúng một mã đơn, mã thanh toán hoặc mã vận đơn của shop đó. Không có hoặc có hai mã thì để người xem.
- Gửi lại cùng một tin chỉ có tác dụng một lần, kể cả khi hai máy chủ nhận cùng lúc.
- Không lưu nội dung gốc của tin.

## 5. Chạy thử

Đặt `PARTNER_SIM=1` (mặc định tắt, trên Vercel luôn tắt), mở `/partners` hoặc nhóm "9. Đối tác (mô phỏng)" trong Swagger. Khóa ký được sinh ngẫu nhiên mỗi lần khởi động.

`DATA_SOURCE=partner-sim` cho dữ liệu BTC đi vòng qua bốn định dạng trên: 2.019 dòng sao kê, 171 thanh toán VNPAY, 56 vận đơn GHN, các dòng quyết toán theo đơn của Shopee. Mọi bảng sau khi nạp giống hệt khi đọc thẳng từ file.

Phép so này chứng minh phần đổi định dạng không làm sai số. Nó **không** chứng minh đối tác thật gửi đúng như tài liệu: muốn biết phải thử trên sandbox của họ.

## 6. Khi có kết nối thật

1. Giữ `app/partners/{sepay,vnpay,ghn,shopee}.py` và `services/partner_inbox.py`; bỏ `simulator.py`.
2. Đọc khóa từ kho bí mật, mỗi merchant một khóa hoặc một mã máy thu.
3. Thêm việc hỏi lại định kỳ cho tin bị lỡ: danh sách giao dịch của SePay, truy vấn giao dịch của VNPAY, chi tiết đơn của GHN.
4. Chỉ bật khi merchant đã đồng ý chia sẻ dữ liệu. Với ngân hàng, Thông tư 64/2024/TT-NHNN (hiệu lực 01/03/2025) quy định Open API, gồm nhóm API lấy sự đồng ý của khách hàng.
5. Cho tiền về làm đối soát chạy lại: hiện tiền về chỉ đóng đề xuất, kết quả rule của đơn giữ nguyên.
