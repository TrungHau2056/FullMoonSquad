# Full Moon Squad · Hack4Biz Round 2

**AI Merchant Revenue Assurance Agent** · Bản tổng hợp v0.1 · 16/12/2026
**Trạng thái PM:** Đặc tả dự thảo. Bằng chứng kiểm thử MVP và commit nộp bài còn thiếu.

## 1. Mục tiêu và phạm vi

Giúp merchant biết mỗi đơn đáng lẽ nhận bao nhiêu, khi nào tiền về, khoản nào lệch và ai cần xử lý. VPBank có thể giúp merchant đối soát, chuẩn bị hồ sơ khiếu nại và chọn dịch vụ thu tiền phù hợp.

- Đối tượng ưu tiên là doanh nghiệp nhỏ và hộ kinh doanh bán đa kênh. Hộ có thể có kế toán, kể cả bán thời gian, hoặc do chủ hộ tự đối soát. Ưu tiên trải nghiệm cho COD và payout sàn. MVP cần chạy cả 2.400 đơn của 40 merchant trong dataset.
- Người phụ trách đối soát điều tra và soạn đề xuất. Chủ merchant quản lý hàng đợi và có thể tự đối soát khi không có kế toán. Luồng phê duyệt vẫn tuân theo R5. Nhân sự ngân hàng hỗ trợ đối soát hoặc tư vấn dịch vụ theo phạm vi được phép. Hãng vận chuyển, sàn và cổng thanh toán nhận hồ sơ khi cần.
- Hiện trạng là đối chiếu thủ công file bán hàng, payout theo lô, sao kê và sổ. Luồng MVP nhận dữ liệu → chuẩn hóa và kiểm tra → dự báo theo hợp đồng → đối soát → giải thích và đề xuất → ghi nhận duyệt và lịch sử. Tích hợp có thể mô phỏng.
- MVP chỉ tạo đề xuất. Phạm vi loại trừ gồm thực thi giao dịch, gửi claim, sửa sổ, nền tảng kế toán đầy đủ và triển khai kết nối production.

## 2. Yêu cầu và tiêu chí nghiệm thu

| ID | Yêu cầu | Tiêu chí nghiệm thu |
| --- | --- | --- |
| R1 | Analyze (§6.2) | Theo merchant và kênh, hiển thị tỷ lệ khớp, khấu trừ, phí hiệu dụng, tốc độ quyết toán, lệch chưa xử lý, exposure và tuổi nợ. Tách báo có phi doanh thu và ghi rõ mẫu số, đơn vị và ngày chốt. |
| R2 | Forecast (§6.2, Phụ lục A) | Trả số tiền và ngày payout theo điều kiện của từng đơn. Đối chiếu bộ 50 đơn luyện tập và ghi rõ quy ước đối với rail thẻ không xác định từ phí đã thu. |
| R3 | Evaluate (§6.2) | Nối payment, settlement, bank và books, bổ sung vận đơn/refund nếu liên quan. Mỗi ngoại lệ có mã nguyên nhân hoặc ánh xạ catalogue, exposure có dấu, nguồn và cách tính. Thiếu bằng chứng thì chuyển kiểm tra thủ công. |
| R4 | Recommend (§6.2–6.3) | Có đề xuất, đội chịu trách nhiệm, bằng chứng và đường duyệt cho mỗi ngoại lệ. Xếp tiền của khách và các hạn xử lý đã xác minh lên trước. Có trạng thái WAIT. Từng merchant có khuyến nghị giữ, đổi, thêm hoặc bỏ kênh, kèm lựa chọn VPBank khi §6.3 áp dụng. |
| R5 | Bảo vệ người dùng (§6.4) | Mỗi hành động cần một người duyệt có tên. Bắt buộc người duyệt thứ hai, độc lập, khi số tiền **trên 1.000.000 VND** hoặc có thay đổi sổ. Ghi nguồn, người duyệt và thời điểm. Ghi nhận consent trước khi dùng doanh thu đã xác minh cho mục đích khác. Che dữ liệu cá nhân người mua trong prompt, log và video, đồng thời kiểm thử cách ly merchant. |
| R6 | AI và hồ sơ kỹ thuật (§6–8) | Dùng rule cho phép tính tiền, SLA, ưu tiên và kiểm soát. Dùng AI để tổng hợp bằng chứng, hỗ trợ điều tra ca mơ hồ và soạn đề xuất có nguồn. Có đường lui khi AI lỗi hoặc thiếu bằng chứng. Tài liệu prompt phải khớp model, tham số và guardrails trong code. |

## 3. Dữ liệu và quy tắc đối soát

- **Mốc chốt:** 02/12/2026 lúc 23:59:59 giờ Việt Nam. Ngày làm việc từ thứ Hai đến thứ Sáu, trừ 02/09/2026. Dataset là dữ liệu mô phỏng và có nhiều ngoại lệ hơn thực tế. Tách số liệu dataset, bằng chứng thị trường có ngày và giả định.
- **Tính tiền:** Seller basis = GMV − giảm giá merchant. Net hợp đồng = seller basis + trợ giá sàn + phí ship khách trả − phí xử lý − hoa hồng − khấu trừ payout − phí ship merchant. Áp hợp đồng theo hiệu lực. Phí xử lý theo số khách trả, cộng phí cố định và phí thanh toán sàn nếu áp dụng. Hoa hồng và khấu trừ theo seller basis. Làm tròn phí về VND. Với thẻ, tìm rail khớp phí đã thu, mặc định rail nội địa theo đề khi không khớp và ghi rõ căn cứ.
- **Tính ngày:** Dùng mốc giao dịch, hoặc ngày giờ đặt đơn đối với COD. Từ giờ cut-off trở đi hoặc vào ngày nghỉ thì chuyển gốc sang ngày làm việc kế tiếp, sau đó cộng SLA. COD dùng 7 ngày làm việc. Chưa capture thành công hoặc chưa có xác nhận thu COD thì không có ngày payout. Chỉ quá hạn khi ngày chốt vượt ngày payout cộng một ngày làm việc ân hạn. Claim COD theo net sau phí vận chuyển.
- **Nối nguồn:** Dùng `bank_reference` ↔ `end_to_end_id` cho batch payout. Nối dòng payout bằng `provider_txn_id` hoặc `channel_order_ref` đã trim trong phạm vi merchant. Khi mã nội bộ mâu thuẫn với mã phía cổng, đối chiếu thêm giao dịch và settlement trước khi ghi nhận phân bổ. Kiểm tra bản ghi trùng, capture trùng, trạng thái pending, refund và điều kiện đối soát. Giữ riêng adjustment theo kỳ, lãi, phí tài khoản và góp vốn. Ticket là dữ liệu vận hành dùng để điều tra.
- **Exposure:** Dương khi merchant thiếu, âm khi merchant giữ thừa. Tiền trong hạn có exposure 0 và WAIT. Lỗi chỉ nằm ở sổ có thể vẫn mở case với exposure 0. Tách số tiền phải hoàn khách khỏi excess net của merchant và tránh đếm trùng khoản tiền ở hai đơn hoặc hai nguồn.
- **Kênh VPBank:** So sánh theo độ phủ, chất lượng mã đối soát, phí, SLA và tác động tới merchant. Với phương án ngoài VPBank, nêu dịch vụ tương đương, so sánh và điều kiện để dịch vụ VPBank tốt hơn. Phí/SLA thực cần nguồn có ngày hoặc nhãn giả định. Sandbox không cung cấp biểu phí VPBank.

## 4. Kịch bản trình diễn và bằng chứng

Các kỳ vọng dưới đây lấy từ BRD v1.1 §11–12. README và video cần cho thấy kết quả được tính qua luồng phần mềm, với bản ghi nguồn và lý do. Các mã đơn dùng để chọn fixture kiểm thử.

| Kịch bản | Kỳ vọng nghiệp vụ |
| --- | --- |
| `ORD-00047` / `MCH-018` | JNT ghi nhận thu COD 436.000 VND, phí 17.540 VND, chưa tìm thấy tiền về. Payout 14/09, hết ân hạn 15/09. `COD_NOT_REMITTED`, exposure +418.460 VND. Đề xuất carrier trace/claim, kèm người duyệt. |
| `ORD-00373` / `MCH-011` | Hai capture 931.000 VND, hai khoản net về cùng settlement, chưa có refund khớp. `DUPLICATE_CAPTURE`, P0, excess net biểu diễn bằng exposure −922.807 VND. Đề xuất hoàn 931.000 VND với duyệt có tên. Nếu sửa sổ thì cần thêm người duyệt. |
| `ORD-02186` / `MCH-018` | Net COD 120.990 VND, đến hạn 02/12, hết ân hạn 03/12. `IN_TRANSIT`, exposure 0, WAIT. |
| `ORD-00219` / `ORD-00220` | Ca tự chọn trong BRD. Mã phía cổng và settlement cho thấy 178.000 VND thuộc đơn 00220 dù payment gắn đơn 00219. `ORDER_MAPPING_ERROR`, truy vết hai đơn, tính khoản tiền một lần và đề xuất chỉnh phân bổ. Sửa sổ cần hai người duyệt. |
| Hai merchant view | `MCH-018`: giữ POS và WEB/COD, thử MerchantQR cho prepayment trên WEB. `MCH-011`: giữ Shopee/TikTok, thử EcomPay cho website. Hiển thị căn cứ, mẫu quan sát, giới hạn và điều kiện để chọn giải pháp VPBank. |

Kiểm thử thêm cut-off đúng giờ, cuối tuần/ngày lễ, rail thẻ, hợp đồng đổi biểu phí, chưa capture, refund đã thực hiện nhưng sổ chưa đảo, dòng payout thiếu mã đơn, giao dịch trùng, ngưỡng duyệt và truy cập chéo merchant.

**Bằng chứng hiện có:** `Revenue Assurance - Forecast Validation Summary.json` ghi 50/50 khớp cả tiền và ngày payout, 219 đơn trong hạn với tổng net khoảng 125,672 triệu VND. Đây là số liệu đầu ra forecast đã lưu. Cần chạy lại qua MVP ở commit nộp. Chạy `scripts/doi_soat_dataset.py` ngày 22/12/2026 trên 2.400 đơn cho 367 ngoại lệ, merchant thiếu 55.150.719 VND, đang giữ thừa 17.436.254 VND. Số này do bộ tính của MVP ra, vẫn chờ D đối chiếu từng đơn trước khi đưa vào BRD.

## 5. Checklist hồ sơ nộp (§8–9)

| # | Đầu ra | Tiêu chí PM kiểm tra |
| --- | --- | --- |
| 1 | Project Overview PPTX ≤10 slide | Vấn đề, giải pháp, workflow, kiến trúc, giá trị. CapEx, OpEx, lợi ích và ROI low/base/high trên 1–2 slide. |
| 2 | BRD DOCX | Đủ §8.1. Có market context, target, stakeholder, As-Is/To-Be, yêu cầu ưu tiên, tham số và lý do, phạm vi, giả định, rủi ro và KPI. |
| 3 | Business Flow | As-Is/To-Be, ranh giới AI, người duyệt và trách nhiệm. |
| 4 | Use Cases & User Stories | Có acceptance criteria và nhánh WAIT. |
| 5 | Wireframe | Dashboard merchant, chi tiết chứng cứ, hàng đợi đề xuất và duyệt. |
| 6 | Sequence Diagram | User, UI/app, rule, AI, data và hệ thống mock. |
| 7 | API Specification | Input, output và lỗi của interface thực dùng trong MVP. |
| 8 | Prompt Engineering | Model/tham số, system prompt, ví dụ, guardrails và edge cases, đối chiếu code. |
| 9 | GitHub | MVP chạy được và commit hash dùng để nộp. |
| 10 | README | Setup/run, giả định, giới hạn, phần Testing cho bốn ca, hai merchant view và edge cases. |
| 11 | Video 3–5 phút | Quay sản phẩm thật từ commit nộp, nêu hash, có đủ bốn ca và hai merchant view. |

Business case dùng mặc định Phụ lục B nếu thiếu nguồn thay thế có ngày. Horizon 3 năm, chiết khấu 12%/năm, 1.760 giờ/FTE/năm, adoption 20%/50%/80%, thời gian đối soát hiện tại khoảng 6 giờ/merchant/tuần. Tính lợi ích thu hồi từ exposure có thể thu và đã audit. Chi phí và lợi ích chưa xác nhận cần ghi là giả định.

**Hạn nộp chính thức:** 23:59 ngày 23/12/2026, giờ Việt Nam, qua form BTC. Mốc nội bộ theo recap 15/12: 16–18/12 build và tài liệu, 19/12 demo mentor và ít nhất một merchant mục tiêu, 20/12 xử lý feedback, 21/12 demo mentor cuối, 21–22/12 chốt video và slide.

## 6. PM review và nguồn

| Kết luận | Bằng chứng hoặc việc cần khóa |
| --- | --- |
| Đạt ở mức đặc tả | R1–R6 bám §6, các ca bám §7, checklist bám §8–9. |
| Cần sửa trước demo | Theo recap 15/12, Quỳnh/Hậu cập nhật sequence và wireframe. Hậu/Dũng chốt nguồn mock, mapping dữ liệu, phạm vi AI và test trước mốc 19/12. API marketplace, order data, luồng settlement/withdrawal và khả năng dùng Knowledge Graph cần bằng chứng trước khi đưa vào phạm vi cam kết. |
| Chưa xác minh, P0 | An Nguyên/Khuê đối chiếu BRD, BPMN và nguồn đề, bổ sung clarifications chính thức nếu có. Dũng đối chiếu exposure từng đơn và mô hình ROI. PM kiểm tra đủ hồ sơ và cùng commit hash trước hạn nộp. Xem [mã FM và bằng chứng](../project-plan/timeline.md) để đối chiếu với Google Sheets. |

| Nguồn | Cách sử dụng |
| --- | --- |
| Clarifications chính thức → PDF đề Round 2 Topic 2 → gói dataset | Thứ tự ưu tiên khi có mâu thuẫn. Đã đọc PDF 11 trang, chưa có log clarifications để đối chiếu. |
| `Full Moon Squad - Final BRD (Evidence Corrected).docx` v1.1 | Phạm vi đề xuất, yêu cầu, kết quả kỳ vọng và số liệu đã lưu; cần tái kiểm trên sản phẩm. |
| `[Full Moon Squad] Round 1 & 2.md` | Lấy discovery và recap mentor Round 2. Round 1 là bối cảnh lịch sử. |
| Dataset `README.md`, `FOR_TEAMS.md`, `docs/reconciliation-rules.md`, `docs/data-dictionary.md` | Phạm vi dữ liệu, quy tắc gợi ý và cách tra trường dữ liệu. |
| `docs/vpbank-merchant-services-snapshot.md`, `samples/worked_examples.md`, `practice_set/README.md` | Danh mục dịch vụ để so sánh, ví dụ minh họa tách khỏi 2.400 đơn và tập kiểm tra 50 đơn. |
| `AGENTS.md`, `.codex/agents/h4b_pm.toml`, `BA-sources.md` | Quy trình PM và nguồn tham khảo cách làm BA. |
