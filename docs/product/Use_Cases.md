# Use Cases and User Stories

AI Merchant Revenue Assurance Agent · Full Moon Squad · Draft, 16 December 2026

This document says who uses the app, what they need, and how we check that it works. It covers the four demo cases, the two merchant views and the "wait, no action" case.

Sources: official case (sections 6 and 7), BRD V1 (stories, rules, demo cases), BPMN To-Be, [Sequence Diagram V1](../tech/Sequence_Diagram.md) and the case dataset. All amounts are in VND. All merchants and orders are simulated. The cut-off is 23:59:59 on 02/12/2026, Vietnam time.

## Users

| User | What they do in the app |
|---|---|
| Accountant | Runs the reconciliation, checks the evidence, gives the first approval, records what was done outside the app |
| Owner | Gives the second approval when it is needed, reads the merchant view, decides on consent |
| VPBank relationship manager (RM) | Sees verified revenue only after the owner gives consent |

The AI explains and drafts. It never sets an amount, a date, a priority or a status, and it never carries out an action.

## User stories

US-01 to US-07 keep the numbers and meaning used in BRD V1. US-08 to US-10 are added here because the BRD has the requirement but no story for it.

| ID | As a | I want to | So that | Priority | BRD | Sequence |
|---|---|---|---|---|---|---|
| US-01 | Accountant | see the net amount and the payout date of every order | I do not calculate by hand or miss a due date | P0 | BR-01, BR-02 | 2 |
| US-02 | Accountant | see sales, fees, refunds and other bank credits separately | the books are right and revenue is not overstated | P1 | BR-03, BR-04, BR-15 | 2 |
| US-03 | Accountant | know which money is only on its way and which is overdue | I chase only when it is really late | P0 | BR-06 | 2 |
| US-04 | Accountant | open a case and get an explanation and a drafted claim with evidence | I do not search for evidence again | P0 | BR-05, BR-07, BR-09 | 3 |
| US-05 | Accountant | see customer money first | customers get back what is theirs | P0 | BR-08 | 2, 3 |
| US-06 | Owner | see how each channel performs and what to keep, change, add or drop | I choose channels using evidence | P1 | BR-13 | 6 |
| US-07 | Accountant or owner | approve or reject each action by name and see the history | nothing happens without a person deciding | P0 | BR-10, BR-11, BR-12 | 4 |
| US-08 | Accountant | see when a payment is linked to the wrong order | no customer is charged twice and no money is counted twice | P1 | BR-04 | 2, 3 |
| US-09 | Owner | decide if my verified revenue can be shared, for what and until when | my data is used only as I agreed | P1 | BR-14 | 6 |
| US-10 | Accountant | record what was done and follow the case until money or a refund is confirmed | a case is not closed on a promise | P2 | BPMN step 7 | 5 |

## Acceptance criteria

### US-01 Net amount and payout date

- **AC-01.1** Given an order with a confirmed payment or confirmed COD collection, when the reconciliation runs, then the app shows the contractual net, the payout date, the contract used and how the fee was calculated.
- **AC-01.2** Given the 50 orders in the practice set, when the rules run, then all 50 net amounts and payout dates are the same as the reference file.
- **AC-01.3** Given an order where the carrier has not confirmed collection, such as ORD-02400, then the payout date is shown as "not available" with the reason, and the order is never called overdue.
- **AC-01.4** Given an order with no valid contract, then only that order is marked DATA_MISSING and the other orders continue.

### US-02 Sales, fees and other credits

- **AC-02.1** Given a payout line, then sales, fees, commissions and refunds are shown separately.
- **AC-02.2** Given the bank statement of MCH-018, then the owner's capital top-up of 80,000,000 (BNK-000865), bank interest and account fees are kept apart from sales and are not linked to any order.
- **AC-02.3** Given a payout with no matching bank reference, then it is not matched from its description alone.

### US-03 On its way or overdue

- **AC-03.1** Given an unpaid order that is not past its payout date plus 1 business day, with no other confirmed problem, then the status is WAIT, the exposure is 0 and a review date is shown.
- **AC-03.2** Given a WAIT order, then the app offers no claim, sends no approval request and does not ask the AI to draft an action.
- **AC-03.3** Given a cut-off later than the payout date plus 1 business day and still no money, then the order becomes an exception with the overdue amount.

### US-04 Explanation and drafted action

- **AC-04.1** Given an exception, when the accountant opens it, then the app shows the root cause, amount, payout date, responsible team and the source record IDs.
- **AC-04.2** Given an AI explanation, then every amount equals the rule result and every statement has a source ID. If not, the AI text is not shown.
- **AC-04.3** Given the AI fails or gives no answer, then the rule result, status and priority stay the same, and the accountant can try again or write the action by hand.
- **AC-04.4** Given conflicting evidence that no rule can settle, then the status is NEEDS_REVIEW and the AI names the next record to check. It does not guess.

### US-05 Customer money first

- **AC-05.1** Given a duplicate payment or a cancelled order with no refund, then the case is P0 and appears above every P1 and P2 case, whatever the amount.
- **AC-05.2** Given MCH-011, then ORD-00373 and ORD-00700 (customer money) appear above ORD-00985, even though ORD-00985 has the largest amount, 1,723,585.
- **AC-05.3** Given a refund proposal, then the app has no button that sends the refund. It only records the decision.

### US-06 Merchant view and channel advice

- **AC-06.1** Given a merchant, then the owner sees for each channel: match rate, deductions and effective fee, payout speed, unresolved differences, open exposure and ageing.
- **AC-06.2** Given the recommendation, then each channel has one of keep, change, add or drop, with the reason and the measures behind it.
- **AC-06.3** Given a recommended or kept service that is not from VPBank, then the closest VPBank service is shown with a comparison and what would make it the better choice.
- **AC-06.4** Given there is no dated source for a VPBank fee or payout time, then it is shown as "not available". Fees from the dataset are never used for VPBank.

### US-07 Approval and history

- **AC-07.1** Given an action of 1,000,000 or less that does not change the books, then one named approver is enough.
- **AC-07.2** Given an action above 1,000,000, such as the claim for ORD-00985 (1,723,585), then it is not APPROVED until a second, different person approves.
- **AC-07.3** Given any change to the books, such as ORD-00315 (missing fee of 2,042), then two approvers are needed even though the amount is small.
- **AC-07.4** Given the same person tries to give both approvals, then the app refuses the second one.
- **AC-07.5** Given all approvals are in, then the app checks the case again. If the money has arrived, the action is CANCELLED and not APPROVED.
- **AC-07.6** Given any decision, then the history shows who decided, when, why and with which source records.
- **AC-07.7** Given a user of one merchant, then no data of another merchant is shown. Buyer names, phone numbers and addresses are masked in prompts, logs and the video.

### US-08 Payment linked to the wrong order

- **AC-08.1** Given the order ID in the sales system and the provider reference point to different orders of the same merchant, then both orders are shown side by side with the provider evidence.
- **AC-08.2** Given the provider reference clearly belongs to one order, then the payment is counted once, for that order.
- **AC-08.3** Given the reference is not clear, then the status is NEEDS_REVIEW and no link is proposed as final.

### US-09 Consent

- **AC-09.1** Given no consent is recorded, then no verified revenue is shared and no financing suggestion is shown.
- **AC-09.2** Given the owner gives consent, then the purpose, scope, time and expiry date are saved before anything is shared.
- **AC-09.3** Given the owner refuses, then the rest of the app works as before.

### US-10 Follow up and close

- **AC-10.1** Given an approved action, when the accountant has carried it out outside the app, then they record the reference, amount and date.
- **AC-10.2** Given the partner only promises to pay, then the case stays open.
- **AC-10.3** Given a claim, then it closes when the money is found in the bank. Given a refund, then it closes when the refund record is found.
- **AC-10.4** Given part of the money arrives, then the rest is still tracked.

## Use cases for the demo

### UC-1 Money at risk: ORD-00047, MCH-018

| | |
|---|---|
| Stories | US-01, US-04, US-07, US-10 |
| User | Accountant |
| Trigger | The accountant runs the reconciliation for MCH-018 and opens ORD-00047 from the queue |
| Input | PAY-000045, shipment SHP-000003 (J&T), contract CTR-0211, bank statement |
| Rule result | COD 436,000 − fee 17,540 = net **418,460**. Ordered on 02/09, a day off, so the count starts on 03/09. Payout date 14/09, last day of grace 15/09. No bank credit found |
| Expected result | COD_NOT_REMITTED, P1, exposure +418,460, team carrier_ops |

1. The app shows the case with its evidence.
2. The AI explains it and drafts a claim to J&T for 418,460.
3. The accountant approves. One approver is enough because the amount is below 1,000,000 and the books do not change.
4. The accountant sends the claim outside the app and records the reference.
5. The case closes when the money is found in the bank.

**Accepted when**
- The claim is 418,460, not 436,000.
- The payout date, the missing bank credit and the source IDs are visible.
- The app does not send the claim.

### UC-2 Customer money: ORD-00373, MCH-011

| | |
|---|---|
| Stories | US-05, US-07, US-10 |
| User | Accountant, then owner for the book correction |
| Trigger | The reconciliation finds two successful payments for one order |
| Input | PAY-000368 and PAY-000369 (931,000 each), STL-00203, bank line BNK-000512, contract CTR-0121, refund file |
| Rule result | Fee 8,193, net for one payment 922,807. The bank received 1,845,614. No refund record found |
| Expected result | DUPLICATE_CAPTURE, P0, exposure −922,807, team payment_ops |

1. The case is in the P0 group at the top of the queue.
2. The app proposes two separate actions:
   - Refund **931,000** to the customer, the full amount charged the second time. One approver.
   - Correct the books for the extra **922,807** received. Two approvers.
3. The accountant and the owner decide. Both actions are carried out outside the app.
4. The refund closes when the refund record is found.

**Accepted when**
- The customer refund is 931,000 and the extra money held is 922,807, and the screen explains the 8,193 difference.
- The book correction is not APPROVED with only one approver.
- The app has no button that sends a refund.

### UC-3 No loss, no chase: ORD-02186, MCH-018

| | |
|---|---|
| Stories | US-01, US-03 |
| User | Accountant |
| Trigger | The reconciliation finds a COD order with no bank credit yet |
| Input | PAY-002183, shipment SHP-000136 (GHTK), contract CTR-0210 |
| Rule result | COD 134,000 − fee 13,010 = net **120,990**. Ordered on Saturday 21/11, so the count starts on Monday 23/11. Payout date 02/12, last day of grace 03/12 |
| Expected result | IN_TRANSIT, status **WAIT**, exposure 0 |

1. The app lists the order under "on its way", not under problems.
2. It shows "No action needed. Check again on 04/12/2026 if the money has not arrived."

**Accepted when**
- The order is not counted as a loss or an exception.
- There is no claim, no approval request and no AI draft.
- The 120,990 is shown as money on its way.

### UC-4 Wrong order link: ORD-00219 and ORD-00220, MCH-015

Our own choice of case. MCH-015 is a household business.

| | |
|---|---|
| Stories | US-08, US-07 |
| User | Accountant, then owner if the books change |
| Trigger | The payment is linked to ORD-00219, but the provider reference belongs to ORD-00220 |
| Input | PAY-000216 (178,000), provider reference POS00000174, payout line STL-00133-001, both orders in the books |
| Rule result | The payment belongs to ORD-00220. The books show ORD-00219 as paid and ORD-00220 as unpaid |
| Expected result | ORDER_MAPPING_ERROR, P1, exposure 0, team payment_ops |

1. The app shows the two orders side by side with the provider evidence.
2. It proposes to link the payment to ORD-00220. Two named approvers, because the link changes the books.
3. Any other book correction is a separate action, also with two approvers.
4. ORD-00219 now has no payment record of its own. The accountant checks how it was paid before anyone calls it a loss.

**Accepted when**
- The 178,000 is counted once, for ORD-00220.
- The app says clearly not to charge the ORD-00220 customer again.
- The app does not claim that money is missing.

### UC-5 Merchant view: MCH-018, Organic Góc Bếp

| | |
|---|---|
| Stories | US-02, US-06, US-09 |
| User | Owner |
| Trigger | The owner opens the merchant view |
| Expected advice | Keep POS and COD. Add a small test of QR prepayment on the website |
| Closest VPBank service | MerchantQR for the website, SmartPOS for the shop counter |

| Channel | Orders | Matched | WAIT | Exceptions | Merchant is short |
|---|---|---|---|---|---|
| WEB | 32 | 22 | 2 | 8 | 1,853,890 |
| POS | 27 | 23 | 4 | 0 | 0 |
| **Total** | **59** | **45** | **6** | **8** | **1,853,890** |

**Accepted when**
- The reason for the advice is visible: all 8 exceptions are on WEB, and 2 of them are unpaid COD (418,460 and 743,510).
- The 80,000,000 capital top-up is not counted as sales.

### UC-6 Merchant view: MCH-011, Denim Dust Studio

| | |
|---|---|
| Stories | US-05, US-06, US-09 |
| User | Owner |
| Trigger | The owner opens the merchant view |
| Expected advice | Keep Shopee, TikTok Shop and the current web gateway during a test. Add duplicate payment prevention on the website |
| Closest VPBank service | EcomPay for the website |

| Channel | Orders | Matched | WAIT | Exceptions | Merchant is short | Extra money held, after fees |
|---|---|---|---|---|---|---|
| WEB | 28 | 20 | 3 | 5 | 1,823,585 | 922,807 |
| TIKTOK | 20 | 18 | 0 | 2 | 0 | 797,240 |
| SHOPEE | 11 | 8 | 2 | 1 | 15,000 | 0 |
| **Total** | **59** | **46** | **5** | **8** | **1,838,585** | **1,720,047** |

**Accepted when**
- Money owed to the merchant and extra money held for customers are two separate figures. They are never netted into one.
- The refund to the customer is shown as the gross amount, for example 931,000 for ORD-00373, not the 922,807 held after fees.
- The three channels are shown separately.
- EcomPay is compared only for the website, not for Shopee or TikTok Shop.

## When something goes wrong

| Situation | What the user sees | Story |
|---|---|---|
| A whole source file is missing | The name of the missing file. No case is opened | US-01 |
| One order has no valid contract | DATA_MISSING for that order only | US-01 |
| The same row is imported twice | It is counted once | US-02 |
| The AI gives a wrong number or no answer | The rule result without the AI text | US-04 |
| The money arrives while an approval is pending | The action is CANCELLED after the final check | US-07 |
| An approver rejects | REJECTED with the reason. Nothing is carried out | US-07 |
| A user opens another merchant's data | Access refused | US-07 |
| There is no consent | Nothing is shared with VPBank | US-09 |

## Check against the official case

| The case asks for | Where it is covered |
|---|---|
| Analyze | US-02, US-06, UC-5, UC-6 |
| Forecast | US-01 |
| Evaluate | US-03, US-04, US-05, US-08 |
| Recommend | US-04, US-06 |
| VPBank alternative (6.3) | AC-06.3, AC-06.4 |
| User protections (6.4) | US-05, US-07, US-09 |
| Money at risk, customer money, no loss, team choice (7) | UC-1, UC-2, UC-3, UC-4 |
| Two merchant views (7) | UC-5, UC-6 |
| At least one "no action, wait" case (8) | UC-3, AC-03.1, AC-03.2 |

## To confirm before V1

Delete this section before submission.

| # | Open point | Confirm with |
|---|---|---|
| 1 | Who approves. This draft follows the BPMN: accountant first, owner second. BRD section 2.2 and the prototype have staff prepare, the owner approve first, and another person approve second | An Nguyên, Khuê |
| 2 | "Ask for more information" is in the prototype and in `proposal-review.md`, but not yet in the BPMN, the Sequence Diagram or the stories here | An Nguyên, Khuê |
| 3 | US-08, US-09 and US-10 are new. The BRD should list them too | An Nguyên |
| 4 | ORD-00219: the exposure is 0 here and in the team data sheet. Our own rules code still gives 178,000 and must be fixed | Dũng, Hậu |
| 5 | The definitions of match rate, effective fee and payout speed must be fixed before the app shows them | Dũng, Hậu |
| 6 | US-10 is optional in the case. Decide if it is in the MVP or only shown as a mock | Khuê, Hậu |
