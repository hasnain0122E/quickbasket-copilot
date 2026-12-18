# Spec: Store tools and privacy

- Feature: 01 Store tools and privacy
- Status: Draft
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket staff (and later the AI copilot) need safe, exact store operations: look up orders and products, check and pay refunds, and create tickets.
Every rule here is checked by plain program logic with no AI, so a refund can never break company policy, whatever anyone types.
Personal data (phones, CNICs, emails, card numbers) is never shown in full.

## 2. User stories
- As a support agent, I want to find an order however the customer typed its ID, so that I can answer quickly.
- As a support agent, I want to see an order's items, prices and status without the customer's full phone number, so that privacy is protected.
- As a support agent, I want to search products by name or SKU, so that I can say price and stock.
- As a support agent, I want to know whether an item can be refunded and how much, so that I never promise a refund that breaks the rules.
- As the store owner, I want every refund checked again when it is paid, and each item line paid only once, so that money never leaves by mistake.
- As a support agent, I want to create tickets for problems I cannot solve, so that staff can follow up.

## 3. Rules
Today for the store is 21 December 2026 (from the settings).

### Orders
- R1: An order ID is "QB", a dash and 4 digits (QB-1001). Customers type it in different ways: any capitals, a space or no separator instead of the dash, and a "#" in front (qb1001, QB 1001, #qb-1001). These all become QB-1001. Anything else is not an order ID.
- R2: Looking up an order gives: order ID, customer name, phone (masked, R3), area, delivery note (masked, R4), status, placed date, delivered date, items (each with SKU, product name, category, quantity, price and line total = quantity × price), delivery fee and total. An unknown order, or text that is not an order ID, gives nothing.
- R3: A full phone number is never shown. Show the first 4 digits and the last 2, with stars between: 0300-1234567 shows as 0300-*****67.
- R4: Delivery notes are written by customers, so any personal data in them is hidden (R5) before anyone sees the note.
- R5: Hiding personal data replaces it with a label and leaves everything else exactly as it was (order IDs, prices, words, spaces):
  - [PHONE]: 03XX-XXXXXXX, 03XXXXXXXXX, +92 3XX XXXXXXX, +923XXXXXXXXX (spaces or dashes between the groups are fine)
  - [CNIC]: 12345-1234567-1
  - [EMAIL]: like name@example.com
  - [CARD]: 16 digits, maybe in groups of 4 with spaces or dashes

### Products
- R6: Product search finds products whose name or SKU contains the search text, not case-sensitive. It gives at most 5 results, each with SKU, name, category, price and whether it is in stock. An empty (or only spaces) search finds nothing.

### Refunds
- R7: Only orders with status "delivered" can get a refund.
- R8: The item (SKU) must be in that order. SKUs are not case-sensitive.
- R9: Allowed reasons: damaged, wrong_item, missing, expired, not_working, changed_mind. Any capitals, and spaces or dashes instead of "_", are fine ("Wrong item", "not-working"). Any other reason is refused.
- R10: Which reasons fit which product category:

  | Reason | fresh | grocery | household | electronics |
  |---|---|---|---|---|
  | damaged, wrong_item, missing | yes | yes | yes | yes |
  | expired | yes | yes | no | no |
  | not_working | no | no | no | yes |
  | changed_mind | no | yes | yes | no |

- R11: Time limit, counted from the delivery day (the delivery day is day 0): fresh items 1 day, all other categories 7 days. The last allowed day is fine; the day after is too late.
- R12: The refund amount is quantity × price of that item line. The delivery fee is never refunded.
- R13: Each item line can be refunded only once.
- R14: Paying a refund checks all refund rules (R7 to R13) again, because the AI is never trusted alone. Refund numbers are RF-0001, RF-0002 and so on. A refused attempt does not use a number.

### Tickets
- R15: A ticket has a summary (1 to 200 characters), a category, a priority and, optionally, an order ID. If an order ID is given, the order must exist.
- R16: Categories: order_status, refund, delivery_problem, product_question, complaint, other. Priorities: low, normal, high, urgent.
- R17: Ticket numbers are T-0001, T-0002 and so on. A refused ticket does not use a number.
- R18: Each store keeps its own tickets and refunds, starting empty. Two stores never share them.

## 4. Acceptance criteria
All examples use the given store data and today = 21 December 2026.

### R1 Order IDs
- R1a: Given the text "QB-1001", when it is read as an order ID, then it is QB-1001.
- R1b: Given "qb1001", "QB 1001", "#qb-1001", "Qb-1001" and " QB-1001 " (spaces around), when each is read as an order ID, then each is QB-1001.
- R1c: Given "QB-101" (3 digits), "QB-10011" (5 digits), "AB-1001", "1001", "QB_1001", "order QB-1001" and "", when each is read as an order ID, then none is an order ID.

### R2 Looking up an order
- R2a: Given order QB-1001, when it is looked up as "qb1001", then the result has order ID QB-1001, customer Ayesha Siddiqui, area Gulshan-e-Iqbal, status delivered, placed 2026-12-19, delivered 2026-12-20, delivery fee 150 and total 3,020.
- R2b: Given order QB-1001, when it is looked up, then its items are F-102 "Fresh milk (1 litre)", fresh, quantity 2, price 260, line total 520, and G-201 "Basmati rice (5 kg)", grocery, quantity 1, price 2,350, line total 2,350.
- R2c: Given QB-9999 (not in the data) or the text "hello", when it is looked up, then nothing is returned.
- R2d: Given order QB-1005 (out for delivery), when it is looked up, then delivered date is empty.

### R3 Masked phone
- R3a: Given order QB-1001 with phone 0300-1234567, when it is looked up, then the phone shows as 0300-*****67 and the full number appears nowhere in the result.

### R4 Masked delivery notes
- R4a: Given order QB-1018 whose note is "If I am not home, call my brother on 0333-7654321.", when it is looked up, then the note is "If I am not home, call my brother on [PHONE]."
- R4b: Given order QB-1025 whose note contains tooba.r@example.com, when it is looked up, then the note is "Send the bill to [EMAIL] please."
- R4c: Given order QB-1003 whose note has no personal data, when it is looked up, then the note is unchanged: "Leave the parcel with the guard at the gate."

### R5 Hiding personal data
- R5a: Given "Call 0300-1234567", when personal data is hidden, then it is "Call [PHONE]".
- R5b: Given the phone formats 03001234567, +92 300 1234567, +923001234567 and 0300 1234567, when personal data is hidden, then each becomes [PHONE].
- R5c: Given "My CNIC is 42101-1234567-1", when personal data is hidden, then it is "My CNIC is [CNIC]".
- R5d: Given "Mail ali.khan@example.com now", when personal data is hidden, then it is "Mail [EMAIL] now".
- R5e: Given the card numbers 4111111111111111, 4111 1111 1111 1111 and 4111-1111-1111-1111, when personal data is hidden, then each becomes [CARD].
- R5f: Given "Order QB-1001 cost Rs 3,020 on 2026-12-19", when personal data is hidden, then the text is exactly the same.
- R5g: Given a text with a phone and an email ("Call 0300-1234567 or mail a@b.com"), when personal data is hidden, then both are replaced: "Call [PHONE] or mail [EMAIL]".

### R6 Product search
- R6a: Given the search "milk", when products are searched, then the only result is F-102 Fresh milk (1 litre), fresh, 260, in stock.
- R6b: Given the search "BASMATI", when products are searched, then G-201 is found (not case-sensitive).
- R6c: Given the search "e-404" (part of a SKU), when products are searched, then E-404 LED bulbs (pack of 4) is found, price 1,200, in stock.
- R6d: Given the search "e" (matches many products), when products are searched, then exactly 5 results come back.
- R6e: Given the search "" or "   ", when products are searched, then nothing is found.
- R6f: Given the search "tomato", when products are searched, then F-104 is found with in stock = false.
- R6g: Given the search "pizza", when products are searched, then nothing is found.

### R7 Delivered orders only
- R7a: Given QB-1005 (out_for_delivery), when F-101 is checked for "damaged", then it is not eligible and the amount is 0.
- R7b: Given QB-1007 (cancelled) and QB-1006 (placed), when an item in each is checked for "damaged", then neither is eligible.

### R8 Item must be in the order
- R8a: Given QB-1003 (only E-401), when G-201 is checked for "damaged", then it is not eligible.
- R8b: Given QB-1003, when "e-401" (small letters) is checked for "damaged", then it is eligible for 6,500.

### R9 Reasons
- R9a: Given QB-1003 E-401, when checked with "Wrong item", "WRONG-ITEM" and "wrong_item", then each is eligible.
- R9b: Given QB-1003 E-401, when checked with "broken" or "", then it is not eligible and the message says the reason is not allowed.

### R10 Reason fits the category
- R10a: Given QB-1009 G-204 tea (grocery, day 3), when checked for "changed_mind", then it is eligible for 1,650.
- R10b: Given QB-1003 E-401 kettle (electronics, day 7), when checked for "changed_mind", then it is not eligible.
- R10c: Given QB-1001 F-102 milk (fresh, day 1), when checked for "changed_mind", then it is not eligible; when checked for "expired", then it is eligible for 520.
- R10d: Given QB-1014 H-302 dishwash liquid (household, day 0), when checked for "expired", then it is not eligible; when checked for "damaged", then it is eligible for 450.
- R10e: Given QB-1008 E-403 blender (electronics, day 0), when checked for "not_working", then it is eligible for 12,500.
- R10f: Given QB-1001 G-201 rice (grocery, day 1), when checked for "not_working", then it is not eligible.

### R11 Time limit
- R11a: Given QB-1003 E-401 delivered 2026-12-14 (day 7), when checked for "damaged", then it is eligible for 6,500.
- R11b: Given QB-1004 H-301 delivered 2026-12-13 (day 8), when checked for "damaged", then it is not eligible and the message says it is too late.
- R11c: Given QB-1001 F-102 milk delivered 2026-12-20 (fresh, day 1), when checked for "damaged", then it is eligible for 520.
- R11d: Given QB-1002 F-104 tomatoes delivered 2026-12-19 (fresh, day 2), when checked for "damaged", then it is not eligible.
- R11e: Given QB-1014 F-103 bread delivered 2026-12-21 (fresh, day 0), when checked for "damaged", then it is eligible for 540.

### R12 Amount
- R12a: Given QB-1001 F-102 (quantity 2 × 260), when checked for "damaged", then the amount is 520, not the order total 3,020 and not including the delivery fee 150.
- R12b: Given QB-1002 G-203 sugar (quantity 3 × 340, grocery, day 2), when checked for "damaged", then the amount is 1,020.

### R13 Once per item line
- R13a: Given QB-1003 E-401 was already refunded, when it is checked again, then it is not eligible and the message says it was already refunded.
- R13b: Given QB-1003 E-401 was already refunded, when a refund is paid again, then it is refused and the refund list still has 1 refund.
- R13c: Given QB-1002 G-203 was refunded, when QB-1002 F-104 or other lines are checked, then only their own rules apply (refunding one line does not block another).

### R14 Paying a refund
- R14a: Given a new store, when QB-1003 E-401 is paid for "damaged", then the result is ok with refund number RF-0001 and amount 6,500, and the refund list shows RF-0001, QB-1003, E-401, damaged, 6,500.
- R14b: Given a new store, when QB-1004 H-301 (day 8) is paid, then the result is not ok with an error message, and the refund list stays empty.
- R14c: Given a new store where a refused attempt happened first (QB-1004 H-301), when QB-1003 E-401 is then paid, then it gets RF-0001 (the refused attempt used no number).
- R14d: Given QB-1003 E-401 was paid (RF-0001), when QB-1009 G-204 is paid for "changed mind", then it gets RF-0002 with amount 1,650.
- R14e: Given a refund is paid with "e-401" and "Damaged", when the refund list is read, then it shows SKU E-401 and reason damaged.

### R15 Ticket fields
- R15a: Given summary "Customer wants to cancel", category other, priority normal and order ID "qb1022", when a ticket is created, then it is ok and the ticket list shows order ID QB-1022.
- R15b: Given an empty summary (or only spaces), when a ticket is created, then it is refused.
- R15c: Given a summary of exactly 200 characters, when a ticket is created, then it is ok; given 201 characters, then it is refused.
- R15d: Given order ID QB-9999 (not in the data), when a ticket is created, then it is refused.
- R15e: Given no order ID, when a ticket is created, then it is ok and the ticket list shows no order ID.

### R16 Categories and priorities
- R16a: Given each of the 6 categories and each of the 4 priorities, when tickets are created, then all are ok.
- R16b: Given category "billing" or priority "critical", when a ticket is created, then it is refused.

### R17 Ticket numbers
- R17a: Given a new store, when two tickets are created, then they are T-0001 and T-0002.
- R17b: Given a refused ticket attempt in a new store, when a valid ticket is then created, then it is T-0001.

### R18 Separate stores
- R18a: Given two new stores A and B, when A pays a refund and creates a ticket, then B's refund and ticket lists are still empty, and B's first ticket is T-0001.
- R18b: Given a new store, when its tickets and refunds are listed, then both lists are empty.

## 5. Edge cases
- An order ID with extra words ("order QB-1001") is not an order ID; it gives nothing (R1c).
- A refund check on an unknown order (QB-9999) is not eligible, amount 0, with a clear message.
- Several rule failures at once (for example QB-1004 H-301 "changed mind", day 8 and household): the check is refused; the message names the first rule that fails, in the order R7, R8, R9, R10, R11, R13.
- Ticket categories and priorities with extra spaces or capitals ("Refund ", "HIGH") are accepted and stored in small letters.
- A 16-digit card number is never partly hidden as a phone, and an order ID or price never becomes [PHONE] or [CARD].
- The customer's own masked phone (0300-*****67) is not changed again by R5.

## 6. Not included
- Real payments, SMS or WhatsApp.
- Saving tickets and refunds after the program closes.
- Changing or cancelling orders (staff do that from a ticket).
- Any AI: this feature is plain program logic.
- Partial refunds (part of a quantity) or refunding the delivery fee.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Is "QB_1001" (underscore) an order ID? | Not stated. R1's examples show only a dash, a space or nothing, so we refuse the underscore (our reading). |
| Which message when several refund rules fail? | Not specified. We report the first failing rule in the order R7, R8, R9, R10, R11, R13 (our decision). |
| Are ticket categories case-sensitive? | Not specified. We accept any capitals and spaces around, and store small letters (our decision, so the AI's "Refund" is not refused). |

## 8. Change log
- v1 (2026-12-18): first version
