# Kiến trúc – Revenue Assurance Agent (MVP)

> Nguyên tắc: **rule là xương sống, AI đứng sau cổng bảo mật** (docs/project-context.md mục 9).
> Tiền và ngày tính bằng code; AI chỉ giải thích và đề xuất; con người duyệt; mọi bước ghi audit.
> Tài liệu này mô tả code đang có trong repo, không mô tả thiết kế mong muốn.

## 1. Sơ đồ khối và thư mục

```mermaid
flowchart LR
  UI["① Giao diện theo vai trò<br/>frontend/src/pages"] -->|/api| GW["② API gateway + orchestrator<br/>api/security.py, api/main.py<br/>services/reconciliation.py, agents/runner.py"]
  GW --> ING["③ Nạp dữ liệu<br/>ingest/loader.py, ingest/pii.py<br/>adapters/sources.py"]
  ING --> DATA[("④ Dữ liệu merchant<br/>db.py MerchantScope, repository.py<br/>var/store.db · var/vault.db")]
  DATA --> RULES["⑤ Rule engine<br/>rules/"]
  GW --> RULES
  RULES --> AIGW["⑥ AI gateway<br/>ai_gateway/gateway.py"]
  AIGW --> INV["⑦ Investigator<br/>agents/prompts/investigator.md"]
  AIGW --> ADV["⑧ Advisor<br/>agents/prompts/advisor.md"]
  INV --> VAL["⑨ Validator<br/>validator/validator.py"]
  ADV --> VAL
  VAL --> APR["⑩ Đề xuất + duyệt<br/>approvals/fsm.py, service.py, consent.py<br/>rules/routing.py"]
  RULES --> APR
  APR --> AUD[("⑪ Audit log<br/>events.py → audit/log.py")]
  APR -->|chỉ sau khi đủ chữ ký, người bấm Gửi| EXT["⑫ Mock API ngoài<br/>adapters/partners.py"]
  AIGW -.->|port LLMProvider| LLM["adapters/llm/<br/>mock.py, faulty.py"]
```

| # | Khối (spec 9.2) | Loại | Thư mục / file | Ghi chú triển khai |
|---|---|---|---|---|
| 1 | Giao diện theo vai trò | xử lý | `frontend/src/pages/*` (Overview, Orders, OrderDetail, Approvals, Channels, Consent, Audit, Security, Dataset, Architecture, RmHome, Login), `frontend/src/lib/auth.tsx` | Không chứa logic phân quyền; nút hành động hiện theo `allowed_events` do backend trả |
| 2 | API gateway + orchestrator | bảo mật | `backend/app/api/security.py` (`Gate.check`), `backend/app/api/main.py`; orchestrator pha 1 `services/reconciliation.py`, pha 2 `agents/runner.py` | Middleware `authenticate_first` (xác thực trước khi đọc body), handler 422 có audit, `Gate.check` (RBAC → cô lập merchant → tần suất), `_check_order_access` (đơn khác merchant, phạm vi approver2). Thứ tự: `docs/api-spec.md` mục 1.1 |
| 3 | Nạp dữ liệu | xử lý | `ingest/loader.py`, `ingest/pii.py`, `adapters/sources.py` (`CsvDataSource`) | Kiểm file và cột bắt buộc (`missing_source_data`), strip mã tham chiếu, bỏ dòng trùng khóa (`duplicate_source_row` → bảng `ingest_issues`), token hóa PII lúc nạp, quét chữ tự do |
| 4 | Dữ liệu merchant | dữ liệu | `db.py` (`MerchantScope`, `owner_of_record`), `repository.py` | SQLite `var/store.db`; đặt `DATABASE_URL` thì phần trạng thái nằm ở Postgres (`adapters/postgres.py`, [schema](../../data/schema.md)); kho token PII tách riêng `var/vault.db` |
| 5 | Rule engine | xử lý | `rules/calendar.py`, `money.py`, `context.py`, `classifiers.py`, `evaluate.py`, `metrics.py`, `routing.py`, `channels.py` | Hàm thuần, chạy cho 100% đơn, không gọi AI |
| 6 | AI gateway | bảo mật | `ai_gateway/gateway.py` | Điểm duy nhất giữ đối tượng LLM |
| 7 | Investigator | AI | `agents/specs.py` (`AGENTS["investigator"]`), `agents/prompts/investigator.md` | Output nội bộ, được đọc chữ tự do đã bọc |
| 8 | Advisor | AI | `agents/specs.py` (`AGENTS["advisor"]`), `agents/prompts/advisor.md` | Output có thể ra ngoài, không đọc chữ tự do |
| 9 | Validator | bảo mật | `validator/validator.py` | 6 nhóm kiểm (7 check), thử lại 1 lần |
| 10 | Đề xuất + duyệt + theo dõi | bảo mật | `rules/routing.py` (`recommended_actions`), `approvals/fsm.py`, `approvals/service.py`, `approvals/consent.py` | Maker-checker 2 lượt, kiểm lại bằng rule sau lượt cuối, theo dõi tới khi có bằng chứng tiền về, consent |
| 11 | Audit log | bảo mật | `events.py` (EventBus), `audit/log.py` | Chỉ ghi thêm (trigger chặn UPDATE/DELETE) + chuỗi băm SHA-256 |
| 12 | Làm việc thật ngoài app | người | `POST /actions/{id}/outcome` | App không gửi gì cho đối tác, không chuyển tiền, không ghi sổ. Người làm ở ngoài rồi nhập mã tham chiếu; ca chỉ đóng khi dữ liệu nguồn cho thấy tiền về, có bản ghi hoàn hoặc bút toán đã vào sổ |

Nối các khối duy nhất ở composition root `backend/app/container.py`.

## 2. Mẫu thiết kế và lý do

| Mẫu | Ở đâu | Vì sao |
|---|---|---|
| **Ports & Adapters (hexagonal)** | `ports.py` khai báo `DataSource`, `LLMProvider`, `AuditSink`; adapter ở `adapters/` | Lõi nghiệp vụ (rules, approvals, validator) không biết CSV hay LLM cụ thể. Đổi dataset thật hay nhà cung cấp model chỉ là thêm adapter. Đề nói Hackathon sẽ **mở rộng chính codebase này**, nên ranh giới module quan trọng hơn độ phức tạp. [1] |
| **Composition root** | `container.build()` | Một nơi duy nhất chọn adapter theo biến môi trường (`DATA_SOURCE`, `LLM_PROVIDER`, `DATA_DIR`), dựng EventBus, AI gateway, runner, approval service; test và app dùng chung |
| **Chain of Responsibility + Specification** cho root cause | `rules/classifiers.py`: mỗi `Classifier` là một điều kiện (specification) trên `OrderContext`, đăng ký bằng `@register(order=…)`; `run_chain` trả kết luận của classifier đầu tiên khớp | Mỗi đơn báo đúng **một lần** theo thứ tự ưu tiên (chống đếm trùng, BRD 5.2). Thêm mã mới không sửa class cũ. Điều kiện dựa trên số tiền, ngày, khóa ghép – không dựa câu chữ mô tả hay thứ tự dòng. Thứ tự hiện tại: `MissingContract` (0) → `AmbiguousProviderRef` (5) → `CancelNotRefunded` (10) → `DuplicateCapture` (12) → `OrderMappingError` (15) → `FalsePaymentSuccess` (40) → `NoMoneyEvent` (50) → `MatchedOrFeeNotAccrued` (60) → `FeeOvercharge` (70) → `ProviderHold` (80) → `TransferUnmatched` (90) → `LateOrInTransit` (100); tiền của khách (P0) đứng trước lỗi gắn mã để không bị che. Không có classifier nào khớp (vd. nhận thừa không giải thích được) → fallback `root_cause_code = null`, `NEEDS_INVESTIGATION`. Theo cảnh báo của Fowler về rules engine tổng quát (khó theo dõi luồng, khó test), đội **không** dùng engine luật hay DSL: mỗi luật là một class Python nhỏ, thứ tự tường minh, test bằng pytest. [2][3] |
| **Tách Forecast khỏi Evaluate** | `context.build_context` dựng `OrderContext` (net, ngày, tiền đã về); classifier chỉ đọc context | Số học Phụ lục A nằm ở một chỗ (`money.py`, `calendar.py`), test được độc lập (`tests/test_rules.py`) |
| **State machine tường minh** | `approvals/fsm.py`: trạng thái theo Sequence Diagram V1 (`PROPOSED → REVIEWED → APPROVED/CANCELLED → COMPLETED_EXTERNALLY → PARTLY_RECOVERED → CLOSED`, `REJECTED`), guard `guard_decision`, `guard_outcome` | Mọi đường tới `APPROVED` đều qua guard maker-checker; agent bị chặn trước cả kiểm trạng thái; UI hỏi `allowed_decisions` / `allowed_outcomes` thay vì tự suy quyền |
| **Observer / event bus** | `events.EventBus`; container đăng ký `audit.append` cho `"*"` | Module nghiệp vụ chỉ phát sự kiện (BRD 13.3 + `ACCESS_DENIED`, `REQUEST_REJECTED`); nơi ghi là việc của subscriber. Thêm SIEM, thông báo, queue không sửa module phát |
| **Decorator** cho fault injection | `adapters/llm/faulty.FaultInjectingProvider` bọc provider thật | Mô phỏng output sai/có hại để chứng minh validator chặn được, không đụng gateway hay validator; chỉ bật khi `DEMO_MODE=1` |
| **Repository + MerchantScope** | `repository.py` (finding, action, consent, ai_run), `db.MerchantScope` | Mọi đọc dữ liệu nghiệp vụ nhận `merchant_id` bắt buộc lấy từ phiên; code nghiệp vụ không tự chọn merchant → chặn rò chéo merchant |
| **Guardrail bên ngoài mô hình + human-in-the-loop** | AI gateway (allowlist, 1 merchant, bọc `UNTRUSTED_DATA`, quét PII), validator, state machine | Không tin output LLM: kiểm tất định trước và sau mô hình, trượt thì `NEEDS_REVIEW`; mọi hành động tài chính cần người duyệt có tên. [4] |

## 3. Luồng chạy 3 pha, 15 bước (spec 9.6) như đang triển khai

Ví dụ ORD-00047 (MCH-018). Pha 1 chạy **một lần khi backend khởi động** (`lifespan` → `container.build(reset=True)`), chưa có trigger theo dữ liệu mới.

```mermaid
sequenceDiagram
  actor U as Người dùng (owner / kế toán / approver2)
  participant FE as Frontend (Vite/React)
  participant API as API gateway (Gate.check)
  participant REC as reconcile_all + rules/
  participant DB as SQLite (MerchantScope)
  participant RUN as AgentRunner
  participant AIG as AI gateway
  participant LLM as LLMProvider (mock)
  participant VAL as Validator
  participant APR as ApprovalService + FSM
  participant AUD as EventBus → audit_log

  Note over REC,AUD: Pha 1 – đối soát hàng loạt, không gọi AI (lúc khởi động)
  REC->>DB: 1. CsvDataSource.ingest: kiểm cột, strip mã, token hóa PII, gắn merchant_id
  REC->>REC: 2. Forecast: net 418.460 ₫, dự kiến 14/09, ân hạn 15/09
  REC->>REC: 3. Evaluate (chuỗi classifier): COD_NOT_REMITTED P1 +418.460, ORD-02186 IN_TRANSIT, ORD-00219/00220 needs_ai
  REC->>REC: 4. Analyze: summary, by_channel, recommendation
  REC->>REC: 5. Recommend: recommended_actions() → CLAIM_CARRIER 418.460 ₫, 1 người duyệt (chưa lưu)
  REC->>AUD: 6. FINDING_GENERATED (finding_id, rule_version, classifier, source_refs)

  Note over U,AUD: Pha 2 – người dùng mở ca (AI chỉ chạy lúc này)
  U->>FE: 7. Đăng nhập
  FE->>API: POST /api/v1/auth/login → access_token
  U->>FE: 8. Mở ORD-00047
  FE->>API: GET /api/v1/findings/ORD-00047
  API->>API: middleware xác thực → schema → RBAC → merchant = phiên (MCH-018)
  API->>DB: finding + recommended_actions trong MerchantScope
  FE->>API: POST /api/v1/findings/ORD-00047/draft (Idempotency-Key)
  API->>RUN: (kiểm rate limit 20/60s) Advisor cho hành động ứng viên
  RUN->>AIG: 9. build_pack → chỉ trường trong allowlist, 1 merchant, bỏ UNTRUSTED_DATA với Advisor, quét PII
  AIG->>LLM: 10. complete(system prompt advisor-v5, payload)
  LLM-->>AIG: JSON AdvisorOutput (claim_draft gửi JNT, dẫn 418.460 ₫)
  RUN->>VAL: 11. validate: schema, số, ngày, mã, record, PII, câu "đã thực hiện"
  alt trượt (sau 1 lần thử lại có VALIDATION_FEEDBACK)
    RUN->>AUD: AI_VALIDATION_FAILED
    API-->>FE: 422 ai_draft_unavailable, rule giữ nguyên; người dùng thử lại hoặc tự viết
  else qua
    APR->>DB: lưu ACT-ORD-00047-1 PROPOSED, maker = agent:advisor
    APR->>AUD: APPROVAL_REQUESTED
  end
  RUN->>AUD: 12. AI_DRAFT (model, provider, prompt_version, input_fields, status)

  Note over U,AUD: Pha 3 – duyệt, làm ngoài app, theo dõi (chỉ người)
  U->>API: 13. POST /api/v1/actions/ACT-ORD-00047-1/approve {approver_id = kế toán, decision: approve}
  APR->>APR: guard: không phải agent, khác người lập; 418.460 ≤ 1.000.000, không sửa sổ → đủ chữ ký
  APR->>REC: kiểm lại: tiền đã về? hành động trùng? → vẫn cần → APPROVED
  APR->>AUD: 14. APPROVAL_COMPLETED, ACTION_STATUS_CHANGED
  U->>U: 15. Gửi hồ sơ cho J&T ngoài app
  U->>API: POST …/outcome {kind: executed, external_ref} → COMPLETED_EXTERNALLY
  APR->>DB: tìm báo có ngân hàng → thấy một phần: PARTLY_RECOVERED, thấy đủ: CLOSED
  APR->>DB: mỗi lần tiền về: soạn RECEIPT_ENTRY (Nợ 112 / Có 131), 2 người duyệt
```

ORD-00373: hoàn khách 931.000 ₫ (`ACT-ORD-00373-1`, 1 người duyệt). Bút toán sửa sổ `ACT-ORD-00373-2` sau lượt duyệt 1 dừng ở `REVIEWED` cho tới khi người thứ ba (chủ shop hoặc người duyệt thứ hai) ký. Ca mâu thuẫn (ORD-00219/00220): khi finding ở `NEEDS_REVIEW`, `draft` chạy Investigator trước và chỉ gợi ý nguyên nhân; người duyệt xác nhận cùng lượt duyệt. Không thu hồi được: `outcome {kind: write_off}` lập hành động `WRITE_OFF` cần 2 người duyệt.

## 4. Điểm mở rộng

| Muốn thêm | Làm gì | Không phải sửa |
|---|---|---|
| Nguồn dữ liệu (dataset thật, API sàn, KiotViet/Sapo, feed settlement VPBank) | Viết class có `name` và `ingest() -> dict[str, int]` (port `DataSource`), đăng ký vào `adapters/sources.SOURCES`, chọn bằng `DATA_SOURCE`. Với dataset của đề: đặt CSV vào thư mục và đặt `DATA_DIR`, map tên cột trong `ingest/loader.REQUIRED_COLUMNS` và `ingest/pii.PII_COLUMNS` | rules, approvals, AI |
| Nhà cung cấp LLM (Bedrock, Claude API) | Class có `name`, `model`, `complete(*, agent, system, payload, temperature) -> str`; đăng ký vào `adapters/llm.PROVIDERS`; đặt `LLM_PROVIDER` (chi tiết: `docs/prompt-engineering.md` mục 10) | AI gateway, validator, AgentSpec |
| Root cause mới | Thêm mã vào `root_causes.csv`, class `@register(order=…)` trong `rules/classifiers.py`, dòng trong `rules/routing.ROUTES` (+ nhánh `recommended_actions` nếu có hành động) | Classifier cũ, validator (đọc danh mục từ bảng `root_causes`) |
| Agent mới | Thêm `AgentSpec` vào `agents/specs.AGENTS` (prompt file, version, allowlist, output model, `allow_untrusted_text`, `external_output`) và file prompt | AI gateway, validator, runner |
| Gửi hồ sơ tự động cho đối tác (roadmap) | Thêm port gửi đi, gọi sau `APPROVED`, ghi mã tham chiếu vào `outcome`; vẫn cần người bấm | State machine, guard maker-checker |
| SSO/OAuth VPBank | Thay `Sessions.login/resolve` và bảng `USERS` trong `api/security.py` bằng xác thực thật; giữ `Gate.check` | Route, RBAC, cô lập merchant |
| Audit sink khác (SIEM, WORM storage, queue) | `bus.subscribe("*", handler)` trong `container.py` (port `AuditSink` đã khai báo) | Module phát sự kiện |

Giới hạn kiến trúc hiện tại: một tiến trình, phiên và cache AI trong bộ nhớ, `var/` bị xóa và dựng lại mỗi lần khởi động; rate limit theo user trong bộ nhớ. What-if theo ngày chốt khác (`POST /api/v1/reconcile/merchant {cut_off}`) chạy lại rule thuần, chỉ đọc, không ghi kết quả.

## 5. Nguồn tham khảo

1. Hexagonal architecture (software) – Wikipedia: https://en.wikipedia.org/wiki/Hexagonal_architecture_(software)
2. Martin Fowler, *Rules Engine*: https://www.martinfowler.com/bliki/RulesEngine.html
3. Eric Evans, Martin Fowler, *Specifications*: https://martinfowler.com/apsupp/spec.pdf
4. LangChain docs, *Guardrails*: https://docs.langchain.com/oss/python/langchain/guardrails/index.html
