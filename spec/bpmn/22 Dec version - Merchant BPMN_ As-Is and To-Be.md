# Merchant order-to-cash in BPMN

Current and future state of a merchant’s marketplace and cash-on-delivery sales in Vietnam, drawn in standard BPMN 2.0 across the 8 stages of the case study.

View

Channel

Language

## Marketplace with the AI revenue assurance agent

Every day the platform checks that all data has arrived, forecasts what each order should pay and when, and matches order, settlement, wallet, bank and book records. Fixed rules classify differences; the AI agent only handles what rules cannot, explains, and drafts proposals. People approve and execute, every partner reply or silence is tracked, and a case closes only when the money is in or a write-off is approved.

Pools: Buyer, Merchant, AI platform (To-Be), partner, VPBank, Tax authority. Solid arrows: steps inside one party. Dashed arrows: messages between parties. Dash-dot boxes: the 8 stages. A pentagon gateway waits for whichever comes first, a reply or a deadline. ⚠ marks today’s difficulties; 🛡 marks the required user protections.

### Where AI acts (6.2 capabilities)

- **Forecast:** contractual net and expected payout date per order, from dated fee and tax tables and the holiday calendar (stage 2).
- **Evaluate:** check data is complete, match records many-to-many within a VND tolerance; label matched or in transit (no action); classify causes by rules, with the LLM only for what rules cannot classify, and mark “cause unknown” rather than guess (stages 2–5).
- **Recommend:** proportionate action, owner, approval path and evidence, customer money first; then a channel recommendation with the closest VPBank option (stages 6 and 8).
- **Analyze:** KPIs per merchant and channel: match rate, deductions and effective fee, settlement speed, unresolved differences, exposure and ageing; sales split from non-sales credits (stage 8).

### Where people decide (6.4 protections)

- **Proposes, never executes:** the agent sends proposals; the accountant executes claims, refunds, entries and write-offs after a fresh re-check.
- **Named approvals:** “A named human approval for every action, and a second named approver for any action above VND 1,000,000 or any change to the books (sandbox control).” The first approver decides first; the limit applies to each action on its own. Write-offs and period entries count as changes to the books. With no accountant, the owner gives all the approvals.
- **Audit trail:** append-only: findings, source records, decisions, approvers, actual amounts, and rule and prompt versions.
- **Consent:** per source at onboarding, can be withdrawn or expire; recorded again before verified revenue goes to VPBank. Without it the RM sees totals only.
- **Data protection:** buyer data masked on ingestion, in logs and in claims, which show only the fields needed as proof; each merchant’s data kept separate.

### Changed after the business review (16 Dec)

- **Partner replies:** accepted, partial or rejected all come back; no reply by the due date is reminded, then escalated to the owner, VPBank RM and partner support (review 1, 4).
- **Approval order:** the accountant decides first; a rejection ends the case before any threshold check (2).
- **Write-off and partial recovery:** partial recovery loops back to tracking; an unrecoverable remainder becomes a write-off proposal needing two approvals; money after a write-off reopens the case (3, 7).
- **COD dates and returns:** due date = order time, moved to the next business day if at or after 17:00 or on a day off, then + 7 business days (case Appendix A; matches all 146 shipments); returns expect zero COD and shipping plus return fees (5, 6).
- **Merchant data:** sales software, waybill numbers and books are synced as a source (8).
- **Tax:** withholding from a dated table by seller type and category, not a flat 1.5% (9).
- **Books:** period entries are approved by the owner before posting (10).
- **Deadlines:** the claim deadline is set at detection and drives the approval due date, with reminders (11).
- **Consent and thresholds:** consent withdrawal and expiry per source; the VND 1,000,000 limit applies per action as the BRD states; with no accountant, the owner takes the accountant’s steps and gives all the approvals (12–14).
- **Edge cases:** data-complete gate, “cause unknown” path, re-check before execution, rules first and LLM last.

Sources: case study Round 2 Topic 2 (sections 6.2, 6.4, Appendix C); Decree 117/2025/NĐ-CP on tax withholding by e-commerce platforms (from 1 Jul 2025); abolition of presumptive tax for household businesses from 2026; VPBank NEOBiz balance alerts. Fees and timings in the dataset are synthetic. Financing offers are a roadmap idea, not part of the MVP.