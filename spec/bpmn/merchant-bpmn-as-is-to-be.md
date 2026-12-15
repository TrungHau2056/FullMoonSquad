# Merchant BPMN: As-Is and To-Be (Marketplace and COD)

Text version of the BPMN 2.0 diagrams for the VPBank AI Merchant Revenue Assurance Agent case. The live, visual version (with an English / Tiếng Việt switch) is the artifact page **Merchant BPMN: As-Is and To-Be**: https://claude.ai/artifact/QqXB5gPVY63BLJEiv2dCrA. The source `.bpmn` files are in `merchant-flows/bpmn/`.

*Generated 15 Dec 2026 from the `.bpmn` files, so the steps, decisions and messages below match the diagrams exactly.*

## How to read this file

- **Stages** follow the 8 stages of Appendix C: 1. Sell and collect, 2. Daily close, 3. Reconcile, 4. Detect differences, 5. Find the cause, 6. Remediate, 7. Track and close, 8. Report and tax.
- **Pools** are the organisations (Merchant, platform or carrier, VPBank, and in the To-Be the AI platform). **Lanes** are the roles inside them. Buyer and Tax authority are collapsed pools: they appear only through their messages.
- **Steps** are numbered in reading order: by stage, then by pool, top to bottom. Unnamed end events are left out of the tables.
- In the **As-Is** notes, ⚠ marks a numbered difficulty (pain point). In the **To-Be** notes, 🛡 marks a user protection from section 6.4.
- Each section ends with a **Mermaid flowchart**. It renders on GitHub, in Notion, Obsidian, VS Code and most Markdown viewers. Solid arrows are sequence flows inside a pool; dotted arrows are messages between pools.

## Contents

1. [Marketplace: As-Is](#1-marketplace-as-is)
2. [Marketplace: To-Be](#2-marketplace-to-be)
3. [COD: As-Is](#3-cod-as-is)
4. [COD: To-Be](#4-cod-to-be)
5. [What changes from As-Is to To-Be](#5-what-changes-from-as-is-to-to-be)

## 1. Marketplace: As-Is

*Diagram: Marketplace As-Is: order to cash (Shopee, TikTok Shop, Lazada, GrabFood, ShopeeFood)*

**Participants (pools and lanes)**

- **Buyer (online shopper)** (collapsed: shown only by its messages)
- **Merchant: household business or SME**: Shop staff; Owner / accountant
- **Marketplace platform (Shopee, TikTok Shop, Lazada; GrabFood, ShopeeFood)**
- **VPBank (merchant’s bank)**
- **Tax authority (local tax office, eTax portal)** (collapsed: shown only by its messages)

**Steps by stage**

| # | Stage | Who (pool / lane) | Step | BPMN element |
|---|---|---|---|---|
| 1 | 1. Sell and collect | Merchant / Shop staff | New order in Seller Centre | Message Start event |
| 2 | 1. Sell and collect | Merchant / Shop staff | Confirm order and pack goods | User task |
| 3 | 1. Sell and collect | Merchant / Shop staff | Hand parcel to platform carrier | Send task |
| 4 | 1. Sell and collect | Marketplace platform | Order paid by buyer | Message Start event |
| 5 | 1. Sell and collect | Marketplace platform | Hold payment in escrow, notify seller | Service task (automated) |
| 6 | 1. Sell and collect | Marketplace platform | Parcel handed over | Wait for message |
| 7 | 1. Sell and collect | Marketplace platform | Deliver to buyer via platform logistics | Send task |
| 8 | 1. Sell and collect | Marketplace platform | Delivery confirmed and return window over | Timer |
| 9 | 1. Sell and collect | Marketplace platform | Deduct fees, ads, penalties, 1.5% tax; add subsidy | Service task (automated) |
| 10 | 2. Daily close | Merchant / Owner / accountant | Check balance in Seller Centre | Manual task |
| 11 | 2. Daily close | Merchant / Owner / accountant | NEOBiz alert: payout credited | Wait for message |
| 12 | 2. Daily close | Marketplace platform | Pay out to seller’s bank account | Send task |
| 13 | 2. Daily close | Marketplace platform | Remit withheld tax and report seller list | Send task |
| 14 | 2. Daily close | VPBank | Incoming interbank transfer (Napas 247 / CITAD) | Message Start event |
| 15 | 2. Daily close | VPBank | Credit merchant’s VPBank account | Service task (automated) |
| 16 | 2. Daily close | VPBank | Push balance alert (NEOBiz / NEO app) | Send task |
| 17 | 2. Daily close | VPBank | Provide e-statement | Service task (automated) |
| 18 | 3. Reconcile | Merchant / Owner / accountant | Download income reports and VPBank statement | User task |
| 19 | 3. Reconcile | Merchant / Owner / accountant | Match orders, fees and payouts in Excel | User task |
| 20 | 4. Detect differences | Merchant / Owner / accountant | Payout = expected net? | Decision |
| 21 | 5. Find the cause | Merchant / Shop staff | Look up order and deduction lines | User task |
| 22 | 5. Find the cause | Merchant / Owner / accountant | Raise ticket with platform support | Send task |
| 23 | 5. Find the cause | Merchant / Owner / accountant | Support reply received | Wait for message |
| 24 | 5. Find the cause | Marketplace platform | Seller ticket received | Message Start event |
| 25 | 5. Find the cause | Marketplace platform | Reply with policy links | Send task |
| 26 | 6. Remediate | Merchant / Shop staff | Appeal with delivery proof | Send task |
| 27 | 6. Remediate | Marketplace platform | Appeal received | Message Start event |
| 28 | 7. Track and close | Merchant / Owner / accountant | Track open appeals in a spreadsheet | User task |
| 29 | 7. Track and close | Merchant / Owner / accountant | Appeal result received | Wait for message |
| 30 | 7. Track and close | Merchant / Owner / accountant | Money reversed? | Decision |
| 31 | 7. Track and close | Merchant / Owner / accountant | Absorb the difference as a loss | Manual task |
| 32 | 7. Track and close | Merchant / Owner / accountant | Merge paths | Decision |
| 33 | 7. Track and close | Marketplace platform | Review appeal against platform policy | User task |
| 34 | 7. Track and close | Marketplace platform | Accepted? | Decision |
| 35 | 7. Track and close | Marketplace platform | Appeal rejected | End event |
| 36 | 7. Track and close | Marketplace platform | Reverse penalty in a later income report | Send task |
| 37 | 8. Report and tax | Merchant / Owner / accountant | Book revenue (often net payout), issue e-invoices | User task |
| 38 | 8. Report and tax | Merchant / Owner / accountant | Declare tax (household: check 1.5% withheld) | Send task |
| 39 | 8. Report and tax | Merchant / Owner / accountant | Period closed | End event |

**Decisions**

- **#20 Payout = expected net?** “No” → Look up order and deduction lines (#21); “Yes: no action” → Decision (#32)
- **#30 Money reversed?** “Yes” → Decision (#32); “No” → Absorb the difference as a loss (#31)
- **#32 ** “next” → Book revenue (often net payout), issue e-invoices (#37)
- **#34 Accepted?** “Yes” → Reverse penalty in a later income report (#36); “No” → Appeal rejected (#35)

**Messages between participants**

| From | To | Message |
|---|---|---|
| Buyer (online shopper) | Marketplace platform: Order paid by buyer | Order + payment (ShopeePay, card, wallet, platform COD) |
| Marketplace platform: Hold payment in escrow, notify seller | Merchant: New order in Seller Centre | New order |
| Merchant: Hand parcel to platform carrier | Marketplace platform: Parcel handed over | Parcel |
| Marketplace platform: Deliver to buyer via platform logistics | Buyer (online shopper) | Parcel delivered |
| Marketplace platform: Pay out to seller’s bank account | VPBank: Incoming interbank transfer (Napas 247 / CITAD) | Net payout transfer |
| Marketplace platform: Remit withheld tax and report seller list | Tax authority (local tax office, eTax portal) | Withheld VAT 1% + PIT 0.5% |
| VPBank: Push balance alert (NEOBiz / NEO app) | Merchant: NEOBiz alert: payout credited | Balance alert |
| Merchant: Raise ticket with platform support | Marketplace platform: Seller ticket received | Ticket |
| Marketplace platform: Reply with policy links | Merchant: Support reply received | Reply |
| Merchant: Appeal with delivery proof | Marketplace platform: Appeal received | Appeal + evidence |
| Marketplace platform: Reverse penalty in a later income report | Merchant: Appeal result received | Result |
| Merchant: Declare tax (household: check 1.5% withheld) | Tax authority (local tax office, eTax portal) | Tax declaration |

**Notes on the diagram**

- Decree 117/2025/NĐ-CP (from 1 Jul 2025): platforms with a payment function withhold VAT 1% + PIT 0.5% on household and individual sellers’ goods sales. *(attached to: Deduct fees, ads, penalties, 1.5% tax; add subsidy)*
- ⚠ 1. Orders live in each Seller Centre, outside POS and books *(attached to: Confirm order and pack goods)*
- VPBank sees one lump-sum credit per platform payout, with no order detail. The RM cannot see why it is short. *(attached to: Credit merchant’s VPBank account)*
- ⚠ 2. Balance is net of many deductions; release takes 1–7 days *(attached to: Check balance in Seller Centre)*
- ⚠ 3. Many deduction lines per order; ad charges not tied to orders *(attached to: Match orders, fees and payouts in Excel)*
- ⚠ 4. Subsidy, withholding and penalties muddle the totals *(attached to: Payout = expected net?)*
- ⚠ 5. No own contract: unclear which fee terms apply *(attached to: Raise ticket with platform support)*
- ⚠ 6. Evidence pulled per order; appeal windows are short *(attached to: Appeal with delivery proof)*
- ⚠ 7. Appeals expire or are rejected unnoticed *(attached to: Track open appeals in a spreadsheet)*
- ⚠ 8. Net payout booked as revenue; VAT base wrong *(attached to: Book revenue (often net payout), issue e-invoices)*

**Flowchart** (Mermaid; solid = sequence flow, dotted = message)

```mermaid
flowchart LR
  P_buyer[["Buyer (online shopper)"]]
  subgraph P_merchant_g["Merchant: household business or SME"]
    direction LR
    m_start(["1. New order in Seller Centre"])
    m_t1["2. Confirm order and pack goods"]
    m_t2["3. Hand parcel to platform carrier"]
    m_t3["10. Check balance in Seller Centre"]
    m_c1(["11. NEOBiz alert: payout credited"])
    m_t5["18. Download income reports and VPBank statement"]
    m_t6["19. Match orders, fees and payouts in Excel"]
    m_g1{"20. Payout = expected net?"}
    m_t8["21. Look up order and deduction lines"]
    m_t9["22. Raise ticket with platform support"]
    m_c2(["23. Support reply received"])
    m_t10["26. Appeal with delivery proof"]
    m_t11["28. Track open appeals in a spreadsheet"]
    m_c3(["29. Appeal result received"])
    m_g2{"30. Money reversed?"}
    m_t12["31. Absorb the difference as a loss"]
    m_g3{"32. Decision"}
    m_t13["37. Book revenue (often net payout), issue e-invoices"]
    m_t14["38. Declare tax (household: check 1.5% withheld)"]
    m_end(["39. Period closed"])
  end
  subgraph P_plat_g["Marketplace platform (Shopee, TikTok Shop, Lazada; GrabFood, ShopeeFood)"]
    direction LR
    p_start(["4. Order paid by buyer"])
    p_t1["5. Hold payment in escrow, notify seller"]
    p_c1(["6. Parcel handed over"])
    p_t3["7. Deliver to buyer via platform logistics"]
    p_c2(["8. Delivery confirmed and return window over"])
    p_t4["9. Deduct fees, ads, penalties, 1.5% tax; add subsidy"]
    p_t5["12. Pay out to seller’s bank account"]
    p_t6["13. Remit withheld tax and report seller list"]
    p_end(["End"])
    p2_start(["24. Seller ticket received"])
    p2_t["25. Reply with policy links"]
    p2_end(["End"])
    p3_start(["27. Appeal received"])
    p3_t["33. Review appeal against platform policy"]
    p3_g{"34. Accepted?"}
    p3_rej(["35. Appeal rejected"])
    p3_t2["36. Reverse penalty in a later income report"]
    p3_end(["End"])
  end
  subgraph P_vpb_g["VPBank (merchant’s bank)"]
    direction LR
    b_start(["14. Incoming interbank transfer (Napas 247 / CITAD)"])
    b_t1["15. Credit merchant’s VPBank account"]
    b_t2["16. Push balance alert (NEOBiz / NEO app)"]
    b_t3["17. Provide e-statement"]
    b_end(["End"])
  end
  P_tax[["Tax authority (local tax office, eTax portal)"]]
  m_start --> m_t1
  m_t1 --> m_t2
  m_t2 --> m_t3
  m_t3 --> m_c1
  m_c1 --> m_t5
  m_t5 --> m_t6
  m_t6 --> m_g1
  m_t8 --> m_t9
  m_t9 --> m_c2
  m_c2 --> m_t10
  m_t10 --> m_t11
  m_t11 --> m_c3
  m_c3 --> m_g2
  m_g3 --> m_t13
  m_t13 --> m_t14
  m_t14 --> m_end
  m_g1 -->|"No"| m_t8
  m_g2 -->|"Yes"| m_g3
  m_g2 -->|"No"| m_t12
  m_t12 --> m_g3
  m_g1 -->|"Yes: no action"| m_g3
  p_start --> p_t1
  p_t1 --> p_c1
  p_c1 --> p_t3
  p_t3 --> p_c2
  p_c2 --> p_t4
  p_t4 --> p_t5
  p_t5 --> p_t6
  p_t6 --> p_end
  p2_start --> p2_t
  p2_t --> p2_end
  p3_start --> p3_t
  p3_t --> p3_g
  p3_g -->|"Yes"| p3_t2
  p3_t2 --> p3_end
  p3_g -->|"No"| p3_rej
  b_start --> b_t1
  b_t1 --> b_t2
  b_t2 --> b_t3
  b_t3 --> b_end
  P_buyer -.->|"Order + payment (ShopeePay, card, wallet, platform COD)"| p_start
  p_t1 -.->|"New order"| m_start
  m_t2 -.->|"Parcel"| p_c1
  p_t3 -.->|"Parcel delivered"| P_buyer
  p_t5 -.->|"Net payout transfer"| b_start
  p_t6 -.->|"Withheld VAT 1% + PIT 0.5%"| P_tax
  b_t2 -.->|"Balance alert"| m_c1
  m_t9 -.->|"Ticket"| p2_start
  p2_t -.->|"Reply"| m_c2
  m_t10 -.->|"Appeal + evidence"| p3_start
  p3_t2 -.->|"Result"| m_c3
  m_t14 -.->|"Tax declaration"| P_tax
```

## 2. Marketplace: To-Be

*Diagram: Marketplace To-Be with the AI revenue assurance agent*

**Participants (pools and lanes)**

- **Buyer (online shopper)** (collapsed: shown only by its messages)
- **Merchant: household business or SME**: Shop staff; Accountant (maker, approver 1); Owner (second approver, consent)
- **AI revenue assurance platform (offered by VPBank)**: Data and rules engine; AI agent
- **Marketplace platform (Shopee, TikTok Shop, Lazada; GrabFood, ShopeeFood)**
- **VPBank**: Accounts and payments; RM / merchant services
- **Tax authority (local tax office, eTax portal)** (collapsed: shown only by its messages)

**Steps by stage**

| # | Stage | Who (pool / lane) | Step | BPMN element |
|---|---|---|---|---|
| 1 | 1. Sell and collect | Merchant / Shop staff | New order in Seller Centre | Message Start event |
| 2 | 1. Sell and collect | Merchant / Shop staff | Confirm order and pack goods | User task |
| 3 | 1. Sell and collect | Merchant / Shop staff | Hand parcel to platform carrier | Send task |
| 4 | 1. Sell and collect | Merchant / Owner | Onboarding | Start event |
| 5 | 1. Sell and collect | Merchant / Owner | Link sources; consent to data sharing (per source) | Send task |
| 6 | 1. Sell and collect | AI revenue assurance platform / Data and rules engine | Consent received | Message Start event |
| 7 | 1. Sell and collect | AI revenue assurance platform / Data and rules engine | Record consent; connect APIs per merchant | Service task (automated) |
| 8 | 1. Sell and collect | Marketplace platform | Order paid by buyer | Message Start event |
| 9 | 1. Sell and collect | Marketplace platform | Hold payment in escrow, notify seller | Service task (automated) |
| 10 | 1. Sell and collect | Marketplace platform | Parcel handed over | Wait for message |
| 11 | 1. Sell and collect | Marketplace platform | Deliver to buyer via platform logistics | Send task |
| 12 | 1. Sell and collect | Marketplace platform | Delivery confirmed and return window over | Timer |
| 13 | 1. Sell and collect | Marketplace platform | Deduct fees; withhold and remit 1.5% tax; add subsidy | Send task |
| 14 | 1. Sell and collect | Marketplace platform | Pay out to seller’s VPBank account | Send task |
| 15 | 1. Sell and collect | VPBank / Accounts and payments | Incoming transfer (Napas 247 / CITAD) | Message Start event |
| 16 | 2. Daily close | AI revenue assurance platform / Data and rules engine | Daily run (e.g. 06:00) | Timer Start event |
| 17 | 2. Daily close | AI revenue assurance platform / Data and rules engine | Ingest orders, settlements, bank feed, books; mask buyer data | Service task (automated) |
| 18 | 2. Daily close | AI revenue assurance platform / Data and rules engine | Forecast: contractual net and expected payout date per order | Business-rule task |
| 19 | 2. Daily close | Marketplace platform | Share orders and income report (API / export) | Send task |
| 20 | 2. Daily close | VPBank / Accounts and payments | Credit merchant’s account | Service task (automated) |
| 21 | 2. Daily close | VPBank / Accounts and payments | NEOBiz alert + transaction feed to the platform (API) | Send task |
| 22 | 3. Reconcile | AI revenue assurance platform / Data and rules engine | Match order, payment, settlement, bank and book records | Service task (automated) |
| 23 | 4. Detect differences | AI revenue assurance platform / Data and rules engine | Result per order? | Decision |
| 24 | 5. Find the cause | AI revenue assurance platform / Data and rules engine | Label matched or in transit; no chase, re-check next run | Task |
| 25 | 5. Find the cause | AI revenue assurance platform / AI agent | Evaluate: assign root cause, size open exposure | Service task (automated) |
| 26 | 5. Find the cause | AI revenue assurance platform / AI agent | Explain the finding with its source records | Service task (automated) |
| 27 | 6. Remediate | Merchant / Accountant | Proposal received | Wait for message |
| 28 | 6. Remediate | Merchant / Accountant | Review evidence; approve or reject (named) | User task |
| 29 | 6. Remediate | Merchant / Accountant | Over VND 1,000,000 or changes the books? | Decision |
| 30 | 6. Remediate | Merchant / Accountant | Approved? | Decision |
| 31 | 6. Remediate | Merchant / Accountant | Rejected; reason logged | Message End event |
| 32 | 6. Remediate | Merchant / Accountant | Human executes: claim, refund or journal entry | Send task |
| 33 | 6. Remediate | Merchant / Owner | Second named approval | User task |
| 34 | 6. Remediate | AI revenue assurance platform / AI agent | Recommend action, owner, approval path, evidence; customer money first | Send task |
| 35 | 6. Remediate | Marketplace platform | Evidenced claim received | Message Start event |
| 36 | 7. Track and close | AI revenue assurance platform / AI agent | Decision and execution recorded | Wait for message |
| 37 | 7. Track and close | AI revenue assurance platform / AI agent | Track deadline and recovery; remind; early warning | Service task (automated) |
| 38 | 7. Track and close | AI revenue assurance platform / AI agent | Partner outcome or bank credit | Wait for message |
| 39 | 7. Track and close | AI revenue assurance platform / AI agent | Verify money against bank credit; close or escalate | Service task (automated) |
| 40 | 7. Track and close | Marketplace platform | Review claim and evidence | User task |
| 41 | 7. Track and close | Marketplace platform | Accepted? | Decision |
| 42 | 7. Track and close | Marketplace platform | Rejected with reason | End event |
| 43 | 7. Track and close | Marketplace platform | Pay adjustment in next payout | Send task |
| 44 | 8. Report and tax | Merchant / Accountant | Verified revenue report | Wait for message |
| 45 | 8. Report and tax | Merchant / Accountant | Book verified revenue, fees and VAT | User task |
| 46 | 8. Report and tax | Merchant / Accountant | Declare tax (household: check 1.5% withheld) | Send task |
| 47 | 8. Report and tax | Merchant / Accountant | Period closed | End event |
| 48 | 8. Report and tax | Merchant / Owner | Merchant view and channel advice | Wait for message |
| 49 | 8. Report and tax | Merchant / Owner | Use verified revenue for financing? | Decision |
| 50 | 8. Report and tax | Merchant / Owner | Not shared | End event |
| 51 | 8. Report and tax | Merchant / Owner | Record consent: scope, purpose, expiry | Send task |
| 52 | 8. Report and tax | AI revenue assurance platform / Data and rules engine | Analyze: KPIs per channel; split sales from non-sales credits | Service task (automated) |
| 53 | 8. Report and tax | AI revenue assurance platform / AI agent | Recommend channel: keep, change, add or drop (+ VPBank option) | Send task |
| 54 | 8. Report and tax | VPBank / RM / merchant services | Consent and verified revenue received | Message Start event |
| 55 | 8. Report and tax | VPBank / RM / merchant services | Offer payout advance or overdraft (roadmap) | User task |

**Decisions**

- **#23 Result per order?** “Matched / in transit” → Label matched or in transit; no chase, re-check next run (#24); “Exception” → Evaluate: assign root cause, size open exposure (#25)
- **#29 Over VND 1,000,000 or changes the books?** “Yes” → Second named approval (#33); “No” → Approved? (#30)
- **#30 Approved?** “Yes” → Human executes: claim, refund or journal entry (#32); “No” → Rejected; reason logged (#31)
- **#41 Accepted?** “Yes” → Pay adjustment in next payout (#43); “No” → Rejected with reason (#42)
- **#49 Use verified revenue for financing?** “Yes” → Record consent: scope, purpose, expiry (#51); “No” → Not shared (#50)

**Messages between participants**

| From | To | Message |
|---|---|---|
| Buyer (online shopper) | Marketplace platform: Order paid by buyer | Order + payment |
| Marketplace platform: Hold payment in escrow, notify seller | Merchant: New order in Seller Centre | New order |
| Merchant: Hand parcel to platform carrier | Marketplace platform: Parcel handed over | Parcel |
| Marketplace platform: Deliver to buyer via platform logistics | Buyer (online shopper) | Parcel delivered |
| Marketplace platform: Deduct fees; withhold and remit 1.5% tax; add subsidy | Tax authority (local tax office, eTax portal) | Withheld VAT 1% + PIT 0.5% |
| Merchant: Declare tax (household: check 1.5% withheld) | Tax authority (local tax office, eTax portal) | Tax declaration |
| Merchant: Link sources; consent to data sharing (per source) | AI revenue assurance platform: Consent received | Consent |
| Marketplace platform: Pay out to seller’s VPBank account | VPBank: Incoming transfer (Napas 247 / CITAD) | Net payout |
| Marketplace platform: Share orders and income report (API / export) | AI revenue assurance platform: Ingest orders, settlements, bank feed, books; mask buyer data | Order-level data |
| VPBank: NEOBiz alert + transaction feed to the platform (API) | AI revenue assurance platform: Ingest orders, settlements, bank feed, books; mask buyer data | Bank feed |
| AI revenue assurance platform: Recommend action, owner, approval path, evidence; customer money first | Merchant: Proposal received | Proposal + evidence pack |
| Merchant: Human executes: claim, refund or journal entry | AI revenue assurance platform: Decision and execution recorded | Decision, approvers, reference |
| Merchant: Rejected; reason logged | AI revenue assurance platform: Decision and execution recorded | (rejection notice) |
| Merchant: Human executes: claim, refund or journal entry | Marketplace platform: Evidenced claim received | Evidenced claim (buyer data masked) |
| Marketplace platform: Pay adjustment in next payout | AI revenue assurance platform: Partner outcome or bank credit | Outcome |
| AI revenue assurance platform: Recommend channel: keep, change, add or drop (+ VPBank option) | Merchant: Verified revenue report | Verified revenue |
| AI revenue assurance platform: Recommend channel: keep, change, add or drop (+ VPBank option) | Merchant: Merchant view and channel advice | Merchant view |
| Merchant: Record consent: scope, purpose, expiry | VPBank: Consent and verified revenue received | Consent record + verified revenue |

**Data stores**

- Forecast: contractual net and expected payout date per order reads *Contracts, calendar, root-cause catalogue*
- Evaluate: assign root cause, size open exposure reads *Contracts, calendar, root-cause catalogue*
- Evaluate: assign root cause, size open exposure writes to *Audit trail*
- Decision and execution recorded writes to *Audit trail*
- Verify money against bank credit; close or escalate writes to *Audit trail*

**Notes on the diagram**

- 🛡 Buyer personal data masked before the AI, in logs and in claims; each merchant’s data kept separate. *(attached to: Ingest orders, settlements, bank feed, books; mask buyer data)*
- 🛡 A named approval for every action; a second named approver above VND 1,000,000 or for any book change. *(attached to: Second named approval)*
- No action, no chase: money still inside the payout window plus 1 business day of grace. *(attached to: Label matched or in transit; no chase, re-check next run)*
- 🛡 The agent proposes only. It never executes refunds, chargeback responses, journal entries, write-offs or claims. *(attached to: Recommend action, owner, approval path, evidence; customer money first)*
- 🛡 Audit trail links each finding and action to its source records and approvers. *(attached to: Audit trail)*
- 🛡 The merchant’s consent is recorded before verified revenue is used for financing or any other purpose. *(attached to: Use verified revenue for financing?)*

**Flowchart** (Mermaid; solid = sequence flow, dotted = message)

```mermaid
flowchart LR
  P_buyer[["Buyer (online shopper)"]]
  subgraph P_merchant_g["Merchant: household business or SME"]
    direction LR
    s_start(["1. New order in Seller Centre"])
    o_start(["4. Onboarding"])
    s_t1["2. Confirm order and pack goods"]
    o_t0["5. Link sources; consent to data sharing (per source)"]
    s_t2["3. Hand parcel to platform carrier"]
    o_e0(["End"])
    s_end(["End"])
    f_c1(["27. Proposal received"])
    f_t1["28. Review evidence; approve or reject (named)"]
    f_g1{"29. Over VND 1,000,000 or changes the books?"}
    o_t2["33. Second named approval"]
    f_g2{"30. Approved?"}
    f_rej(["31. Rejected; reason logged"])
    f_t2["32. Human executes: claim, refund or journal entry"]
    f_e1(["End"])
    f_c4(["44. Verified revenue report"])
    f_t4["45. Book verified revenue, fees and VAT"]
    o_c3(["48. Merchant view and channel advice"])
    f_t5["46. Declare tax (household: check 1.5% withheld)"]
    o_g{"49. Use verified revenue for financing?"}
    o_no(["50. Not shared"])
    f_end(["47. Period closed"])
    o_t4["51. Record consent: scope, purpose, expiry"]
    o_end(["End"])
  end
  subgraph P_ai_g["AI revenue assurance platform (offered by VPBank)"]
    direction LR
    d_c0(["6. Consent received"])
    d_t0["7. Record consent; connect APIs per merchant"]
    d_e0(["End"])
    d_timer(["16. Daily run (e.g. 06:00)"])
    d_t1["17. Ingest orders, settlements, bank feed, books; mask buyer data"]
    d_t2["18. Forecast: contractual net and expected payout date per order"]
    ds_ref[("Contracts, calendar, root-cause catalogue")]
    d_t3["22. Match order, payment, settlement, bank and book records"]
    d_g1{"23. Result per order?"}
    d_t4["24. Label matched or in transit; no chase, re-check next run"]
    a_t1["25. Evaluate: assign root cause, size open exposure"]
    a_t2["26. Explain the finding with its source records"]
    a_t3["34. Recommend action, owner, approval path, evidence; customer money first"]
    ds_audit[("Audit trail")]
    a_c1(["36. Decision and execution recorded"])
    a_t4["37. Track deadline and recovery; remind; early warning"]
    a_c2(["38. Partner outcome or bank credit"])
    a_t5["39. Verify money against bank credit; close or escalate"]
    d_t5["52. Analyze: KPIs per channel; split sales from non-sales credits"]
    a_t6["53. Recommend channel: keep, change, add or drop (+ VPBank option)"]
    a_end(["End"])
  end
  subgraph P_plat_g["Marketplace platform (Shopee, TikTok Shop, Lazada; GrabFood, ShopeeFood)"]
    direction LR
    p_start(["8. Order paid by buyer"])
    p_t1["9. Hold payment in escrow, notify seller"]
    p_c1(["10. Parcel handed over"])
    p_t3["11. Deliver to buyer via platform logistics"]
    p_c2(["12. Delivery confirmed and return window over"])
    p_t4["13. Deduct fees; withhold and remit 1.5% tax; add subsidy"]
    p_t5["14. Pay out to seller’s VPBank account"]
    p_t6["19. Share orders and income report (API / export)"]
    p_end(["End"])
    q_start(["35. Evidenced claim received"])
    q_t1["40. Review claim and evidence"]
    q_g{"41. Accepted?"}
    q_rej(["42. Rejected with reason"])
    q_t2["43. Pay adjustment in next payout"]
    q_end(["End"])
  end
  subgraph P_vpb_g["VPBank"]
    direction LR
    b_start(["15. Incoming transfer (Napas 247 / CITAD)"])
    b_t1["20. Credit merchant’s account"]
    b_t2["21. NEOBiz alert + transaction feed to the platform (API)"]
    b_end(["End"])
    r_start(["54. Consent and verified revenue received"])
    r_t1["55. Offer payout advance or overdraft (roadmap)"]
    r_end(["End"])
  end
  P_tax[["Tax authority (local tax office, eTax portal)"]]
  s_start --> s_t1
  s_t1 --> s_t2
  s_t2 --> s_end
  o_start --> o_t0
  o_t0 --> o_e0
  f_c1 --> f_t1
  f_t1 --> f_g1
  f_g1 -->|"Yes"| o_t2
  o_t2 --> f_g2
  f_g1 -->|"No"| f_g2
  f_g2 -->|"Yes"| f_t2
  f_g2 -->|"No"| f_rej
  f_t2 --> f_e1
  f_c4 --> f_t4
  f_t4 --> f_t5
  f_t5 --> f_end
  o_c3 --> o_g
  o_g -->|"Yes"| o_t4
  o_t4 --> o_end
  o_g -->|"No"| o_no
  d_c0 --> d_t0
  d_t0 --> d_e0
  d_timer --> d_t1
  d_t1 --> d_t2
  d_t2 --> d_t3
  d_t3 --> d_g1
  d_g1 -->|"Matched / in transit"| d_t4
  d_g1 -->|"Exception"| a_t1
  a_t1 --> a_t2
  a_t2 --> a_t3
  a_t3 --> a_c1
  a_c1 --> a_t4
  a_t4 --> a_c2
  a_c2 --> a_t5
  d_t4 --> d_t5
  a_t5 --> d_t5
  d_t5 --> a_t6
  a_t6 --> a_end
  p_start --> p_t1
  p_t1 --> p_c1
  p_c1 --> p_t3
  p_t3 --> p_c2
  p_c2 --> p_t4
  p_t4 --> p_t5
  p_t5 --> p_t6
  p_t6 --> p_end
  q_start --> q_t1
  q_t1 --> q_g
  q_g -->|"Yes"| q_t2
  q_t2 --> q_end
  q_g -->|"No"| q_rej
  b_start --> b_t1
  b_t1 --> b_t2
  b_t2 --> b_end
  r_start --> r_t1
  r_t1 --> r_end
  P_buyer -.->|"Order + payment"| p_start
  p_t1 -.->|"New order"| s_start
  s_t2 -.->|"Parcel"| p_c1
  p_t3 -.->|"Parcel delivered"| P_buyer
  p_t4 -.->|"Withheld VAT 1% + PIT 0.5%"| P_tax
  f_t5 -.->|"Tax declaration"| P_tax
  o_t0 -.->|"Consent"| d_c0
  p_t5 -.->|"Net payout"| b_start
  p_t6 -.->|"Order-level data"| d_t1
  b_t2 -.->|"Bank feed"| d_t1
  a_t3 -.->|"Proposal + evidence pack"| f_c1
  f_t2 -.->|"Decision, approvers, reference"| a_c1
  f_rej -.-> a_c1
  f_t2 -.->|"Evidenced claim (buyer data masked)"| q_start
  q_t2 -.->|"Outcome"| a_c2
  a_t6 -.->|"Verified revenue"| f_c4
  a_t6 -.->|"Merchant view"| o_c3
  o_t4 -.->|"Consent record + verified revenue"| r_start
```

## 3. COD: As-Is

*Diagram: COD As-Is: cash on delivery through a carrier (GHN, GHTK, J&T, Viettel Post)*

**Participants (pools and lanes)**

- **Buyer (online shopper)** (collapsed: shown only by its messages)
- **Merchant: household business or SME**: Shop staff; Owner / accountant
- **Carrier (GHN, GHTK, J&T, Viettel Post)**
- **VPBank (merchant’s bank)**
- **Tax authority (local tax office, eTax portal)** (collapsed: shown only by its messages)

**Steps by stage**

| # | Stage | Who (pool / lane) | Step | BPMN element |
|---|---|---|---|---|
| 1 | 1. Sell and collect | Merchant / Shop staff | Order via website, Facebook or Zalo | Message Start event |
| 2 | 1. Sell and collect | Merchant / Shop staff | Enter order in Sapo / KiotViet or a sheet | User task |
| 3 | 1. Sell and collect | Merchant / Shop staff | Create waybill with COD amount | Send task |
| 4 | 1. Sell and collect | Merchant / Shop staff | Hand parcel to courier | Send task |
| 5 | 1. Sell and collect | Carrier | Pickup request | Message Start event |
| 6 | 1. Sell and collect | Carrier | Pick up parcel | Receive task |
| 7 | 1. Sell and collect | Carrier | Deliver and collect cash from buyer | Send task |
| 8 | 1. Sell and collect | Carrier | Delivered? | Decision |
| 9 | 2. Daily close | Merchant / Shop staff | Check delivery status in carrier app | Manual task |
| 10 | 2. Daily close | Merchant / Owner / accountant | Check COD balance on carrier portal | Manual task |
| 11 | 2. Daily close | Merchant / Owner / accountant | NEOBiz alert: COD remittance credited | Wait for message |
| 12 | 2. Daily close | Carrier | Return parcel to shop | Task |
| 13 | 2. Daily close | Carrier | Courier hands cash to hub | Task |
| 14 | 2. Daily close | Carrier | Returned | End event |
| 15 | 2. Daily close | Carrier | Hold COD; deduct shipping and COD fee | Service task (automated) |
| 16 | 2. Daily close | Carrier | Remittance cycle (daily to weekly) | Timer |
| 17 | 2. Daily close | Carrier | Transfer net COD to shop’s bank account | Send task |
| 18 | 2. Daily close | Carrier | Send COD sheet (bảng kê đối soát) | Send task |
| 19 | 2. Daily close | VPBank | Incoming interbank transfer (Napas 247 / CITAD) | Message Start event |
| 20 | 2. Daily close | VPBank | Credit merchant’s VPBank account | Service task (automated) |
| 21 | 2. Daily close | VPBank | Push balance alert (NEOBiz / NEO app) | Send task |
| 22 | 2. Daily close | VPBank | Provide e-statement | Service task (automated) |
| 23 | 3. Reconcile | Merchant / Owner / accountant | Download COD sheet and VPBank statement | User task |
| 24 | 3. Reconcile | Merchant / Owner / accountant | Match waybills and remittances in Excel | User task |
| 25 | 4. Detect differences | Merchant / Owner / accountant | All COD remitted, net of fee? | Decision |
| 26 | 5. Find the cause | Merchant / Shop staff | List delivered but unpaid waybills | User task |
| 27 | 5. Find the cause | Merchant / Owner / accountant | Call or Zalo the carrier account rep | Send task |
| 28 | 5. Find the cause | Merchant / Owner / accountant | Carrier reply | Wait for message |
| 29 | 5. Find the cause | Carrier | Shop query | Message Start event |
| 30 | 5. Find the cause | Carrier | Check hub records and reply | Send task |
| 31 | 6. Remediate | Merchant / Shop staff | Send unpaid list, ask to remit | Send task |
| 32 | 6. Remediate | Carrier | Unpaid list received | Message Start event |
| 33 | 7. Track and close | Merchant / Owner / accountant | Chase the rep again by phone | User task |
| 34 | 7. Track and close | Merchant / Owner / accountant | Remittance notice | Wait for message |
| 35 | 7. Track and close | Merchant / Owner / accountant | Money received? | Decision |
| 36 | 7. Track and close | Merchant / Owner / accountant | Stop chasing, write off silently | Manual task |
| 37 | 7. Track and close | Merchant / Owner / accountant | Merge paths | Decision |
| 38 | 7. Track and close | Carrier | List accepted? | Decision |
| 39 | 7. Track and close | Carrier | Disputed | End event |
| 40 | 7. Track and close | Carrier | Remit in a later cycle | Send task |
| 41 | 8. Report and tax | Merchant / Owner / accountant | Book revenue at delivery | User task |
| 42 | 8. Report and tax | Merchant / Owner / accountant | Issue e-invoices and declare tax | Send task |
| 43 | 8. Report and tax | Merchant / Owner / accountant | Period closed | End event |

**Decisions**

- **#8 Delivered?** “Yes” → Courier hands cash to hub (#13); “No” → Return parcel to shop (#12)
- **#25 All COD remitted, net of fee?** “No” → List delivered but unpaid waybills (#26); “Yes: no action” → Decision (#37)
- **#35 Money received?** “Yes” → Decision (#37); “No” → Stop chasing, write off silently (#36)
- **#37 ** “next” → Book revenue at delivery (#41)
- **#38 List accepted?** “Yes” → Remit in a later cycle (#40); “No” → Disputed (#39)

**Messages between participants**

| From | To | Message |
|---|---|---|
| Buyer (online shopper) | Merchant: Order via website, Facebook or Zalo | Order (pay on delivery) |
| Merchant: Create waybill with COD amount | Carrier: Pickup request | Waybill |
| Merchant: Hand parcel to courier | Carrier: Pick up parcel | Parcel |
| Carrier: Deliver and collect cash from buyer | Buyer (online shopper) | Parcel / cash |
| Carrier: Transfer net COD to shop’s bank account | VPBank: Incoming interbank transfer (Napas 247 / CITAD) | Net COD transfer |
| Carrier: Send COD sheet (bảng kê đối soát) | Merchant: Download COD sheet and VPBank statement | Reconciliation sheet |
| VPBank: Push balance alert (NEOBiz / NEO app) | Merchant: NEOBiz alert: COD remittance credited | Balance alert |
| Merchant: Call or Zalo the carrier account rep | Carrier: Shop query | Query |
| Carrier: Check hub records and reply | Merchant: Carrier reply | Reply |
| Merchant: Send unpaid list, ask to remit | Carrier: Unpaid list received | Unpaid list |
| Carrier: Remit in a later cycle | Merchant: Remittance notice | Remittance notice |
| Merchant: Issue e-invoices and declare tax | Tax authority (local tax office, eTax portal) | Tax declaration |

**Notes on the diagram**

- ⚠ 1. Waybill number is not linked to the order in sales software *(attached to: Create waybill with COD amount)*
- ⚠ 2. Delivered is not paid: cash stays with the carrier for days *(attached to: Check COD balance on carrier portal)*
- Carriers are not licensed payment intermediaries: COD cash is protected only by the shipping contract. *(attached to: Hold COD; deduct shipping and COD fee)*
- VPBank sees one lump-sum credit from the carrier, with no waybill list. The RM cannot see overdue COD. *(attached to: Credit merchant’s VPBank account)*
- ⚠ 3. One remittance covers many waybills; returns mixed in *(attached to: Match waybills and remittances in Excel)*
- ⚠ 4. No due date per waybill, so overdue cash goes unnoticed *(attached to: All COD remitted, net of fee?)*
- ⚠ 5. Depends on one rep and chat history *(attached to: Call or Zalo the carrier account rep)*
- ⚠ 6. Full COD claimed instead of net after the carrier fee *(attached to: Send unpaid list, ask to remit)*
- ⚠ 7. Chasing stops once partly paid *(attached to: Chase the rep again by phone)*
- ⚠ 8. Uncollected COD and carrier fees not booked: revenue and VAT overstated *(attached to: Book revenue at delivery)*

**Flowchart** (Mermaid; solid = sequence flow, dotted = message)

```mermaid
flowchart LR
  P_buyer[["Buyer (online shopper)"]]
  subgraph P_merchant_g["Merchant: household business or SME"]
    direction LR
    m_start(["1. Order via website, Facebook or Zalo"])
    m_t1["2. Enter order in Sapo / KiotViet or a sheet"]
    m_t2["3. Create waybill with COD amount"]
    m_t2b["4. Hand parcel to courier"]
    m_t3["9. Check delivery status in carrier app"]
    m_t4["10. Check COD balance on carrier portal"]
    m_c1(["11. NEOBiz alert: COD remittance credited"])
    m_t5["23. Download COD sheet and VPBank statement"]
    m_t6["24. Match waybills and remittances in Excel"]
    m_g1{"25. All COD remitted, net of fee?"}
    m_t8["26. List delivered but unpaid waybills"]
    m_t9["27. Call or Zalo the carrier account rep"]
    m_c2(["28. Carrier reply"])
    m_t10["31. Send unpaid list, ask to remit"]
    m_t11["33. Chase the rep again by phone"]
    m_c3(["34. Remittance notice"])
    m_g2{"35. Money received?"}
    m_t12["36. Stop chasing, write off silently"]
    m_g3{"37. Decision"}
    m_t13["41. Book revenue at delivery"]
    m_t14["42. Issue e-invoices and declare tax"]
    m_end(["43. Period closed"])
  end
  subgraph P_car_g["Carrier (GHN, GHTK, J&T, Viettel Post)"]
    direction LR
    c_start(["5. Pickup request"])
    c_t1["6. Pick up parcel"]
    c_t2["7. Deliver and collect cash from buyer"]
    c_g1{"8. Delivered?"}
    c_t3["12. Return parcel to shop"]
    c_t4["13. Courier hands cash to hub"]
    c_end2(["14. Returned"])
    c_t5["15. Hold COD; deduct shipping and COD fee"]
    c_c1(["16. Remittance cycle (daily to weekly)"])
    c_t6["17. Transfer net COD to shop’s bank account"]
    c_t7["18. Send COD sheet (bảng kê đối soát)"]
    c_end(["End"])
    c2_start(["29. Shop query"])
    c2_t["30. Check hub records and reply"]
    c2_end(["End"])
    c3_start(["32. Unpaid list received"])
    c3_g{"38. List accepted?"}
    c3_rej(["39. Disputed"])
    c3_t["40. Remit in a later cycle"]
    c3_end(["End"])
  end
  subgraph P_vpb_g["VPBank (merchant’s bank)"]
    direction LR
    b_start(["19. Incoming interbank transfer (Napas 247 / CITAD)"])
    b_t1["20. Credit merchant’s VPBank account"]
    b_t2["21. Push balance alert (NEOBiz / NEO app)"]
    b_t3["22. Provide e-statement"]
    b_end(["End"])
  end
  P_tax[["Tax authority (local tax office, eTax portal)"]]
  m_start --> m_t1
  m_t1 --> m_t2
  m_t2 --> m_t2b
  m_t2b --> m_t3
  m_t3 --> m_t4
  m_t4 --> m_c1
  m_c1 --> m_t5
  m_t5 --> m_t6
  m_t6 --> m_g1
  m_t8 --> m_t9
  m_t9 --> m_c2
  m_c2 --> m_t10
  m_t10 --> m_t11
  m_t11 --> m_c3
  m_c3 --> m_g2
  m_g3 --> m_t13
  m_t13 --> m_t14
  m_t14 --> m_end
  m_g1 -->|"No"| m_t8
  m_g2 -->|"Yes"| m_g3
  m_g2 -->|"No"| m_t12
  m_t12 --> m_g3
  m_g1 -->|"Yes: no action"| m_g3
  c_start --> c_t1
  c_t1 --> c_t2
  c_t2 --> c_g1
  c_t4 --> c_t5
  c_t5 --> c_c1
  c_c1 --> c_t6
  c_t6 --> c_t7
  c_t7 --> c_end
  c_t3 --> c_end2
  c_g1 -->|"Yes"| c_t4
  c_g1 -->|"No"| c_t3
  c2_start --> c2_t
  c2_t --> c2_end
  c3_start --> c3_g
  c3_g -->|"Yes"| c3_t
  c3_t --> c3_end
  c3_g -->|"No"| c3_rej
  b_start --> b_t1
  b_t1 --> b_t2
  b_t2 --> b_t3
  b_t3 --> b_end
  P_buyer -.->|"Order (pay on delivery)"| m_start
  m_t2 -.->|"Waybill"| c_start
  m_t2b -.->|"Parcel"| c_t1
  c_t2 -.->|"Parcel / cash"| P_buyer
  c_t6 -.->|"Net COD transfer"| b_start
  c_t7 -.->|"Reconciliation sheet"| m_t5
  b_t2 -.->|"Balance alert"| m_c1
  m_t9 -.->|"Query"| c2_start
  c2_t -.->|"Reply"| m_c2
  m_t10 -.->|"Unpaid list"| c3_start
  c3_t -.->|"Remittance notice"| m_c3
  m_t14 -.->|"Tax declaration"| P_tax
```

## 4. COD: To-Be

*Diagram: COD To-Be with the AI revenue assurance agent*

**Participants (pools and lanes)**

- **Buyer (online shopper)** (collapsed: shown only by its messages)
- **Merchant: household business or SME**: Shop staff; Accountant (maker, approver 1); Owner (second approver, consent)
- **AI revenue assurance platform (offered by VPBank)**: Data and rules engine; AI agent
- **Carrier (GHN, GHTK, J&T, Viettel Post)**
- **VPBank**: Accounts and payments; RM / merchant services
- **Tax authority (local tax office, eTax portal)** (collapsed: shown only by its messages)

**Steps by stage**

| # | Stage | Who (pool / lane) | Step | BPMN element |
|---|---|---|---|---|
| 1 | 1. Sell and collect | Merchant / Shop staff | Order via website, Facebook or Zalo | Message Start event |
| 2 | 1. Sell and collect | Merchant / Shop staff | Enter order, create waybill with COD amount | Send task |
| 3 | 1. Sell and collect | Merchant / Shop staff | Hand parcel to courier | Send task |
| 4 | 1. Sell and collect | Merchant / Owner | Onboarding | Start event |
| 5 | 1. Sell and collect | Merchant / Owner | Link sources; consent to data sharing (per source) | Send task |
| 6 | 1. Sell and collect | AI revenue assurance platform / Data and rules engine | Consent received | Message Start event |
| 7 | 1. Sell and collect | AI revenue assurance platform / Data and rules engine | Record consent; connect APIs per merchant | Service task (automated) |
| 8 | 1. Sell and collect | Carrier | Pickup request | Message Start event |
| 9 | 1. Sell and collect | Carrier | Pick up parcel | Receive task |
| 10 | 1. Sell and collect | Carrier | Deliver and collect cash from buyer | Send task |
| 11 | 1. Sell and collect | Carrier | Delivered? | Decision |
| 12 | 1. Sell and collect | Carrier | Return parcel to shop | Task |
| 13 | 1. Sell and collect | Carrier | Hold COD; deduct shipping and COD fee | Service task (automated) |
| 14 | 1. Sell and collect | Carrier | Returned | End event |
| 15 | 1. Sell and collect | Carrier | On remittance cycle: transfer net COD | Send task |
| 16 | 1. Sell and collect | VPBank / Accounts and payments | Incoming transfer (Napas 247 / CITAD) | Message Start event |
| 17 | 2. Daily close | AI revenue assurance platform / Data and rules engine | Daily run (e.g. 06:00) | Timer Start event |
| 18 | 2. Daily close | AI revenue assurance platform / Data and rules engine | Ingest orders, settlements, bank feed, books; mask buyer data | Service task (automated) |
| 19 | 2. Daily close | AI revenue assurance platform / Data and rules engine | Forecast: contractual net and expected payout date per order | Business-rule task |
| 20 | 2. Daily close | Carrier | Share waybill and COD sheet (API / export) | Send task |
| 21 | 2. Daily close | VPBank / Accounts and payments | Credit merchant’s account | Service task (automated) |
| 22 | 2. Daily close | VPBank / Accounts and payments | NEOBiz alert + transaction feed to the platform (API) | Send task |
| 23 | 3. Reconcile | AI revenue assurance platform / Data and rules engine | Match order, payment, settlement, bank and book records | Service task (automated) |
| 24 | 4. Detect differences | AI revenue assurance platform / Data and rules engine | Result per order? | Decision |
| 25 | 5. Find the cause | AI revenue assurance platform / Data and rules engine | Label matched or in transit; no chase, re-check next run | Task |
| 26 | 5. Find the cause | AI revenue assurance platform / AI agent | Evaluate: assign root cause, size open exposure | Service task (automated) |
| 27 | 5. Find the cause | AI revenue assurance platform / AI agent | Explain the finding with its source records | Service task (automated) |
| 28 | 6. Remediate | Merchant / Accountant | Proposal received | Wait for message |
| 29 | 6. Remediate | Merchant / Accountant | Review evidence; approve or reject (named) | User task |
| 30 | 6. Remediate | Merchant / Accountant | Over VND 1,000,000 or changes the books? | Decision |
| 31 | 6. Remediate | Merchant / Accountant | Approved? | Decision |
| 32 | 6. Remediate | Merchant / Accountant | Rejected; reason logged | Message End event |
| 33 | 6. Remediate | Merchant / Accountant | Human executes: claim, refund or journal entry | Send task |
| 34 | 6. Remediate | Merchant / Owner | Second named approval | User task |
| 35 | 6. Remediate | AI revenue assurance platform / AI agent | Recommend action, owner, approval path, evidence; customer money first | Send task |
| 36 | 6. Remediate | Carrier | Evidenced claim received | Message Start event |
| 37 | 7. Track and close | AI revenue assurance platform / AI agent | Decision and execution recorded | Wait for message |
| 38 | 7. Track and close | AI revenue assurance platform / AI agent | Track deadline and recovery; remind; early warning | Service task (automated) |
| 39 | 7. Track and close | AI revenue assurance platform / AI agent | Partner outcome or bank credit | Wait for message |
| 40 | 7. Track and close | AI revenue assurance platform / AI agent | Verify money against bank credit; close or escalate | Service task (automated) |
| 41 | 7. Track and close | Carrier | Review claim and evidence | User task |
| 42 | 7. Track and close | Carrier | Accepted? | Decision |
| 43 | 7. Track and close | Carrier | Rejected with reason | End event |
| 44 | 7. Track and close | Carrier | Remit unpaid net COD | Send task |
| 45 | 8. Report and tax | Merchant / Accountant | Verified revenue report | Wait for message |
| 46 | 8. Report and tax | Merchant / Accountant | Book verified revenue, fees and VAT | User task |
| 47 | 8. Report and tax | Merchant / Accountant | Issue e-invoices and declare tax | Send task |
| 48 | 8. Report and tax | Merchant / Accountant | Period closed | End event |
| 49 | 8. Report and tax | Merchant / Owner | Merchant view and channel advice | Wait for message |
| 50 | 8. Report and tax | Merchant / Owner | Use verified revenue for financing? | Decision |
| 51 | 8. Report and tax | Merchant / Owner | Not shared | End event |
| 52 | 8. Report and tax | Merchant / Owner | Record consent: scope, purpose, expiry | Send task |
| 53 | 8. Report and tax | AI revenue assurance platform / Data and rules engine | Analyze: KPIs per channel; split sales from non-sales credits | Service task (automated) |
| 54 | 8. Report and tax | AI revenue assurance platform / AI agent | Recommend channel: keep, change, add or drop (+ VPBank option) | Send task |
| 55 | 8. Report and tax | VPBank / RM / merchant services | Consent and verified revenue received | Message Start event |
| 56 | 8. Report and tax | VPBank / RM / merchant services | Offer payout advance or overdraft (roadmap) | User task |

**Decisions**

- **#11 Delivered?** “Yes” → Hold COD; deduct shipping and COD fee (#13); “No” → Return parcel to shop (#12)
- **#24 Result per order?** “Matched / in transit” → Label matched or in transit; no chase, re-check next run (#25); “Exception” → Evaluate: assign root cause, size open exposure (#26)
- **#30 Over VND 1,000,000 or changes the books?** “Yes” → Second named approval (#34); “No” → Approved? (#31)
- **#31 Approved?** “Yes” → Human executes: claim, refund or journal entry (#33); “No” → Rejected; reason logged (#32)
- **#42 Accepted?** “Yes” → Remit unpaid net COD (#44); “No” → Rejected with reason (#43)
- **#50 Use verified revenue for financing?** “Yes” → Record consent: scope, purpose, expiry (#52); “No” → Not shared (#51)

**Messages between participants**

| From | To | Message |
|---|---|---|
| Buyer (online shopper) | Merchant: Order via website, Facebook or Zalo | Order (pay on delivery) |
| Merchant: Enter order, create waybill with COD amount | Carrier: Pickup request | Waybill |
| Merchant: Hand parcel to courier | Carrier: Pick up parcel | Parcel |
| Carrier: Deliver and collect cash from buyer | Buyer (online shopper) | Parcel / cash |
| Merchant: Issue e-invoices and declare tax | Tax authority (local tax office, eTax portal) | Tax declaration |
| Merchant: Link sources; consent to data sharing (per source) | AI revenue assurance platform: Consent received | Consent |
| Carrier: On remittance cycle: transfer net COD | VPBank: Incoming transfer (Napas 247 / CITAD) | Net COD |
| Carrier: Share waybill and COD sheet (API / export) | AI revenue assurance platform: Ingest orders, settlements, bank feed, books; mask buyer data | Order-level data |
| VPBank: NEOBiz alert + transaction feed to the platform (API) | AI revenue assurance platform: Ingest orders, settlements, bank feed, books; mask buyer data | Bank feed |
| AI revenue assurance platform: Recommend action, owner, approval path, evidence; customer money first | Merchant: Proposal received | Proposal + evidence pack |
| Merchant: Human executes: claim, refund or journal entry | AI revenue assurance platform: Decision and execution recorded | Decision, approvers, reference |
| Merchant: Rejected; reason logged | AI revenue assurance platform: Decision and execution recorded | (rejection notice) |
| Merchant: Human executes: claim, refund or journal entry | Carrier: Evidenced claim received | Evidenced claim (buyer data masked) |
| Carrier: Remit unpaid net COD | AI revenue assurance platform: Partner outcome or bank credit | Outcome |
| AI revenue assurance platform: Recommend channel: keep, change, add or drop (+ VPBank option) | Merchant: Verified revenue report | Verified revenue |
| AI revenue assurance platform: Recommend channel: keep, change, add or drop (+ VPBank option) | Merchant: Merchant view and channel advice | Merchant view |
| Merchant: Record consent: scope, purpose, expiry | VPBank: Consent and verified revenue received | Consent record + verified revenue |

**Data stores**

- Forecast: contractual net and expected payout date per order reads *Contracts, calendar, root-cause catalogue*
- Evaluate: assign root cause, size open exposure reads *Contracts, calendar, root-cause catalogue*
- Evaluate: assign root cause, size open exposure writes to *Audit trail*
- Decision and execution recorded writes to *Audit trail*
- Verify money against bank credit; close or escalate writes to *Audit trail*

**Notes on the diagram**

- 🛡 Buyer personal data masked before the AI, in logs and in claims; each merchant’s data kept separate. *(attached to: Ingest orders, settlements, bank feed, books; mask buyer data)*
- 🛡 A named approval for every action; a second named approver above VND 1,000,000 or for any book change. *(attached to: Second named approval)*
- No action, no chase: COD still inside 7 business days from the order plus 1 day of grace. *(attached to: Label matched or in transit; no chase, re-check next run)*
- 🛡 The agent proposes only. It never executes refunds, chargeback responses, journal entries, write-offs or claims. *(attached to: Recommend action, owner, approval path, evidence; customer money first)*
- 🛡 Audit trail links each finding and action to its source records and approvers. *(attached to: Audit trail)*
- Early warning for overdue COD: carriers are not licensed payment intermediaries. Claim the net after the carrier fee. *(attached to: Track deadline and recovery; remind; early warning)*
- 🛡 The merchant’s consent is recorded before verified revenue is used for financing or any other purpose. *(attached to: Use verified revenue for financing?)*

**Flowchart** (Mermaid; solid = sequence flow, dotted = message)

```mermaid
flowchart LR
  P_buyer[["Buyer (online shopper)"]]
  subgraph P_merchant_g["Merchant: household business or SME"]
    direction LR
    s_start(["1. Order via website, Facebook or Zalo"])
    o_start(["4. Onboarding"])
    s_t1["2. Enter order, create waybill with COD amount"]
    o_t0["5. Link sources; consent to data sharing (per source)"]
    s_t2["3. Hand parcel to courier"]
    o_e0(["End"])
    s_end(["End"])
    f_c1(["28. Proposal received"])
    f_t1["29. Review evidence; approve or reject (named)"]
    f_g1{"30. Over VND 1,000,000 or changes the books?"}
    o_t2["34. Second named approval"]
    f_g2{"31. Approved?"}
    f_rej(["32. Rejected; reason logged"])
    f_t2["33. Human executes: claim, refund or journal entry"]
    f_e1(["End"])
    f_c4(["45. Verified revenue report"])
    f_t4["46. Book verified revenue, fees and VAT"]
    o_c3(["49. Merchant view and channel advice"])
    f_t5["47. Issue e-invoices and declare tax"]
    o_g{"50. Use verified revenue for financing?"}
    o_no(["51. Not shared"])
    f_end(["48. Period closed"])
    o_t4["52. Record consent: scope, purpose, expiry"]
    o_end(["End"])
  end
  subgraph P_ai_g["AI revenue assurance platform (offered by VPBank)"]
    direction LR
    d_c0(["6. Consent received"])
    d_t0["7. Record consent; connect APIs per merchant"]
    d_e0(["End"])
    d_timer(["17. Daily run (e.g. 06:00)"])
    d_t1["18. Ingest orders, settlements, bank feed, books; mask buyer data"]
    d_t2["19. Forecast: contractual net and expected payout date per order"]
    ds_ref[("Contracts, calendar, root-cause catalogue")]
    d_t3["23. Match order, payment, settlement, bank and book records"]
    d_g1{"24. Result per order?"}
    d_t4["25. Label matched or in transit; no chase, re-check next run"]
    a_t1["26. Evaluate: assign root cause, size open exposure"]
    a_t2["27. Explain the finding with its source records"]
    a_t3["35. Recommend action, owner, approval path, evidence; customer money first"]
    ds_audit[("Audit trail")]
    a_c1(["37. Decision and execution recorded"])
    a_t4["38. Track deadline and recovery; remind; early warning"]
    a_c2(["39. Partner outcome or bank credit"])
    a_t5["40. Verify money against bank credit; close or escalate"]
    d_t5["53. Analyze: KPIs per channel; split sales from non-sales credits"]
    a_t6["54. Recommend channel: keep, change, add or drop (+ VPBank option)"]
    a_end(["End"])
  end
  subgraph P_car_g["Carrier (GHN, GHTK, J&T, Viettel Post)"]
    direction LR
    p_start(["8. Pickup request"])
    p_c1["9. Pick up parcel"]
    p_t3["10. Deliver and collect cash from buyer"]
    p_g0{"11. Delivered?"}
    p_ret["12. Return parcel to shop"]
    p_t4["13. Hold COD; deduct shipping and COD fee"]
    p_rete(["14. Returned"])
    p_t5["15. On remittance cycle: transfer net COD"]
    p_t6["20. Share waybill and COD sheet (API / export)"]
    p_end(["End"])
    q_start(["36. Evidenced claim received"])
    q_t1["41. Review claim and evidence"]
    q_g{"42. Accepted?"}
    q_rej(["43. Rejected with reason"])
    q_t2["44. Remit unpaid net COD"]
    q_end(["End"])
  end
  subgraph P_vpb_g["VPBank"]
    direction LR
    b_start(["16. Incoming transfer (Napas 247 / CITAD)"])
    b_t1["21. Credit merchant’s account"]
    b_t2["22. NEOBiz alert + transaction feed to the platform (API)"]
    b_end(["End"])
    r_start(["55. Consent and verified revenue received"])
    r_t1["56. Offer payout advance or overdraft (roadmap)"]
    r_end(["End"])
  end
  P_tax[["Tax authority (local tax office, eTax portal)"]]
  s_start --> s_t1
  s_t1 --> s_t2
  s_t2 --> s_end
  o_start --> o_t0
  o_t0 --> o_e0
  f_c1 --> f_t1
  f_t1 --> f_g1
  f_g1 -->|"Yes"| o_t2
  o_t2 --> f_g2
  f_g1 -->|"No"| f_g2
  f_g2 -->|"Yes"| f_t2
  f_g2 -->|"No"| f_rej
  f_t2 --> f_e1
  f_c4 --> f_t4
  f_t4 --> f_t5
  f_t5 --> f_end
  o_c3 --> o_g
  o_g -->|"Yes"| o_t4
  o_t4 --> o_end
  o_g -->|"No"| o_no
  d_c0 --> d_t0
  d_t0 --> d_e0
  d_timer --> d_t1
  d_t1 --> d_t2
  d_t2 --> d_t3
  d_t3 --> d_g1
  d_g1 -->|"Matched / in transit"| d_t4
  d_g1 -->|"Exception"| a_t1
  a_t1 --> a_t2
  a_t2 --> a_t3
  a_t3 --> a_c1
  a_c1 --> a_t4
  a_t4 --> a_c2
  a_c2 --> a_t5
  d_t4 --> d_t5
  a_t5 --> d_t5
  d_t5 --> a_t6
  a_t6 --> a_end
  p_g0 -->|"Yes"| p_t4
  p_g0 -->|"No"| p_ret
  p_ret --> p_rete
  p_t4 --> p_t5
  p_t5 --> p_t6
  p_start --> p_c1
  p_c1 --> p_t3
  p_t3 --> p_g0
  p_t6 --> p_end
  q_start --> q_t1
  q_t1 --> q_g
  q_g -->|"Yes"| q_t2
  q_t2 --> q_end
  q_g -->|"No"| q_rej
  b_start --> b_t1
  b_t1 --> b_t2
  b_t2 --> b_end
  r_start --> r_t1
  r_t1 --> r_end
  P_buyer -.->|"Order (pay on delivery)"| s_start
  s_t1 -.->|"Waybill"| p_start
  s_t2 -.->|"Parcel"| p_c1
  p_t3 -.->|"Parcel / cash"| P_buyer
  f_t5 -.->|"Tax declaration"| P_tax
  o_t0 -.->|"Consent"| d_c0
  p_t5 -.->|"Net COD"| b_start
  p_t6 -.->|"Order-level data"| d_t1
  b_t2 -.->|"Bank feed"| d_t1
  a_t3 -.->|"Proposal + evidence pack"| f_c1
  f_t2 -.->|"Decision, approvers, reference"| a_c1
  f_rej -.-> a_c1
  f_t2 -.->|"Evidenced claim (buyer data masked)"| q_start
  q_t2 -.->|"Outcome"| a_c2
  a_t6 -.->|"Verified revenue"| f_c4
  a_t6 -.->|"Merchant view"| o_c3
  o_t4 -.->|"Consent record + verified revenue"| r_start
```

## 5. What changes from As-Is to To-Be

**Who does what**

| | As-Is | To-Be |
|---|---|---|
| Collecting data | Staff export statements and check the bank app by hand | The AI platform pulls orders, platform or carrier statements and the VPBank feed every day, and masks buyer data on the way in |
| Knowing what should arrive | Nobody sets an expected amount or due date per order or waybill | **Forecast:** contractual net and expected payout date per order, from contracts and the payout calendar |
| Matching | Excel, often one lump-sum credit against many orders | **Analyze:** automatic matching of order, payment, settlement, bank and book records |
| Finding the cause | Tickets to platform support, or calls and Zalo chats with the carrier rep | **Evaluate:** root cause from a catalogue, with the money at risk |
| Fixing | Appeals and chases by hand, sometimes for the wrong amount, dependent on one person | **Recommend:** action, owner, approval path and evidence, customer money first. A named person approves and executes |
| Following up | Chasing stops once partly paid | The AI tracks deadlines and recovery, warns early, and closes only when the money is seen in the bank |
| Reporting and tax | Net payout or uncollected COD booked as revenue, so revenue and the VAT base are wrong | Verified revenue with non-sales credits split out, for booking and the tax declaration, plus channel advice |
| Financing | VPBank sees lump sums only | With the owner's recorded consent, verified revenue can support a payout advance or overdraft (roadmap) |

**Where the 6.2 capabilities sit**

- **Analyze:** match records (stage 3) and KPIs per channel (stage 8).
- **Forecast:** expected net and payout date per order or waybill (stage 2).
- **Evaluate:** root cause and open exposure (stage 5).
- **Recommend:** action proposal (stage 6) and channel recommendation (stage 8).

**Where the 6.4 protections sit**

1. *The agent proposes but never executes refunds, chargeback responses, journal entries, write-offs or claims.* The AI only sends a proposal. The accountant executes the claim, refund or journal entry.
2. *A named human approval for every action, and a second named approver above VND 1,000,000 or for any change to the books.* The accountant approves each action by name. A decision sends larger amounts and book changes to the owner as the second named approver. Rejections end with the reason logged.
3. *An audit trail linking each finding and action to its source records and approvers.* The evaluation, the decision and execution record, and the verification all write to the Audit trail data store.
4. *Merchant consent recorded before verified revenue is used for financing or any other purpose.* Consent is given per data source at onboarding, and again (scope, purpose, expiry) before verified revenue goes to VPBank.
5. *Buyer personal data masked; one merchant's data never shown to another.* Data is masked at ingestion, in logs and in claims sent to the partner; each merchant's data is kept separate.

**Assumptions**

- The owner is the second named approver and gives consent; the accountant is the maker and first approver.
- The VPBank financing offer is a roadmap item, not part of the MVP.
- 1 business day of grace after the payout window before an item counts as late (cut-off 2 Dec 2026 in the dataset).
