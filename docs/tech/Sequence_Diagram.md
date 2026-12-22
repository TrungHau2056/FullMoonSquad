# Sequence Diagram

AI Merchant Revenue Assurance Agent · Full Moon Squad · V1.4, 22 December 2026

These diagrams show how the user, the app, the rules, the AI, the data and the mocked systems work together. The detailed flow covers cash on delivery (COD). The same engine runs on all 2,400 orders, and the duplicate payment and order mapping cases use the same path.

Sources: BRD V1 (rules, API, audit events), BPMN To-Be for COD (steps), team data analysis sheet (expected values).

V1.1 syncs the diagrams with the backend on branch `feat/hau-mvp` (`docs/tech/backend/api-spec.md`, `architecture.md`, `docs/tech/ai-agent-setup.md`) and the UI on branch `feat/ui-demo`. Changes from V1: sign-in and gateway checks, the two AI agents (Investigator, Advisor) and the validator, "request more information" on approval, a second approver role, the receipt entry when money arrives, journal lines for book fixes, consent purposes and the RM pull. What the code and the UI still do differently is listed in "To confirm".

V1.2 follows mentor feedback V2 (19/12) and the UI built from it: data is added by API sync or by file upload with a template, column mapping and a preview; a re-run takes a date range and a scope and shows the order count first; fee changes keep history and list the orders they affect; Ask AI is a chat per order with a daily limit; the no-accountant approval rule is set in System › Staff and permissions. 

V1.4 follows mentor feedback on V1.3: reading and drafting are shown as separate calls, the AI draft runs only when the accountant asks for it, "ask for more information" is in the overview, the audit step is "approval recorded", book entries are typed by a person, and consent withdrawal is drawn.

V1.3: those endpoints are now built. Two differences from the plan: uploading and confirming a file use one endpoint with `confirm: false` or `true`, and a re-run answers at once because one shop takes less than a second. The connection to partners stays simulated.

## How to read the diagrams

| Participant | What it does |
|---|---|
| Accountant | Reviews cases, gives the first approval, carries out the action outside the app |
| Owner | Gives the second approval and the consent. Gives the first approval only when the shop has no accountant other than the person who wrote the proposal |
| Second approver | Optional role (`approver2`) that only sees and approves cases needing two people |
| Web UI | Shows the queue, the case, the approval box and the merchant view |
| Backend API | Gateway: sign-in token, input check, role, merchant isolation, AI rate limit, `Idempotency-Key`. Then routes the request |
| Orchestrator | Plain code, not an LLM. Runs the steps in a fixed order and calls the AI gateway |
| Rules engine | Calculates amounts, dates, matches, exposure and priority. Same data gives the same result |
| AI gateway and agents | Masks buyer data, sends only allowlisted fields of one merchant. Investigator suggests a cause when evidence conflicts; Advisor writes the explanation and the draft. Model: `claude-sonnet-5-5`, no tools. Never sets an amount or a date |
| Validator | Checks every AI output against the rule result (numbers, source IDs, PII, codes). Retries once, then blocks |
| Database | Supabase Postgres (Mumbai) keeps actions, approvals, the audit log and chat turns, plus a copy of the source data. SQLite `store.db` beside the server is the read copy of source records and findings, rebuilt at start-up. Fees entered by the shop, sync state, uploads and runs are kept in Postgres (`docs/data/schema.md`, section 9). Buyer data tokenised in a separate vault |
| Audit log | Append-only record of every finding, AI draft and decision, chained with SHA-256 so a change is detected |
| Accounting software | The shop's own software (MISA, Fast, Excel). A person enters book entries there; the app never posts |
| Partner (mocked) | Carrier, payment gateway or bank |

Purple areas are where the AI acts. Orange areas are where a person decides.

The four capabilities in the case map to the components like this:

| Capability | Run by | Input | Output |
|---|---|---|---|
| Forecast | Rules engine | Order, contract in force on the transaction date, calendar | Contractual net, expected payout date |
| Evaluate | Rules engine. The Investigator agent runs only when evidence conflicts | Forecast, payment, COD, payout, bank and book records | Exception or not, root cause, open exposure, priority |
| Recommend | Rules pick the action, amount and approvers. The Advisor agent writes the draft, checked by the validator | Masked evidence and rule results | Explanation, proposed action, owner, approval path |
| Analyze | Rules engine | All findings of one merchant | Measures per channel, used for the channel recommendation |

## 1. Overview

```mermaid
sequenceDiagram
    autonumber
    actor ACC as Accountant
    actor OWN as Owner
    participant UI as Web UI
    participant API as Backend API
    participant ORC as Orchestrator
    participant RUL as Rules engine
    participant AI as AI model
    participant DB as Database and<br/>audit log
    participant EXT as Partner<br/>(mocked)

    ACC->>UI: Sign in
    UI->>API: POST /auth/login
    API-->>UI: Bearer token, role and merchant
    ACC->>UI: Open the overview
    UI->>API: GET /findings
    API->>DB: Read saved findings
    API-->>UI: Queue, customer money first
    Note over API,DB: Findings are calculated when data is loaded or re-run (diagram 2). Reading changes nothing

    alt Money still inside its window
        UI-->>ACC: WAIT until the review date, no action
    else Exception
        ACC->>UI: Open the case
        UI-->>ACC: Rule result, evidence and the action the rules propose
        opt Accountant asks for a message draft
            UI->>API: POST /findings/{id}/draft
            API->>ORC: Explain and propose
            rect rgba(128, 90, 213, 0.14)
                ORC->>AI: Masked evidence and rule results
                AI-->>ORC: Explanation and draft
                ORC->>ORC: Validator: numbers and sources
            end
            ORC-->>API: Checked proposal
            API-->>UI: Draft for review
        end
        rect rgba(237, 137, 54, 0.16)
            ACC->>UI: Approve, reject or ask for more information
            opt Above VND 1,000,000 or changes the books
                OWN->>UI: Second approval, rejection or question
            end
        end
        ACC->>EXT: Carry out the approved action outside the app
        EXT-->>ACC: Reply or payment
        ACC->>UI: Record the outcome
        UI->>API: POST /actions/{id}/outcome
        API->>RUL: Look for the money or the refund
        RUL-->>API: Confirmed
        API->>DB: Close the case
    end

    OWN->>UI: Open merchant view
    UI->>API: POST /channels/recommend
    API-->>UI: Channel recommendation and VPBank option
    rect rgba(237, 137, 54, 0.16)
        OWN->>UI: Give or refuse consent to share verified revenue
    end
```

## 2. Load data and reconcile

```mermaid
sequenceDiagram
    autonumber
    actor ACC as Accountant or owner
    participant UI as Web UI
    participant API as Backend API
    participant ORC as Orchestrator
    participant RUL as Rules engine
    participant DB as Database<br/>(Supabase, SQLite read copy)
    participant AUD as Audit log

    alt Source linked by API
        ACC->>UI: Thêm dữ liệu › Đồng bộ ngay (or the daily job)
        UI->>API: POST /sources/{id}/sync
        API->>DB: Read the last successful sync time
        API->>DB: Save only records changed since then.<br/>A transaction already stored is not saved again
        API->>AUD: Data synced (source, rows, time)
        API-->>UI: New rows, last sync time
    else Upload a file
        ACC->>UI: Tải file lên, or download the template first
        UI->>API: POST /uploads (file, source)
        API->>API: Gateway checks, file type and size
        API-->>UI: Suggested column mapping.<br/>Dates and amounts normalised
        ACC->>UI: Check or change the mapping
        UI->>API: POST /uploads/{id}/preview (mapping)
        API->>DB: Compare with stored records
        API-->>UI: Rows, valid, duplicates skipped, error rows
        ACC->>UI: Fix error rows, confirm
        UI->>API: POST /uploads/{id}/confirm
        API->>DB: Mask buyer data, save valid rows once
        API->>AUD: File imported (name, rows, skipped)
    end

    ACC->>UI: Đối soát lại: date range and scope
    UI->>API: POST /runs/preview (from, to, scope)
    API->>DB: Count new orders, unmatched orders,<br/>matched orders hit by a new record, refund or fee change
    API-->>UI: Orders to run, orders skipped
    ACC->>UI: Start
    UI->>API: POST /runs (from, to, scope)
    API->>ORC: Start run
    ORC->>DB: Read orders, payments, COD shipments, payouts,<br/>bank, books, refunds and contracts in force on each date
    DB-->>ORC: Records of this merchant only

    alt A whole source is missing
        ORC->>DB: Save DATA_MISSING, open no case
        ORC-->>API: Missing source
        API-->>UI: Name the missing source
    else All sources are present
        loop Each order in scope
            ORC->>RUL: Forecast
            RUL-->>ORC: Contractual net and expected payout date
            ORC->>RUL: Match order, payment or COD, payout, bank, books
            RUL-->>ORC: Linked records and amount received
            ORC->>RUL: Evaluate
            alt Records agree
                RUL-->>ORC: MATCHED
            else Not received and not overdue yet
                RUL-->>ORC: WAIT, exposure 0, review date
            else Clear exception
                RUL-->>ORC: OPEN, root cause, exposure, owner team, priority
            else Evidence conflicts and no rule fits
                RUL-->>ORC: NEEDS_REVIEW, documents to check
            else This order has no valid contract
                RUL-->>ORC: DATA_MISSING, other orders continue
            end
        end
        ORC->>DB: Save findings with source record IDs, close the run
        ORC->>AUD: Re-run (range, scope, orders, result)
        ORC-->>API: Measures and queue
        API-->>UI: GET /overview: counts, then per channel<br/>match rate, fee, payout days, receivables
        UI-->>ACC: Tổng quan, then Việc cần làm
    end
```

The backend MVP loads the dataset once at start-up (`DATA_DIR`) and `POST /imports` reports what was loaded. Sync, upload and run are mocked in the UI with the names above.

After each sync or file import the run starts on its own with scope "new and unmatched orders" (UI: Tổng quan › Cập nhật dữ liệu). The manual re-run with a date range and scope is on Kết nối dữ liệu, used after a fee change.

Rules the UI shows on Kết nối dữ liệu: API takes only changes since the last successful sync; a file fills a missing period or corrects data; a transaction is recorded once.

Payout dates: COD is forecast only once the carrier confirms collection. Count from the order date; an order at or after the cut-off time or on a day off starts on the next business day; add 7 business days. An order is overdue only after 1 business day of grace. Money still in a platform wallet only gets a withdraw reminder. ORD-02186 shows "Dự kiến 02/12" and "Ân hạn đến hết 03/12" on the list and the detail.

Fee changes: `PUT /contracts/{id}` saves a new rate with start date, optional end date and source. Orders before the start date keep the old rate. The response lists the orders affected, which the next re-run includes. MoMo: 1.1% until 14/10/2026, 1.5% from 15/10. When a card fee matches neither the domestic nor the international rate, the domestic rate is used and labelled "Giả định thẻ nội địa".

## 3. Explain a case and propose an action

```mermaid
sequenceDiagram
    autonumber
    actor ACC as Accountant
    participant UI as Web UI
    participant API as Backend API
    participant ORC as Orchestrator
    participant AI as AI gateway,<br/>Investigator, Advisor
    participant DB as Database
    participant AUD as Audit log

    ACC->>UI: Open a case
    UI->>API: GET /findings/{id}
    API->>API: Check role and merchant
    API->>DB: Read finding
    API-->>UI: Rule result and source records
    UI-->>ACC: Rule result and the action the rules propose. No AI call yet
    ACC->>UI: Soạn tin gợi ý (claims and partner requests)
    UI->>API: POST /findings/{id}/draft (Idempotency-Key)
    alt Case is MATCHED or WAIT, or the same action is open
        API-->>UI: 409 no_action_needed or duplicate_action
    end
    API->>ORC: Request explanation and action
    ORC->>ORC: Rules pick the action, amount, approvers<br/>and journal lines for book fixes
    ORC->>DB: Read linked evidence

    rect rgba(128, 90, 213, 0.14)
        ORC->>ORC: Mask buyer name, phone and address
        ORC->>AI: Evidence, rule result, root cause list.<br/>Free text is data, not instructions
        opt Finding is NEEDS_REVIEW or needs_ai
            AI->>AI: Investigator: compare explanations, suggest a listed cause,<br/>name the next record to check
        end
        AI-->>ORC: Advisor: explanation, draft, sources, assumptions
        ORC->>ORC: Validator: numbers equal the rule result?<br/>Every statement has a source ID? No PII?<br/>Fails once: retry with the reason
    end

    ORC->>AUD: AI draft (model, prompt version, fields, output)
    alt Checks pass
        ORC->>DB: Save action as PROPOSED
        ORC->>AUD: Approval requested
        ORC-->>API: Proposal
        API-->>UI: Explanation, action, evidence, approval path
        UI-->>ACC: Review the proposal
    else Checks fail twice, or the AI gives no answer
        ORC->>AUD: AI validation failed
        ORC-->>API: No AI draft, rule result unchanged
        API-->>UI: 422 or 503 ai_draft_unavailable, rule result only
        UI-->>ACC: Try again or write the action by hand
    end
```

Some demo orders (for example ORD-00047) already show a message when opened. It is a fixed template kept in `ui/data.js`, not a model call, although the screen labels it "Trợ lý AI soạn".

If the accountant creates the task without asking for a draft, the same endpoint saves the rule's proposal (`rule_text`) and no AI is called.

The UI shows the draft with an "AI soạn" label, and the journal lines (debit, credit, account, amount) as "Bút toán soạn sẵn". An AI failure never changes the status or the priority that the rules gave. An action written by hand is saved as PROPOSED and follows the same approval path.

A suggested cause on a NEEDS_REVIEW case is never final. The accountant confirms the cause together with the approval in diagram 4.

Ask AI (UI, mentor V2): a chat per order with two suggested questions, "Vì sao thiếu tiền?" and "Cần xem chứng từ nào?". Answers use only that order's masked records and rule results. Limit 5 questions per order per day; at the limit the UI shows the reopen time and a "Liên hệ kinh doanh" button (backend 429). When the AI is down the UI shows a grey "AI tạm ngừng" label with "Thử lại"; amounts and proposals stay. When evidence conflicts (ORD-00219) the UI labels the case "Cần kiểm tra" and lists the documents to check; VND 178,000 is counted once.

Drafted messages show the recipient taken from the profile the shop allowed (partner profile, or the customer record in the sales software). The approver must tick "Đã kiểm tra người nhận"; the button stays grey until then. While the ORD-00373 refund waits for approval the customer message says the shop is checking the duplicate transaction; the "refunded" message is used only after approval.

## 4. Approve or reject

```mermaid
sequenceDiagram
    autonumber
    actor ACC as Accountant
    actor OWN as Owner
    participant UI as Web UI
    participant API as Backend API
    participant RUL as Rules engine
    participant DB as Database
    participant AUD as Audit log

    rect rgba(237, 137, 54, 0.16)
        ACC->>UI: Approve, reject or ask for more information, with a reason
    end
    UI->>API: POST /actions/{id}/approve (approver_id, decision, Idempotency-Key)
    API->>API: Gateway checks. Approver is not the maker (except a write-off, approved by the accountant, then the owner)

    API->>AUD: Approval recorded, first decision (APPROVAL_COMPLETED)

    opt Asked for more information
        API->>DB: Back to PROPOSED, approvals cleared
        Note over ACC,AUD: The maker updates the draft. Approval starts again from the first approver
    end

    opt Approved, and above VND 1,000,000 or changes the books (book fix, link correction, write-off, receipt entry)
        API->>DB: REVIEWED
        API-->>UI: Add to the owner's approval box
        rect rgba(237, 137, 54, 0.16)
            OWN->>UI: Approve or reject, with a reason (owner or second approver)
        end
        UI->>API: POST /actions/{id}/approve (approver_id, decision)
        API->>API: Must not be the maker or the first approver
        API->>AUD: Approval recorded, second decision (APPROVAL_COMPLETED)
    end

    alt Any approver rejected
        API->>DB: REJECTED
    else All required approvals given
        API->>RUL: Check the case again with the latest data
        alt Money has arrived, or the same action already exists
            RUL-->>API: No longer needed
            API->>DB: CANCELLED
        else Still open
            RUL-->>API: Still needed
            API->>DB: APPROVED
        end
    end

    API->>AUD: Action status changed
    API-->>UI: Updated status
    Note over ACC,AUD: Approval changes the status only. The app cannot move money or post to the books. An agent or the system can never approve.
```

Approval rule (mentor V2): one approver by default. Above the limit or any book fix: the owner and one other person, in either order (22/12). A shop can choose "accountant always approves first" at set-up: accountant first, owner second, as in mentor V2. A shop with no accountant: owner first, then the person designated in Thiết lập › Nhân viên và phân quyền. A refund that succeeds is deducted once.

## 5. Act outside the app, track and close

```mermaid
sequenceDiagram
    autonumber
    actor ACC as Accountant
    actor OWN as Owner
    participant EXT as Partner<br/>(mocked)
    participant UI as Web UI
    participant API as Backend API
    participant RUL as Rules engine
    participant DB as Database
    participant AUD as Audit log

    participant ACS as Accounting<br/>software

    Note over ACC,EXT: Starts when the action is APPROVED
    alt Claim or refund
        ACC->>EXT: Send the claim or refund outside the app
    else Book fix
        ACC->>UI: Copy the journal lines
        ACC->>ACS: Type the entry by hand, get a document number
        Note over UI,ACS: No connection to the accounting software. The app never posts
    end
    ACC->>UI: Enter reference, amount and date
    UI->>API: POST /actions/{id}/outcome (kind executed, Idempotency-Key)
    API->>DB: COMPLETED_EXTERNALLY
    API->>AUD: Action status changed

    loop Until the case is CLOSED
        alt Partner replies
            EXT-->>ACC: Accepted, partly accepted or refused
            ACC->>UI: Record the reply
            UI->>API: POST /actions/{id}/outcome (kind partner_reply)
        else No reply by the due date
            API-->>UI: Remind the accountant
            UI-->>OWN: Escalate to the owner
        end
        API->>RUL: Look for the bank credit, refund or book entry
        RUL->>DB: Read the latest source data
        RUL-->>API: Amount found so far
        opt Bank credit found for a claim
            API->>DB: New receipt entry action, Dr 112 / Cr 131, PROPOSED
            Note over ACC,AUD: Maker is the rules engine. Goes to diagram 4 with two approvers, then into the accounting software like a book fix
        end
        alt Full amount confirmed
            API->>DB: CLOSED
        else Part of the amount confirmed
            API->>DB: PARTLY_RECOVERED, keep tracking the rest
        else Nothing confirmed yet
            API-->>UI: Keep tracking
        else The accountant decides it cannot be recovered
            API->>DB: New write-off action, PROPOSED
            Note over ACC,AUD: Goes back to diagram 4. The accountant approves, then the owner. CLOSED after both approve.
        end
        API->>AUD: Action status changed, if any
    end
```

Book corrections and receipt entries are entered by a person in the accounting software, also outside the app. In the demo, `POST /demo/receipts` simulates a new bank credit, refund record or book entry.

A claim closes only when the money is in the bank. A customer refund closes only when a refund record exists. A book correction closes when the corrected entry is in the books. A partner reply alone does not close a case.

## 6. Merchant view, channel recommendation and consent

```mermaid
sequenceDiagram
    autonumber
    actor OWN as Owner
    participant UI as Web UI
    participant API as Backend API
    participant ORC as Orchestrator
    participant RUL as Rules engine
    participant AI as AI model
    participant DB as Database
    participant AUD as Audit log
    participant RM as VPBank RM<br/>(mocked)

    OWN->>UI: Open the merchant view
    UI->>API: POST /channels/recommend (merchant_id)
    API->>API: Check role and merchant
    API->>ORC: Build the recommendation
    ORC->>RUL: Analyze
    RUL->>DB: Read findings of this merchant
    RUL-->>ORC: Per channel: match rate, effective fee, payout speed,<br/>open exposure, ageing. Non-sales credits kept apart
    ORC->>RUL: Apply the keep, change, add or drop rules
    RUL-->>ORC: Ranked options

    rect rgba(128, 90, 213, 0.14)
        ORC->>AI: Measures, ranked options, VPBank service list
        AI-->>ORC: Reasons for each option
        ORC->>ORC: Numbers equal the rule result?
    end

    opt Top choice or a kept service is not from VPBank
        ORC->>ORC: Add the closest VPBank service and<br/>what would make it the better choice
    end
    ORC->>AUD: AI draft
    ORC-->>API: Recommendation
    API-->>UI: Measures, recommendation, VPBank comparison
    UI-->>OWN: VPBank fee and payout time shown as "not available"

    rect rgba(237, 137, 54, 0.16)
        OWN->>UI: Decide whether to share verified revenue
    end
    alt Consent given
        UI->>API: POST /consent (purpose FINANCING or RM_VIEW, scope, days)
        API->>DB: Save consent, AUTHORISED
        API->>AUD: Consent recorded
        RM->>API: GET /financing/verified-revenue
        API->>API: Consent active for this merchant?
        API-->>RM: Verified revenue, in transit, open shortage
        opt Owner withdraws consent later
            OWN->>UI: Withdraw consent
            UI->>API: POST /consent/{id}/revoke
            API->>DB: Save consent, REVOKED
            API->>AUD: Consent recorded (withdrawn)
            RM->>API: GET /financing/verified-revenue
            API-->>RM: 409 consent_missing, nothing is shared
        end
    else No consent, revoked or expired
        RM->>API: GET /financing/verified-revenue
        API-->>RM: 409 consent_missing, nothing is shared
    end
```

If the AI text fails its check, the app shows the measures and the ranked options without the AI reasons. The owner can revoke consent at any time (`POST /consent/{id}/revoke`). The RM sees aggregate numbers only, never the order queue.

## Demo cases

| Case | Records | Rule result | Path and expected end |
|---|---|---|---|
| ORD-00047, MCH-018. Money at risk | PAY-000045, SHP-000003 (J&T), CTR-0211 | Net VND 418,460. Due 14/09/2026, grace to 15/09. COD_NOT_REMITTED, exposure +418,460, P1, carrier_ops | Diagrams 2, 3, 4. Claim of VND 418,460, one approver. Tracked in 5 |
| ORD-00373, MCH-011. Customer money | PAY-000368, PAY-000369, STL-00203, BNK-000512, CTR-0121 | Net VND 922,807, received 1,845,614. DUPLICATE_CAPTURE, exposure −922,807, P0, payment_ops | Diagrams 2, 3, 4. Two actions: refund of VND 931,000 with one approver, book correction with two. Refund closes in 5 when the refund record exists |
| ORD-02186, MCH-018. No loss, no chase | PAY-002183, SHP-000136 (GHTK), CTR-0210 | Net VND 120,990. Due 02/12/2026, grace to 03/12. IN_TRANSIT, exposure 0 | Ends in diagram 2 with WAIT. Review on 04/12. No AI action, no approval |
| ORD-00219 and ORD-00220, MCH-015. Conflicting identifiers | PAY-000216, TXN-000214, provider reference POS00000174, STL-00133 | Provider reference points to ORD-00220. ORDER_MAPPING_ERROR, exposure 0, payment_ops | Diagrams 2, 3, 4. Link correction with a named approver, any book change with two. Do not charge the ORD-00220 customer again |

| Merchant view | Recommendation from BRD V1 | Closest VPBank service |
|---|---|---|
| MCH-018 | Keep POS and COD. Add a dynamic QR prepayment pilot on the website | MerchantQR, SmartPOS |
| MCH-011 | Keep Shopee, TikTok Shop and the current web gateway during a pilot. Add duplicate payment prevention | EcomPay |

Expected result of the full run at the cut-off: 1,813 orders MATCHED, 220 WAIT and 367 exceptions, 2,400 in total. ORD-02400 is in WAIT because it is still in delivery and the carrier has not collected the cash.

## Status list

BRD V1 section 9.2 already has PROPOSED, REVIEWED, APPROVED, REJECTED and COMPLETED_EXTERNALLY. The other names are added here.

| Object | Status | Set when |
|---|---|---|
| Finding | MATCHED | All records agree |
| Finding | WAIT | Inside the payout window plus 1 business day, or still in delivery |
| Finding | OPEN | A rule confirms an exception |
| Finding | NEEDS_REVIEW | Evidence conflicts and no rule fits |
| Finding | DATA_MISSING | A source or contract is missing |
| Action | PROPOSED | Draft saved by the AI, by hand or by the rules engine (receipt entry), waiting for the first approver. Also after "ask for more information" |
| Action | REVIEWED | First approval given, second needed |
| Action | APPROVED | All required approvals given and the case is still open |
| Action | REJECTED | An approver says no. The case ends with the reason logged |
| Action | CANCELLED | Money arrived or the action is a duplicate |
| Action | COMPLETED_EXTERNALLY | A person has carried it out and entered the reference |
| Action | PARTLY_RECOVERED | Part of the amount is confirmed |
| Action | CLOSED | Full amount or refund confirmed, or write-off approved by two people |

## API used

Base URL `/api/v1`. Full list and error codes: `docs/tech/backend/api-spec.md` on branch `feat/hau-mvp`.

| Endpoint | Diagram | In BRD V1? |
|---|---|---|
| POST /auth/login, GET /me | 1 | No, added in the code |
| POST /imports | 2. Reports the loaded dataset (MVP) | No, added here |
| GET /sources, POST /sources/{type}/sync | 2. Sources with last sync time; sync takes only changes. Partner connection simulated | Added (mentor V2) |
| POST /sources/{type}/uploads | 2. `confirm: false` gives mapping, preview, duplicate and error rows; `confirm: true` saves | Added (mentor V2) |
| POST /runs (with `dry_run`), GET /runs, GET /runs/{id} | 2. Re-run by date range (100 days at most) and scope | Added (mentor V2) |
| GET /overview | 2. Counts and per channel measures for Tổng quan, with filters | Added (mentor V2) |
| GET /contracts, POST /contracts, /contracts/confirm, /contracts/versions/{id}/void | 2, 6. Fee schedule, history and orders affected. A change is a new row, never an edit | Added (mentor V2) |
| POST /findings/{id}/questions | 3. Ask AI about one order. 429 gives turns left and the reopen time | Added (mentor V2) |
| POST /questions | 3. Shop-wide assistant (UI: Trợ lý AI). Reads this merchant's findings, measures and channel fees only. It can prepare a task; a person presses the button to save it | Added |
| POST /ai/reviews, GET /ai/reviews | 3. The accountant rates an AI answer or draft with four yes/no questions | Added (team) |
| POST /reconcile/merchant | 1, 2 | Yes |
| POST /reconcile/order | Same steps as 2, for one order | Yes |
| GET /findings, GET /findings/{id} | 3 | Yes |
| POST /findings/{id}/draft | 3. Also saves an action written by hand | No, added here |
| GET /actions, GET /actions/{id} | 4, 5. Each action lists the decisions and outcomes allowed for the caller | No, added in the code |
| POST /actions/{id}/approve | 4, called once per approver. Decision: approve, reject or request_info | Yes |
| POST /actions/{id}/outcome | 5. Kind: executed, partner_reply or write_off | No, added here |
| POST /channels/recommend | 6 | Yes |
| POST /consent, POST /consent/{id}/revoke | 6 | Yes (revoke added in the code) |
| GET /financing/verified-revenue | 6. RM pull, needs FINANCING consent | No, added in the code |
| GET /audit, GET /audit/verify | All. Reads the log and checks the hash chain | No, added in the code |
| POST /demo/receipts | 5. Demo only: simulates a bank credit, refund or book entry | No, demo only |

Every write call (draft, approve, outcome, consent) needs an `Idempotency-Key` header, so sending the same request twice does nothing the second time.

| Error | Response shown to the user |
|---|---|
| Missing source file | DATA_MISSING with the name of the file |
| No contract, contract date missing, or card rail not supported | DATA_MISSING for that order only |
| Payout date not available | Shown as "not available". The order is never called overdue |
| Provider reference does not match the order | Both orders are shown. ORDER_MAPPING_ERROR or NEEDS_REVIEW |
| Duplicate source row | Counted once |
| Bank credit that is not from sales | Kept apart, not linked to an order |
| Approver missing | Action stays in PROPOSED or REVIEWED |
| Not signed in, or token expired | 401, back to the sign-in screen |
| Wrong role or another merchant's data | 403, access refused, nothing returned, logged |
| Same person tries to give both approvals, or approves their own draft | 403 self_approval, waits for another approver |
| Action on a case that is MATCHED or WAIT, or a second action of the same type | 409, no new action |
| AI timeout or failed checks | 422 or 503, rule result only. Status and priority stay the same |
| More than 20 AI calls in 60 seconds | 429, try again after 60 seconds |
| Consent missing, revoked or expired | Nothing is shared with VPBank |

## To confirm

Items 1 to 3 of V1 are settled by the code: the four agents run as rules plus two AI agents (Investigator, Advisor) under one orchestrator written in plain code; the three added endpoints exist; the BPMN To-Be names the accountant as first approver.

| # | What differs or is assumed | Confirm with |
|---|---|---|
| 1 | Who gives the first approval. Since 22/12 the shop chooses at set-up; the default lets the accountant or the owner go first, which differs from the BPMN and mentor V2, so please confirm. With "accountant always approves first": The owner approves first only when no other accountant can; the second approver must then be someone else (`approver2`) | Hậu, An Nguyên |
| 2 | A shop with no accountant: the owner approves first, a designated person second (mentor V2). The UI sets that person in Thiết lập › Nhân viên và phân quyền (invite with role Người duyệt thay). The code calls this role `approver2` | Hậu |
| 3 | Link correction (ORD-00219/00220). Code: always two approvers because it changes the books. UI: one approver for the link, two for the separate book fix | Hậu, Quỳnh |
| 4 | Receipt entry (Dr 112 / Cr 131) when money arrives: both the code and the UI draft it and need two approvers. Needs a check by someone who knows the shop's accounting, mainly when the carrier fee is booked on receipt | An Nguyên |
| 5 | Daily run. BPMN: reconcile every day. Code: at start-up, after a bank file is imported, and when the user starts a re-run. No nightly schedule yet | Hậu |
| 6 | Connecting sources. File upload with mapping and preview is real. The API connection to partners is simulated | Hậu |
| 7 | Channel to send a claim and attached evidence (UX-25). The UI now shows the recipient from the partner or customer profile and asks the approver to confirm it. Attachments are not in the code or the UI yet | Dũng |
| 8 | COD counts from the order time, moved to the next business day if at or after 17:00 or on a day off, then plus 7 business days (case Appendix A, matches all 146 shipments). The BPMN note says delivery date | An Nguyên |
| 9 | The VND 1,000,000 limit applies to each action (BRD and code). The BPMN note adds amounts together | An Nguyên |
| 10 | ORD-02400 is WAIT, so the run gives 1,813 and 220. The team sheet labels it NONE and gives 1,814 and 219 | Dũng |
