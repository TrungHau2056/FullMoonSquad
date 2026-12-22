# Full Moon Squad | AI Merchant Revenue Assurance Agent

**Bán được hàng rồi, liệu tiền đã về đủ chưa?**

Hack4Biz Round 2 · VPBank × Hack4Biz · Chủ đề 2

Một trợ lý AI giúp chủ shop và kế toán theo dõi dòng tiền từng đơn hàng, phát hiện chênh lệch, tìm nguyên nhân và đề xuất cách xử lý có người duyệt.

[**Trải nghiệm MVP →**](https://full-moon-squad-mvp.vercel.app) · [Bốn tình huống demo](#2-bốn-tình-huống-demo) · [Chạy dự án](#4-cài-đặt-và-chạy) · [Hồ sơ nộp bài](#8-hồ-sơ-nộp-bài)

| Thông tin demo | Chi tiết |
| --- | --- |
| Dữ liệu | 2.400 đơn hàng thuộc 40 merchant, do BTC cung cấp |
| Mốc đối soát | 02/12/2026, 23:59:59 (giờ Việt Nam) |
| Video demo (3–5 phút) | Chờ bổ sung liên kết |
| Commit nộp bài | Chờ chốt SHA của phiên bản nộp |

## 1. Câu chuyện bắt đầu từ một đơn hàng

Organic Góc Bếp bán hàng qua website và cửa hàng. Khi khách chọn trả tiền khi nhận hàng (COD), hãng vận chuyển thu hộ rồi chuyển tiền cho shop theo kỳ quyết toán.

Ngày 02/09/2026, shop có đơn ORD-00047 với tổng tiền khách trả là 436.000 ₫. Theo hợp đồng với J&T, sau khi trừ phí 17.540 ₫, shop dự kiến nhận 418.460 ₫ vào ngày 14/09. Nhưng đến ngày chốt dữ liệu 02/12, khoản tiền ấy vẫn chưa xuất hiện trên sao kê.

Để tìm ra vấn đề, kế toán phải lần theo đơn hàng, vận đơn, hợp đồng, báo cáo quyết toán và sao kê ngân hàng. Khi shop bán qua nhiều kênh, việc kiểm tra thủ công từng đơn trở nên khó khăn.

Full Moon Squad xây dựng một nơi để trả lời bốn câu hỏi cho từng đơn hàng.

- **Đáng lẽ shop nhận bao nhiêu và vào ngày nào?** Tính theo hợp đồng, phí và lịch quyết toán.
- **Tiền thực tế đã về chưa?** Đối chiếu dữ liệu thanh toán, quyết toán, ngân hàng và sổ sách.
- **Nếu có chênh lệch, nguyên nhân là gì?** Hiển thị số tiền, chứng từ và mức độ ưu tiên.
- **Ai cần làm gì tiếp theo?** Soạn phương án xử lý để người có thẩm quyền xem xét và duyệt.

![Tổng quan dòng tiền của Organic Góc Bếp](docs/product/deck-visuals/03_tong-quan.png)

*Ảnh giao diện minh họa từ bộ UI ngày 19/12.*

### Kết quả trên dữ liệu BTC

| Đã khớp | Đang chờ tiền về | Cần xử lý |
| :---: | :---: | :---: |
| **1.813 đơn** | **220 đơn** | **367 đơn** |
| Đối soát khớp | Còn trong hạn hoặc chưa xác nhận thu tiền | Có ngoại lệ cần kiểm tra |

Trong bộ dữ liệu mô phỏng này, merchant còn thiếu **55.150.719 ₫**, đang giữ thừa **17.436.254 ₫** và có **125.672.038 ₫** đang về. Kết quả tập luyện tập đạt **50/50 đơn** khớp số tiền thực nhận dự kiến và ngày quyết toán.

## 2. Bốn tình huống demo

Mỗi tình huống đặt người dùng trước một quyết định khác nhau, tùy vào dòng tiền, thời hạn và chứng từ.

| Tình huống | Agent phát hiện | Việc cần làm |
| --- | --- | --- |
| ORD-00047 · COD quá hạn | Shop thiếu **418.460 ₫** từ J&T, đã trễ 79 ngày | Soạn hồ sơ tra soát, một người duyệt |
| ORD-00373 · Khách bị thu tiền hai lần | Shop giữ thừa 922.807 ₫ sau phí, ưu tiên P0 | Đề xuất hoàn khách **931.000 ₫** (một người duyệt) và sửa sổ (hai người duyệt) |
| ORD-02186 · Tiền đang về | **120.990 ₫** còn trong hạn quyết toán | Chờ ngày kiểm tra tiếp theo, exposure bằng 0 |
| ORD-00220 · Gắn nhầm mã đơn | 178.000 ₫ đã về nhưng thanh toán gắn nhầm đơn | Điều tra chứng từ, đề xuất sửa liên kết với hai người duyệt |

![Chi tiết đơn COD quá hạn và đề xuất xử lý](docs/product/deck-visuals/06_don-jt.png)

*Ảnh giao diện minh họa ca ORD-00047.*

<details>
<summary>Xem chứng từ, cách tính và lập luận cho cả bốn ca</summary>

#### Tiền có rủi ro · ORD-00047 · MCH-018 (COD, J&T)

- **Bản ghi:** đơn `ORD-00047`, thanh toán `PAY-000045`, vận đơn `SHP-000003`, hợp đồng `CTR-0211`, bút toán `JNL-00047`. Không có dòng payout hay sao kê nào cho đơn này.
- **Cách tính:** tiền hàng 411.000 + ship khách trả 25.000 − phí 17.540 = **418.460 ₫** phải nhận. Đặt lúc 11:05 ngày 02/09/2026 (ngày lễ nên tính từ 03/09), cộng 7 ngày làm việc: dự kiến **14/09/2026**, hết ân hạn **15/09/2026**.
- **Kết luận:** trễ 79 ngày so với ngày payout dự kiến tại mốc chốt, hãng ghi đã thu COD nhưng tiền chưa về. Mã `COD_NOT_REMITTED`, exposure **+418.460 ₫**, ưu tiên P1.
- **Đề xuất:** `CLAIM_CARRIER` 418.460 ₫, đội `carrier_ops`, thư gửi J&T soạn sẵn, **một người duyệt** (dưới 1.000.000 ₫, không đụng sổ). Duyệt xong app không gửi gì, người làm ngoài app rồi ghi mã tham chiếu.
- **Vì sao đúng:** có capture COD do hãng xác nhận nên mới có ngày payout; đã qua ngày payout cộng ân hạn; không có dòng tiền nào trong lô payout hay sao kê. Đòi theo net sau phí vận chuyển đúng quy tắc đề.

#### Tiền của khách · ORD-00373 · MCH-011 (QR qua VNPAY)

- **Bản ghi:** đơn `ORD-00373`, hai thanh toán thành công `PAY-000368` và `PAY-000369`, giao dịch `TXN-000362`, `TXN-000363`, dòng quyết toán `STL-00203-001` đến `-004`, lô `STL-00203`, sao kê `BNK-000512`, hợp đồng `CTR-0121`. Bảng refund không có khoản nào khớp.
- **Cách tính:** phải nhận 916.000 + 15.000 − 8.193 = **922.807 ₫**. Đã nhận 2 × (931.000 − 8.193) = **1.845.614 ₫**. Dự kiến về 15/09/2026.
- **Kết luận:** thu trùng, merchant đang giữ thừa **922.807 ₫** thuộc về khách. Mã `DUPLICATE_CAPTURE`, exposure **−922.807 ₫**, ưu tiên **P0** (đứng đầu hàng đợi).
- **Đề xuất:** (1) `REFUND` **931.000 ₫** cho khách, đội `payment_ops`, một người duyệt (dưới 1.000.000 ₫ nên không cần người thứ hai). (2) `LEDGER_FIX` 922.807 ₫, đội `merchant_finance`, **hai người duyệt khác nhau** vì sửa sổ. Số hoàn là số khách đã trả (931.000), khác số merchant giữ thừa ròng (922.807, sau phí cổng); hệ thống tách hai số này để không đếm trùng.
- **Vì sao đúng:** hai capture thành công cùng một đơn, hai khoản net cùng về một lô, không có refund. Đây là vấn đề bảo vệ người tiêu dùng nên làm trước mọi ca khác.

#### Không mất, không đòi · ORD-02186 · MCH-018 (COD, GHTK)

- **Bản ghi:** đơn `ORD-02186`, thanh toán `PAY-002183`, vận đơn `SHP-000136` (đang pending), hợp đồng `CTR-0210`.
- **Cách tính:** 119.000 + 15.000 − 13.010 = **120.990 ₫**. Đặt lúc 18:58 ngày 21/11/2026, đếm từ 23/11, cộng 7 ngày làm việc: dự kiến **02/12/2026**, ân hạn đến **03/12/2026**.
- **Kết luận:** `IN_TRANSIT`, trạng thái `WAIT`, exposure **0 ₫**, tiền đang về 120.990 ₫. Không phải ngoại lệ.
- **Đề xuất:** không làm gì. Merchant **không** gửi claim, không hoàn tiền, không sửa sổ. Nếu đến 04/12/2026 tiền chưa về thì hệ thống kiểm lại. API soạn đề xuất cho ca này trả `409 no_action_needed`.
- **Vì sao đúng:** mốc chốt 02/12 chưa vượt ngày payout cộng một ngày làm việc ân hạn, nên theo Phụ lục A chưa quá hạn. Coi là mất sẽ vi phạm tiêu chí "không trình bày tiền đang về như tiền mất".

#### Ca đội chọn: mã đơn mâu thuẫn, hộ kinh doanh · ORD-00220 · MCH-015

- **Bản ghi:** `PAY-000216` ghi đơn `ORD-00219`, nhưng mã tham chiếu cổng `POS00000174` thuộc `ORD-00220`. `TXN-000214` nối `STL-00133-001`, lô `STL-00133`, sao kê `BNK-000715`, hợp đồng `CTR-0168`.
- **Cách tính:** 178.000 ₫ phải nhận, 178.000 ₫ đã về, dự kiến 10/09/2026.
- **Kết luận:** `ORDER_MAPPING_ERROR`, exposure **0 ₫**. Tiền không thiếu, chỉ gắn nhầm đơn. Khoản 178.000 ₫ được tính **một lần** cho `ORD-00220`, không tính lại vào `ORD-00219`.
- **AI (Investigator)** so ba giả thuyết: gắn nhầm đơn (ủng hộ 3, phản bác 0), chuyển khoản không khớp (0, 1), thanh toán giả (1, 1). Kết luận độ tin cậy cao, đề xuất gắn lại `PAY-000216` từ `ORD-00219` sang `ORD-00220`, và rà `ORD-00219` trước khi ghi nhận thiếu tiền.
- **Đề xuất:** `LINK_CORRECTION` 178.000 ₫, đội `payment_ops`, **hai người duyệt** vì đổi liên kết trong sổ. Chủ hộ không có kế toán vẫn cần người duyệt độc lập thứ hai.
- **Vì sao đúng:** quyết định dựa trên mã phía cổng và dòng quyết toán chứ không dựa vào mô tả hay thứ tự dòng.

</details>

### Từ đối soát từng đơn đến quyết định kinh doanh

Chủ shop có thể xem hiệu quả từng kênh bán, chi phí thực tế, tốc độ tiền về và các khoản cần xử lý. Organic Góc Bếp có thể cân nhắc QR động trả trước cho đơn web. Denim Dust Studio cần ưu tiên kiểm soát thu trùng và hoàn tiền.

<details>
<summary>Xem số liệu và khuyến nghị cụ thể cho hai merchant</summary>

Mở giao diện, đăng nhập `u-018-owner` hoặc `u-011-owner`, vào **Tổng quan → Khuyến nghị kênh**. Hoặc `POST /api/v1/channels/recommend`.

| Merchant | Trạng thái đơn | Tiền | Khuyến nghị kênh |
| --- | --- | --- | --- |
| **MCH-018** Organic Góc Bếp (POS và web, 59 đơn) | 45 khớp, 6 đang về, 8 cần xử lý | Thiếu 1.853.890 ₫, đang về 1.511.869 ₫ | **POS: giữ.** Phương án VPBank gần nhất **SmartPOS**, chỉ đổi nếu phí thấp hơn và báo cáo có đủ mã đơn. **Web COD: giữ**, claim các đơn quá hạn, không đổi hãng vì mỗi hãng dưới 30 đơn (chưa đủ mẫu). **Thêm QR động trả trước** có mã đơn duy nhất, phương án VPBank **MerchantQR**, hợp khi mỗi đơn có QR riêng và tổng phí không cao hơn hiện tại. |
| **MCH-011** Denim Dust Studio (web, Shopee, TikTok Shop, 59 đơn) | 46 khớp, 5 đang về, 8 cần xử lý | Thiếu 1.838.585 ₫, đang về 3.614.346 ₫, đang giữ thừa 1.720.047 ₫ tiền của khách: 922.807 ₫ ở ca ORD-00373 (thu trùng) và 797.240 ₫ ở ORD-00700 (đơn hủy chưa hoàn) | **Shopee, TikTok: giữ**, theo dõi ngoại lệ (`PAYOUT_NETTING`, `CANCEL_NOT_REFUNDED`, `COMMISSION_NOT_ACCRUED`). **Web: thêm chặn thu trùng và theo dõi capture/refund** (có tiền khách P0), phương án VPBank **EcomPay**, cần chạy thử so sánh phí, thời gian tiền về, tra soát và hoàn tiền trước khi đổi. |

Mọi phí và thời gian tiền về của VPBank trong khuyến nghị ghi là **giả định** (`vpbank_fee_note`), kèm nguồn công khai có ngày.

</details>

## 3. Hệ thống hoạt động như thế nào?

Dữ liệu từ đơn hàng đi qua các bước đối soát trước khi AI giải thích và đưa ra phương án xử lý.

![Luồng sản phẩm từ kết nối đến đối soát và theo dõi](docs/product/deck-visuals/00_product-flow.png)

### Bốn năng lực của MVP

Luồng chạy trên **mọi đơn** của 40 merchant (2.400 đơn), theo bốn năng lực của đề §6.2:

| Năng lực | MVP làm | Code chính |
| --- | --- | --- |
| **Analyze** | Theo merchant và kênh: tỷ lệ khớp, khấu trừ, phí hiệu dụng, tốc độ quyết toán, khoản chưa xử lý, exposure, tuổi nợ. Tách báo có phi doanh thu (lãi, phí tài khoản, góp vốn). | `rules/metrics.py`, `rules/classifiers.py` |
| **Forecast** | Mỗi đơn: net hợp đồng và ngày payout dự kiến theo hợp đồng có hiệu lực, lịch làm việc, cut-off, SLA (Phụ lục A). | `rules/fees.py`, `rules/calendar.py`, `rules/money.py` |
| **Evaluate** | So dự kiến với thực tế qua payment, settlement, bank, sổ; quyết định ngoại lệ; gán mã nguyên nhân thuộc `root_causes.csv`; tính exposure có dấu và có nguồn. Tiền còn trong hạn là `WAIT`, không bao giờ là mất. | `rules/evaluate.py`, `rules/context.py` |
| **Recommend** | Mỗi ngoại lệ: hành động tương xứng, đội chịu trách nhiệm, đường duyệt, chứng cứ; tiền của khách xếp đầu (P0). Mỗi merchant: giữ, đổi, thêm hoặc bỏ kênh, kèm phương án VPBank gần nhất (đề §6.3). | `rules/routing.py`, `rules/channels.py`, `agents/` |

### Vai trò của rule và AI

Rule tính mọi số tiền, ngày, mức ưu tiên và kiểm soát. AI (hai agent: Investigator và Advisor) điều tra ca có chứng cứ mâu thuẫn và soạn đề xuất có nguồn. Mọi chữ AI viết đều qua validator 8 lớp (số tiền và ngày phải khớp rule, mã nguyên nhân thuộc danh mục, bản ghi thuộc đúng merchant, không lộ dữ liệu cá nhân, không khẳng định đã thực thi). Trượt thì thử lại một lần, vẫn trượt thì chặn output và chỉ hiện kết quả rule. Xem [prompt-engineering.md](docs/tech/backend/prompt-engineering.md).

### Bảo vệ người dùng (đề §6.4)

- Agent chỉ tạo đề xuất `PROPOSED`. Việc làm thật diễn ra ngoài app, người dùng ghi lại mã tham chiếu.
- Mỗi hành động cần một người duyệt có tên. Cần người duyệt thứ hai, khác người thứ nhất và khác người lập, khi số tiền **trên 1.000.000 ₫** hoặc có thay đổi sổ.
- Nhật ký chỉ ghi thêm, nối bằng chuỗi băm, gắn từng phát hiện và hành động với bản ghi nguồn và người duyệt (`GET /audit`, `GET /audit/verify`, trang `/trace`).
- Consent ghi lại mục đích, phạm vi, thời hạn và người đồng ý. Thiếu consent thì `GET /financing/verified-revenue` trả `409 consent_missing`.
- Dữ liệu cá nhân người mua được token hóa khi nạp, trước khi vào log, prompt hay màn hình. Mỗi merchant chỉ thấy dữ liệu của mình; truy cập chéo bị chặn và ghi nhật ký.

Xem thêm [kiến trúc hệ thống](docs/tech/backend/architecture.md), [sơ đồ kiến trúc](docs/tech/backend/kien-truc.html) và [cấu trúc dữ liệu](docs/data/schema.md).

## 4. Cài đặt và chạy

Cần Python 3.11 trở lên (đã chạy thử trên 3.13) và PowerShell. Chạy từ thư mục gốc.

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

**Chạy ứng dụng trên dataset của BTC** (cách dùng để chấm):

```powershell
$env:DATA_SOURCE="official"; $env:DATA_DIR="$PWD\dataset\ai-merchant-revenue-assurance"
cd backend; ..\.venv\Scripts\python.exe -m uvicorn app.api.main:app --port 8000
```

Mở `http://127.0.0.1:8000/` để vào giao diện, `http://127.0.0.1:8000/api/v1/docs` cho Swagger. Server nạp 2.400 đơn trong vài giây. Không đặt hai biến trên thì app chạy trên bộ dữ liệu tự dựng `data/fixture/`, dùng cho test.

**Tài khoản demo** (đăng nhập bằng thanh Bản demo trên giao diện, hoặc `POST /api/v1/auth/login`):

| Mã | Vai trò | Merchant |
| --- | --- | --- |
| `u-018-owner`, `u-018-acct`, `u-018-appr2` | Chủ shop, kế toán, người duyệt thứ hai | MCH-018 Organic Góc Bếp |
| `u-011-owner`, `u-011-acct` | Chủ shop, kế toán | MCH-011 Denim Dust Studio |
| `u-015-owner`, `u-015-acct` | Chủ shop (hộ kinh doanh), kế toán | MCH-015 |
| `u-rm` | Cán bộ VPBank: doanh thu và tình trạng shop, bảng việc tư vấn. Chỉ xem số tổng hợp của shop đã đồng ý; 12 shop được đồng ý mẫu để demo danh sách | Tất cả |

**AI.** Mặc định dùng AI giả lập tất định, không cần khóa, kết quả lặp lại được. Để dùng Claude thật: chép `.env.example` thành `.env`, điền `ANTHROPIC_API_KEY`, đặt `LLM_PROVIDER=anthropic` (model mặc định `claude-sonnet-5-5`). Tùy chọn `LLM_PROVIDER=claude-cli` dùng lệnh `claude -p`. File `.env` không lên git.

**Kiểm thử và tái hiện bốn tình huống:**

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest -q      # 429 passed, 11 skipped (phần Postgres cần TEST_DATABASE_URL)
cd ..
.venv\Scripts\python.exe scripts\doi_soat_dataset.py       # số liệu 2.400 đơn, tập luyện tập 50 đơn, bốn ca
.venv\Scripts\python.exe scripts\chay_4_ca.py --ai mock --data official   # bốn tình huống đầy đủ, ghi reports\bon-ca-demo-dataset.md
```

`chay_4_ca.py` còn nhận `--ai anthropic` (Claude API) và `--ai claude-cli`. Bấm đúp `kiem-thu.cmd` để chạy 45 kịch bản và mở báo cáo HTML trong `reports/`. Thư mục `reports/` do script tạo, không nằm trong git.

## 5. Kiểm thử và bằng chứng

Mọi kết quả dưới đây sinh ra từ luồng phần mềm trên dataset BTC với `scripts/chay_4_ca.py --ai mock --data official` và có test tự động tương ứng. Không có đáp án nào được gõ cứng theo mã đơn: rule chỉ đọc bản ghi đối soát.

<details>
<summary>Xem các edge case, kiểm soát và test tương ứng</summary>

| Nhóm | Kiểm tra | Test |
| --- | --- | --- |
| Hợp đồng và ngày | Hợp đồng theo ngày hiệu lực, không có hợp đồng thì báo lỗi, rail thẻ theo phí đã trừ hoặc nội địa, phí sàn `payment_fee_bps`, làm tròn VND, mốc cut-off, cuối tuần, 02/09 | `test_rules_edge.py` |
| Không có tiền thì không có ngày | Chưa capture hoặc COD chưa được hãng thu xác nhận thì không có ngày payout | `test_rules_edge.py::test_no_payout_date_flagged` |
| Tiền đang về không phải mất | Đơn trong hạn luôn là `WAIT`, exposure 0 | `test_in_transit_never_counted_as_loss`, `test_demo_ord_02186_in_transit` |
| Tiền khách không bị che | Thu thừa không bị báo "đã khớp", không bị che sau lỗi gắn đơn | `test_received_more_than_contract_is_not_reported_as_matched`, `test_customer_money_not_hidden_behind_mapping_error` |
| Dữ liệu bẩn | Mã tham chiếu rỗng không bao giờ khớp, mã mơ hồ đưa đi kiểm tra tay, dòng nguồn trùng bị bỏ và báo, thiếu file nguồn có mã lỗi | `test_rules_edge.py` |
| Tập luyện tập của BTC | 50/50 đơn khớp net hợp đồng và ngày payout | `test_official_dataset.py::test_practice_set_50_of_50` |
| Ngưỡng duyệt | Một người khi từ 1.000.000 ₫ trở xuống, hai người khi trên ngưỡng hoặc đổi sổ; người duyệt thứ hai phải khác người thứ nhất | `test_action_lifecycle.py`, `test_guardrails_unit.py::test_second_level_needs_a_third_person`, `test_shop.py` (ngưỡng `single_approver_limit_vnd` = 1.000.000) |
| AI sai | AI trả sai số tiền, bản ghi của merchant khác, lộ dữ liệu cá nhân, mã nguyên nhân ngoài danh mục hoặc khẳng định đã thực thi đều bị validator chặn sau hai lần gọi, người dùng chỉ thấy kết quả rule (kể cả mẹo Unicode) | `test_security.py::test_validator_blocks_bad_outputs`, `test_guardrails_unit.py::test_executed_claims_are_caught`, `test_executed_claim_survives_unicode_tricks`, phần cuối của `reports/bon-ca-demo-dataset.md` |
| AI ngừng hoạt động | Số tiền và hạn trả của rule vẫn hiện, bản soạn AI báo `503 ai_draft_unavailable` | Thử tay: thanh Bản demo → Giả lập AI lỗi ([hướng dẫn](docs/tech/backend/huong-dan-kiem-thu.md), mục C13) |
| Consent | Chưa đồng ý thì không dùng doanh thu cho tài trợ vốn hoặc cho RM xem; hết hạn và thu hồi có hiệu lực ngay | `test_security.py::test_consent_required_for_financing_and_rm`, `test_guardrails_unit.py::test_consent_expiry_revoke_and_isolation` |
| Dữ liệu cá nhân | Token hóa khi nạp, không có PII thô trong kho dữ liệu hay finding; gateway chặn PII và gói dữ liệu merchant khác | `test_security.py::test_pii_tokenized_at_ingest`, `test_official_dataset.py::test_no_raw_pii_in_store_or_findings`, `test_guardrails_unit.py::test_gateway_blocks_cross_merchant_pack_and_pii` |
| Cách ly merchant | Merchant này đọc dữ liệu merchant khác bị chặn và ghi nhật ký | `test_security.py::test_cross_merchant_blocked_and_audited` |
| Nhật ký | Chuỗi băm phát hiện sửa dòng nhật ký | `test_security.py::test_audit_chain_detects_tamper` |
| Đồng thời | Hai người duyệt cùng lúc chỉ một người thắng, hai bản nháp cùng lúc tạo một hành động, không hoàn quá số khách đã trả | `test_concurrency.py` |

Kết quả kiểm thử đã ghi nhận. `pytest` (429 test đạt, 11 bỏ qua do cần Postgres hoặc dataset ngoài), `kiem-thu.cmd` (45 kịch bản tính tay trong `data/scenarios/`), và bộ kiểm thử giao diện bên dưới.

**Kiểm thử giao diện (prototype HTML trong `docs/`)** dùng Node.js, Edge và Playwright Core:

```powershell
npm.cmd install --prefix "$env:TEMP/h4b-test" playwright-core@1.66.0
$env:NODE_PATH="$env:TEMP/h4b-test/node_modules"
node tests/prototype.cjs
```

</details>

<details>
<summary>Xem thống kê chi tiết và mốc dữ liệu</summary>

| | Số đơn |
| --- | ---: |
| Khớp (`MATCHED`) | 1.813 |
| Chờ (`WAIT`): 219 `IN_TRANSIT` và `ORD-02400` chưa được hãng thu COD | 220 |
| Ngoại lệ (`OPEN`) | 367 |
| Tập luyện tập khớp net và ngày payout | 50/50 |

Toàn dataset: cửa hàng đang thiếu 55.150.719 ₫, đang giữ thừa 17.436.254 ₫, tiền đang về 125.672.038 ₫ (không tính là ngoại lệ). 367 ngoại lệ phân bổ trên 20 mã nguyên nhân của `root_causes.csv`; bảng đầy đủ in bởi `doi_soat_dataset.py`.

</details>

## 6. Giả định và giới hạn

<details>
<summary>Các giả định nghiệp vụ và dữ liệu</summary>

1. **Quy tắc binding** là hợp đồng trong `merchant_provider_contracts.csv`, lịch sandbox và Phụ lục A của đề. Mốc chốt 02/12/2026 23:59:59, ngày làm việc từ thứ Hai đến thứ Sáu trừ 02/09/2026. Quá hạn khi ngày chốt vượt ngày payout dự kiến cộng một ngày làm việc ân hạn.
2. **Rail thẻ:** dùng rail có phí khớp với phí thực tế đã trừ (dòng payout hoặc bản ghi thanh toán), không có thì dùng rail nội địa theo đề.
3. **Exposure có dấu:** dương là merchant đang thiếu, âm là merchant đang giữ thừa (tiền của khách). Tiền trong hạn có exposure 0 và trạng thái `WAIT`. COD đòi theo net sau phí vận chuyển.
4. **Nối chứng từ** theo bằng chứng đối soát, không theo nội dung mô tả: `bank_reference` với `end_to_end_id` cho lô payout; dòng payout với đơn bằng `channel_order_ref` đã bỏ khoảng trắng, không có thì `provider_txn_id`. Khi mã nội bộ mâu thuẫn mã phía cổng, tin mã phía cổng và đưa sang điều tra. Dòng `adjustment` không có mã đơn là chi phí kỳ, chỉ ghi ở cấp lô.
5. **Phí và SLA của VPBank không có trong gói dữ liệu**, nên luôn ghi là *giả định* và không bao giờ lấy lại phí sandbox. Danh mục dịch vụ lấy từ `vpbank-merchant-services-snapshot.md`, nguồn công khai kèm ngày kiểm tra nằm trong `rules/channels.py`.
6. **Chỉ đổi kênh khi đủ mẫu:** kênh dưới 30 đơn chỉ được "giữ và theo dõi", không bị khuyến nghị đổi, dù tỷ lệ lệch cao.
7. **Tích hợp được mô phỏng** (đề cho phép): cổng thanh toán, sàn, hãng vận chuyển và ngân hàng đọc từ file CSV, kèm webhook mô phỏng HMAC cho SePay, VNPAY, GHN (`PARTNER_SIM=1`, chỉ chạy ở máy).
8. **Tiền mặt và chống rửa tiền:** tiền mặt được đối soát qua chênh lệch quỹ (`CASH_DRAWER_SHORT`). Khoản chủ tự nạp được ghi nhận là tín hiệu AML, không tính doanh thu. MVP không phát hiện nạp tiền mặt chia nhỏ, đó là việc giám sát của ngân hàng.

</details>

### Giới hạn của MVP

- **Phí và thời gian tiền về của VPBank là giả định**, cần đối chiếu biểu phí chính thức trước khi dùng để ra quyết định. Với merchant chỉ bán trên sàn (MCH-011: Shopee, TikTok Shop) hệ thống không đưa phương án VPBank cho hai kênh sàn vì VPBank không có dịch vụ tương đương trong snapshot; phương án VPBank áp dụng cho từng cách thu tiền trên web: EcomPay cho thẻ, ví và cổng QR; MerchantQR cho VietQR, chuyển khoản và COD.
- **Không thực thi giao dịch:** không hoàn tiền, không gửi claim, không ghi sổ, không trả lời chargeback. Mọi hành động dừng ở `PROPOSED` hoặc `APPROVED`.
- **Hạn khiếu nại đã xác minh chưa có trong dữ liệu**, nên thứ tự ưu tiên dùng loại sự việc, số tiền và tuổi khoản, không dùng hạn khiếu nại.
- **Vay vốn dựa trên doanh thu đã xác minh** chỉ có điểm ghi nhận consent và API `verified-revenue`, chưa có luồng cho vay (đề xếp vào roadmap).
- **Chatbot hỏi đáp** bị giới hạn số lượt mỗi ngày (`CHAT_DAILY_LIMIT`) và chỉ đọc nhóm dữ liệu được phép (`CHAT_DATA`).
- Dữ liệu mô phỏng có nhiều ngoại lệ hơn thực tế và **không chứng minh quy mô thị trường**. Các con số tổng hợp bên dưới chỉ mô tả bộ dataset này.
- Trên Vercel, SQLite và vault nằm ở `/tmp`, mất khi instance khởi động lại. Chạy nghiêm túc cần `DATABASE_URL` (Postgres).

## 7. Hướng phát triển

MVP đặt nền tảng cho việc theo dõi dòng tiền theo từng đơn. Các giai đoạn tiếp theo gồm kết nối API thực tế, báo cáo phục vụ thuế, đối soát gần thời gian thực và sử dụng doanh thu đã xác minh để hỗ trợ ngân hàng xét hạn mức khi merchant đồng ý.

Xem [Roadmap](docs/product/Roadmap.md) để biết phạm vi và điều kiện của từng giai đoạn.

## 8. Hồ sơ nộp bài

| # | Hồ sơ | Ở đâu |
| --- | --- | --- |
| 1 | Project Overview (.pptx, ≤ 10 slide) | Nộp qua form |
| 2 | BRD (.docx) | [spec/brd/](spec/brd/revenue-assurance-brd-external.docx), nộp qua form |
| 3 | Business Flow As-Is / To-Be | [spec/bpmn/](spec/bpmn/merchant-bpmn-as-is-to-be.md) |
| 4 | Use Cases & User Stories (có ca WAIT) | [docs/product/Use_Cases.md](docs/product/Use_Cases.md) |
| 5 | Wireframe / UI mockup | [docs/product/deck-visuals/](docs/product/deck-visuals/README.md) và UI chạy thật ở `ui/` |
| 6 | Sequence Diagram | [docs/tech/Sequence_Diagram.md](docs/tech/Sequence_Diagram.md) |
| 7 | API Specification | [docs/tech/backend/api-spec.md](docs/tech/backend/api-spec.md), Swagger ở `/api/v1/docs` |
| 8 | Prompt Engineering | [docs/tech/backend/prompt-engineering.md](docs/tech/backend/prompt-engineering.md), có test `test_prompt_doc.py` kiểm tài liệu khớp code |
| 9 | Source code | Repo này, commit ở đầu trang |
| 10 | README | File này |
| 11 | Video demo | Liên kết ở đầu trang |

Kiến trúc: [architecture.md](docs/tech/backend/architecture.md) và [kien-truc.html](docs/tech/backend/kien-truc.html). Cấu trúc bảng: [schema.md](docs/data/schema.md).

Roadmap sau MVP: [Roadmap.md](docs/product/Roadmap.md).

## 9. Cấu trúc repo

| Thư mục | Nội dung |
| --- | --- |
| [backend/](backend/) | FastAPI: rule đối soát, duyệt, nhật ký, cổng AI, validator, đối tác mô phỏng, test |
| [ui/](ui/) | Giao diện web do backend phục vụ ở `/` |
| [dataset/](dataset/ai-merchant-revenue-assurance/) | Gói dữ liệu BTC, không sửa. Thiếu file `.sqlite` vì trùng nội dung với CSV |
| [data/](data/) | Fixture tự dựng và 45 kịch bản kiểm thử |
| [scripts/](scripts/) | Chạy bốn ca, đối soát dataset, kiểm thử, so sánh model |
| [docs/](docs/) | Tài liệu kỹ thuật và sản phẩm; `docs/index.html` là prototype HTML ban đầu |
| [spec/](spec/), [project-plan/](project-plan/) | Đề, BRD, BPMN, kế hoạch và ghi chú mentor |
| [api/](api/), [vercel.json](vercel.json) | Điểm vào deploy Vercel |

<details>
<summary>Chi tiết xử lý dữ liệu BTC</summary>

Hai biến môi trường chọn nguồn: `DATA_SOURCE=csv` (mặc định, `DATA_DIR=data/fixture`) hoặc `DATA_SOURCE=official` với `DATA_DIR` trỏ vào thư mục gói.

- `backend/app/adapters/official.py` đổi tên cột và mã trạng thái của BTC sang mô hình nội bộ, chỉ đọc file và không ghép chứng từ. Dòng payout giữ `line_type` và số tiền có dấu. Sổ phải thu, kiểm quỹ, dòng hàng và tài khoản ngân hàng vào các bảng tùy chọn.
- Ghép chứng từ nằm trong `backend/app/rules/context.py`. Khi `order_id` và `provider_order_ref` lệch nhau, hệ thống tin mã phía cổng. Ghi nợ tranh chấp nối về đơn bằng mã đơn kênh trên lệnh ghi nợ. Sao kê không phải doanh thu được phân loại theo tín hiệu cấu trúc: đối tác là chính ngân hàng thì là lãi hoặc phí tài khoản, đối tác là chủ tài khoản thì là góp vốn.
- PII được token hóa khi nạp: tên và số điện thoại khách, tên người trả, tên người chuyển trên sao kê, số tài khoản, email, địa chỉ merchant. Chữ tự do được quét trước khi ghi xuống SQLite.
- Bộ test `backend/tests/test_official_dataset.py` tự chạy khi có gói ở đường dẫn trên hoặc ở `OFFICIAL_DATASET_DIR`.

</details>

## 10. Góp ý prototype HTML

Trên [bản prototype](https://h4b-full-moon-squad.vercel.app), chọn **Góp ý** rồi bấm vào khối cần nhận xét. Mỗi phản hồi lưu cùng màn hình, cửa hàng và mã đơn đang xem. Để deploy prototype có chức năng này, dùng thư mục `docs/` làm thư mục dự án Vercel và nối một Vercel Blob store với môi trường production. Bản MVP ở trên không dùng chức năng này.
