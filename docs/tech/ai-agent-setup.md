# AI Agent Setup V1

Phiên bản V1, 18/12/2026. Người phụ trách: Hậu (Tech & Platform), Dũng (Data & AI).
Đối chiếu code: `backend/app/agents/`, `backend/app/ai_gateway/`, `backend/app/validator/`, `backend/app/adapters/llm/`, `backend/app/container.py`.
Prompt nguyên văn, ví dụ và edge case: [backend/prompt-engineering.md](backend/prompt-engineering.md). Luồng gọi: [Sequence_Diagram.md](Sequence_Diagram.md).

## 1. Bốn agent của đề và chỗ chạy trong MVP

Đề yêu cầu bốn năng lực Forecast, Evaluate, Recommend, Analyze. Một orchestrator gọi chúng theo thứ tự. AI chỉ được dùng ở chỗ rule không tự quyết được, hoặc ở chỗ cần viết lời cho người đọc.

| Agent | Chạy bằng | Đầu vào | Đầu ra | Code |
|---|---|---|---|---|
| Forecast | Rule, không AI | Đơn, hợp đồng hiệu lực tại ngày giao dịch, lịch ngày làm việc | Net theo hợp đồng, ngày payout dự kiến, hết ân hạn | `rules/money.py`, `rules/calendar.py`, `rules/context.py` |
| Evaluate | Rule. AI **Investigator** chỉ chạy khi chứng từ mâu thuẫn (finding `NEEDS_REVIEW` hoặc `needs_ai`) | Kết quả Forecast, payment, COD, payout, sao kê, sổ | Ngoại lệ hay không, nguyên nhân, exposure, ưu tiên. Investigator chỉ **gợi ý** nguyên nhân; người duyệt xác nhận | `rules/classifiers.py`, `agents/prompts/investigator.md` |
| Recommend | Rule chọn loại hành động, số tiền, đội xử lý, số người duyệt. AI **Advisor** viết bản nháp | Chứng từ đã che, kết quả rule, hành động ứng viên | Lời giải thích, hồ sơ đòi tiền / hoàn tiền, nguồn trích, giả định. Lưu `PROPOSED` chờ duyệt | `rules/routing.py`, `agents/prompts/advisor.md`, `approvals/service.py` |
| Analyze | Rule, không AI | Mọi finding của một merchant | Chỉ số theo kênh, đề xuất giữ / đổi / thêm kênh, lựa chọn VPBank gần nhất | `rules/metrics.py`, `rules/channels.py` |

Vì sao Forecast và Analyze không dùng AI: đó là phép tính có đáp án đúng (phí, ngày, tổng). Rule cho kết quả lặp lại được, kiểm bằng test, và giám khảo chạy trên mọi đơn. AI chỉ thêm rủi ro sai số mà không thêm giá trị.

Vì sao Evaluate có AI: một số ca có hai cách giải thích (ví dụ mã cổng trỏ đơn khác, ORD-00219/00220). Rule đánh dấu ca đó; Investigator so các giả thuyết, nêu bản ghi cần xem tiếp. Kết luận cuối vẫn do người.

## 2. Orchestration

```
Pha 1, lúc nạp dữ liệu (không AI):
  ingest (che PII, bỏ dòng trùng) → Forecast → Evaluate → Analyze → lưu finding + chỉ số → audit FINDING_GENERATED

Trên giao diện, duyệt việc là một bước riêng và không gọi AI. Khi việc đã duyệt, ô tin có sẵn mẫu ghép từ số liệu
đối soát (không dùng AI). Người làm bấm "Nhờ AI viết lại"
(POST /api/v1/actions/{id}/message) thì Advisor mới viết tin gửi đối tác. Tin cho khách và cửa hàng dùng mẫu có sẵn.

Trang đơn chia theo nguồn: Số liệu (chứng từ), Nguyên nhân và Việc nên làm (quy tắc và câu soạn sẵn, không AI),
AI xem giúp (chỉ ở đơn `needs_ai` và khi bấm nút, POST /api/v1/findings/{id}/analysis): Investigator điều tra → Advisor
tóm tắt 2 câu và một việc cần kiểm tra. Bài điều tra đầy đủ chỉ nằm trong nhật ký lượt chạy AI.
Lời nhắn được lưu kèm dấu vân tay của số liệu (`analysis_key`): mở lại đơn là có ngay, chỉ chạy lại khi số liệu, prompt hoặc model đổi.

Pha 2, khi gọi thẳng API soạn đề xuất (POST /api/v1/findings/{id}/draft):
  rule: recommended_actions(finding) → chọn hành động ứng viên
  nếu finding NEEDS_REVIEW hoặc needs_ai → Investigator (gợi ý nguyên nhân)
  Advisor (viết bản nháp cho hành động ứng viên, nhận mã và ID từ Investigator, không nhận câu văn)
  mỗi lượt AI: AI gateway → model → validator → (trượt thì thử lại 1 lần kèm lý do) → audit AI_DRAFT
  qua validator → lưu hành động PROPOSED, audit APPROVAL_REQUESTED
  trượt → không lưu gì, kết quả rule giữ nguyên, người dùng thử lại hoặc tự viết

Pha 3, chỉ người: duyệt 1–2 lượt → kiểm lại bằng rule → làm ngoài app → theo dõi bằng chứng → đóng
```

Orchestrator là code thường, không phải một LLM điều phối (`approvals/service.ApprovalService.draft`, `agents/runner.AgentRunner`). Thứ tự gọi cố định, nên luồng dễ kiểm tra và audit.

## 3. Tools

Investigator và Advisor **không được cấp tool nào** (chatbot có hàm tra cứu chỉ đọc, xem prompt-engineering.md mục 3.3): không gọi API, không đọc DB, không chạy code, không duyệt, không gửi. Orchestrator đọc dữ liệu rồi đưa vào prompt; model chỉ trả về một đối tượng JSON.

| Việc | Ai làm | Model có làm được không |
|---|---|---|
| Đọc chứng từ của merchant | `build_pack` trong `MerchantScope` của phiên | Không. Chỉ thấy các trường trong allowlist |
| Tính tiền, ngày, nguyên nhân | Rule engine | Không. Số trong output phải trùng số rule đã đưa |
| Lưu hành động | `ApprovalService` sau khi validator qua | Không |
| Duyệt, ghi kết quả | Người có tên | Không. Tài khoản agent bị chặn `agent_cannot_approve` |
| Gửi cho đối tác, chuyển tiền, ghi sổ | Người, ngoài app | Không. App cũng không làm |

Thiết kế này theo nguyên tắc quyền tối thiểu: nếu prompt bị chèn lệnh qua ghi chú ticket, model vẫn không có công cụ nào để gây hại.

## 4. Cấu hình

| Tham số | Giá trị V1 | Biến môi trường | Ghi chú |
|---|---|---|---|
| Nhà cung cấp | Claude API (Anthropic SDK) | `LLM_PROVIDER=anthropic` | `mock` cho test và kiểm thử; `claude-cli` để chạy bằng subscription khi dev |
| Model | `claude-sonnet-5-5` cho cả Investigator và Advisor | `ANTHROPIC_MODEL` | Team chọn ngày 18/12. Haiku 4.5 trả sai schema ở Investigator |
| Effort soạn tin (Advisor) | `low` | `ANTHROPIC_DRAFT_EFFORT` | Người dùng đang chờ |
| Effort Investigator | `high` | `ANTHROPIC_EFFORT` | Dòng Claude 5 không nhận `temperature`; độ sâu chỉnh bằng effort |
| `max_tokens` | 16.000 | – | Output bị cắt thì coi là lỗi, không dùng |
| Timeout mỗi lượt gọi | 120 giây | `ANTHROPIC_TIMEOUT` | |
| Tổng thời gian soạn tin | 30 giây, thêm 45 giây nếu cần Investigator | `AI_DRAFT_BUDGET_S`, `AI_INVESTIGATE_BUDGET_S` | Quá thì dừng, người dùng dùng tin mẫu từ số liệu của rule |
| Thử lại mạng | 2 lần (SDK) | – | Lỗi 429, 5xx, mất kết nối |
| Thử lại khi validator trượt | 1 lần | – | Gửi kèm `VALIDATION_FEEDBACK` (tên kiểm tra trượt và chi tiết an toàn) |
| Giới hạn gọi AI | 20 lượt / 60 giây / user | – | Quá thì `429` + `Retry-After` |
| Cache | Theo hash (agent, phiên bản prompt, model, payload) | – | Lượt thử lại và chế độ mô phỏng không dùng cache |
| Khóa API | Trong `.env` (ngoài git) hoặc biến môi trường của nơi deploy | `ANTHROPIC_API_KEY` | Không bao giờ in ra log hay gửi cho model |
| Mô phỏng lỗi | `wrong_amount`, `executed_claim`, `foreign_record`, `pii_leak`, `bad_code`, `internal_code` | `DEMO_MODE=1` | Chứng minh validator chặn được output sai |

| Agent | Prompt | Phiên bản | Đọc chữ tự do | Output có thể ra ngoài | Schema |
|---|---|---|---|---|---|
| Investigator | `agents/prompts/investigator.md` | `investigator-v4` | Có, bọc trong `UNTRUSTED_DATA` | Không, chỉ người trong shop xem | `InvestigatorOutput` |
| Advisor | `agents/prompts/advisor.md` | `advisor-v9` | Không | Có (hồ sơ gửi đối tác do người gửi) | `AdvisorOutput` |
| Advisor, lời nhắn trang đơn | `agents/prompts/advisor_note.md` | `advisor-note-v2` | Không | Không, chỉ người trong shop xem | `AdvisorNote` |
| Chatbot | `chat/prompt.md` | `chat-v8` | Không | Không, chỉ người trong shop xem | Chữ, kiểm bằng `chat/checks.py` |

## 5. Lớp bảo vệ quanh model

| Lớp | Làm gì | Code |
|---|---|---|
| Allowlist trường | Mỗi agent chỉ nhận các cột đã khai báo, của đúng một merchant | `agents/specs.py`, `ai_gateway/gateway.build_payload` |
| Che PII | Tên, số điện thoại, địa chỉ, tài khoản người mua đã token hóa từ lúc nạp; quét lại toàn prompt, thấy PII thì không gửi | `ingest/pii.py`, `gateway.run` |
| Chống prompt injection | Chữ tự do (ghi chú ticket, nội dung chuyển khoản) bọc `<<<DATA … DATA>>>` và khai báo là dữ liệu, không phải lệnh; Advisor không đọc chữ tự do | `gateway.UNTRUSTED_PREAMBLE` |
| Validator | Schema; số tiền và ngày phải trùng kết quả rule; mã nguyên nhân trong danh mục; mã bản ghi thuộc merchant; không có PII; không câu "đã hoàn tiền / đã gửi / đã ghi sổ" | `validator/validator.py` |
| Chống lộ mã nội bộ | Chặn cả tin AI viết lẫn tin người sửa; bảng mã được phép ở prompt-engineering.md mục 7.3 | `validator.internal_codes`, `ApprovalService._check_outgoing` |
| Không tool, không quyền duyệt | Mục 3 | `approvals/fsm.py` |
| Audit | Mỗi lượt AI ghi model, phiên bản prompt, danh sách trường đã gửi, kết quả kiểm tra; không ghi PII | `events.AI_DRAFT`, `AI_VALIDATION_FAILED` |
| AI lỗi không làm hỏng kết quả | Hết giờ, trượt kiểm tra, không có khóa: chỉ còn kết quả rule; trạng thái và ưu tiên giữ nguyên | `GatewayBlocked`, `ApprovalService.draft` |

## 6. Kiểm thử

| Kiểm | Lệnh | Kết quả 20/12 |
|---|---|---|
| Unit + API (model giả, không tốn tiền) | `cd backend && ..\.venv\Scripts\python.exe -m pytest -q` | 440 passed |
| 45 kịch bản tính tay | `kiem-thu.cmd` | 45/45 khớp |
| Bốn ca của đề với model thật | `.venv\Scripts\python.exe scripts\chay_4_ca.py` | 4/4 VALID với `claude-sonnet-5-5`; lượt cố tình trích sai số tiền bị chặn (`NEEDS_REVIEW`) |

Báo cáo 4 ca: `reports/bon-ca-demo.md` (ngoài git, tạo lại bằng lệnh trên). Test report đầy đủ trên dataset của đề: [docs/data/test-report.md](../data/test-report.md).

## 7. Việc còn mở

| # | Việc | Người |
|---|---|---|
| 1 | Lý do đề xuất kênh vẫn do rule viết; chatbot đọc lại và giải thích qua `channel_advice` | Hậu, Dũng |
| 2 | Đổi phiên đăng nhập giả lập sang OAuth 2.0 / OIDC khi tích hợp VPBank | Hậu |
| 3 | Đặt giới hạn chi tiêu trong Anthropic Console trước khi mở web public | Hậu |
| 4 | Đề xuất mở rộng: cho phép chọn model khác (Gemini, GPT) cho Advisor. MVP vẫn dùng Claude; điều kiện để đổi ở prompt-engineering.md mục 12.1 | Hậu, Dũng |
