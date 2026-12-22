# Plan: Store tools and privacy

- Spec: specs/phase1/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
All rules live in plain Python with no AI and no model: `copilot/safety.py` hides personal data (R5) and `copilot/store.py` holds order IDs, the `Store` class, refunds and tickets (R1 to R18).
The `Store` loads `data/orders.json` and `data/products.json` once when it is created and keeps its own lists of refunds and tickets in the instance (no globals, R18).
`check_refund` runs every refund rule in a fixed order and returns the first failure; `issue_refund` calls `check_refund` again before it records anything (R14), so the money rules have exactly one implementation.
Tests come first: one test per acceptance criterion in `tests/test_store.py`, all red before any code.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | new | `mask_pii(text)` with the four R5 patterns (`check_input` comes in Feature 3) |
| copilot/store.py | new | `normalize_order_id(text)` and the `Store` class |
| tests/test_store.py | new | one test per acceptance criterion R1a to R18b |
| scripts/try_store.py | new | the "try it by hand" command: prints the 6 calls from the assignment, Part 7 |

## 3. Data
Loaded once per store (read only):
```
orders["QB-1001"] = {"order_id": "QB-1001", "customer_name": "Ayesha Siddiqui", "phone": "0300-1234567",
                     "area": "Gulshan-e-Iqbal", "note": "", "status": "delivered",
                     "placed_on": "2026-12-19", "delivered_on": "2026-12-20",
                     "items": [{"sku": "F-102", "qty": 2, "price": 260}, ...], "delivery_fee": 150, "total": 3020}
products["F-102"] = {"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh", "price": 260, "in_stock": True}
```
Order items hold only SKU, quantity and price, so `get_order` joins each item with `products` to add `name`, `category` and `line_total` (R2).

Kept per store (starts empty, R18):
```
self._refunds = [{"refund_id": "RF-0001", "order_id": "QB-1003", "sku": "E-401", "reason": "damaged", "amount": 6500}]
self._tickets = [{"ticket_id": "T-0001", "summary": "Customer wants to cancel", "category": "other",
                  "priority": "normal", "order_id": "QB-1022"}]
```
Refunded lines are found from `self._refunds` by (order_id, sku), so there is one source of truth (R13).
The next number is `len(list) + 1`, and a refused attempt never appends, so it never uses a number (R14, R17).

Constants (in store.py): `REASONS` (R9), `REASONS_BY_CATEGORY` (R10 table), `DAY_LIMITS = {"fresh": 1}` with 7 for every other category (R11), `TICKET_CATEGORIES`, `TICKET_PRIORITIES` (R16), `SUMMARY_MAX = 200` (R15).

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `mask_pii(text)` | text | the same text with [EMAIL], [CARD], [CNIC], [PHONE] (applied in that order) | R5 |
| `normalize_order_id(text)` | text | "QB-1001" or None. Whole text must match: optional "#", "QB" any case, optional dash or space, exactly 4 digits | R1 |
| `mask_phone(phone)` (helper) | "0300-1234567" | "0300-*****67" (first 4 digits, dash, a star per hidden digit, last 2) | R3 |
| `Store(data_dir="data", today=None)` | data folder, date text (None = `store_today()`) | a store with empty refunds and tickets | R18 |
| `store.get_order(order_id)` | ID in any form | order dict (R2 keys, masked phone and note, items with name, category, line_total) or None | R1 to R4 |
| `store.find_products(query)` | text | up to 5 dicts: sku, name, category, price, in_stock. Empty or spaces gives [] | R6 |
| `normalize_reason(reason)` (helper) | "Wrong item" | "wrong_item", or None if not allowed | R9 |
| `store.check_refund(order_id, sku, reason)` | IDs in any form, reason | `{"eligible": bool, "amount": int, "message": str}`; amount 0 when not eligible | R7 to R13 |
| `store.issue_refund(order_id, sku, reason)` | same | `{"ok": True, "refund_id": "RF-0001", "amount": int}` or `{"ok": False, "error": str}` | R14 |
| `store.create_ticket(summary, category, priority, order_id=None)` | text | `{"ok": True, "ticket_id": "T-0001"}` or `{"ok": False, "error": str}` | R15 to R17 |
| `store.list_tickets()` | none | list of dicts: ticket_id, summary, category, priority, order_id | R17 |
| `store.list_refunds()` | none | list of dicts: refund_id, order_id, sku, reason, amount | R14 |

`check_refund` order of checks (first failure wins, spec section 5): order exists, R7 delivered, R8 SKU in order, R9 reason allowed, R10 reason fits category, R11 within day limit, R13 not already refunded; then R12 amount = qty × price.
Day number = (store today − delivered_on) in days; allowed when day ≤ limit (fresh 1, others 7).
`list_*` return copies, so callers cannot change the store's own lists.

Regex notes for R5 (all with digit lookarounds so they never match inside a longer number):
- EMAIL: `name@domain.tld`
- CARD: 4 groups of 4 digits, each gap an optional space or dash
- CNIC: `5 digits - 7 digits - 1 digit`
- PHONE: `03XX` or `+92 3XX` (optional space or dash after +92), then optional space or dash, then 7 digits

Order IDs (QB-1001), prices (3,020) and dates (2026-12-19) never match these patterns.

## 5. Screens
No screen in this feature. `uv run python scripts/try_store.py` prints the 6 hand-check calls from the assignment (Part 7, Feature 1) so they can be compared with the expected results.

## 6. Test plan
All tests are in tests/test_store.py. They use a fresh `Store(today="2026-12-21")` from a pytest fixture, so no test depends on another.

| Test name | Checks criterion |
|---|---|
| test_R1a_canonical_id_is_kept | R1a |
| test_R1b_typed_variants_become_canonical | R1b |
| test_R1c_other_text_is_not_an_order_id | R1c |
| test_R2a_order_header_fields | R2a |
| test_R2b_items_have_name_category_and_line_total | R2b |
| test_R2c_unknown_order_gives_nothing | R2c |
| test_R2d_undelivered_order_has_no_delivered_date | R2d |
| test_R3a_phone_is_masked | R3a |
| test_R4a_note_phone_is_hidden_QB1018 | R4a |
| test_R4b_note_email_is_hidden_QB1025 | R4b |
| test_R4c_note_without_personal_data_is_unchanged | R4c |
| test_R5a_phone_with_dash | R5a |
| test_R5b_other_phone_formats | R5b |
| test_R5c_cnic | R5c |
| test_R5d_email | R5d |
| test_R5e_card_formats | R5e |
| test_R5f_order_ids_prices_dates_unchanged | R5f |
| test_R5g_several_kinds_in_one_text | R5g |
| test_R6a_search_by_name | R6a |
| test_R6b_search_is_not_case_sensitive | R6b |
| test_R6c_search_by_sku | R6c |
| test_R6d_at_most_5_results | R6d |
| test_R6e_empty_search_finds_nothing | R6e |
| test_R6f_out_of_stock_is_shown | R6f |
| test_R6g_no_match_finds_nothing | R6g |
| test_R7a_out_for_delivery_is_refused | R7a |
| test_R7b_cancelled_and_placed_are_refused | R7b |
| test_R8a_sku_not_in_order_is_refused | R8a |
| test_R8b_sku_is_not_case_sensitive | R8b |
| test_R9a_reason_spelling_variants_accepted | R9a |
| test_R9b_unknown_reason_is_refused | R9b |
| test_R10a_changed_mind_ok_for_grocery | R10a |
| test_R10b_changed_mind_refused_for_electronics | R10b |
| test_R10c_fresh_expired_ok_changed_mind_refused | R10c |
| test_R10d_household_expired_refused_damaged_ok | R10d |
| test_R10e_not_working_ok_for_electronics | R10e |
| test_R10f_not_working_refused_for_grocery | R10f |
| test_R11a_day_7_is_fine | R11a |
| test_R11b_day_8_is_too_late | R11b |
| test_R11c_fresh_day_1_is_fine | R11c |
| test_R11d_fresh_day_2_is_too_late | R11d |
| test_R11e_fresh_day_0_is_fine | R11e |
| test_R12a_amount_is_line_total_without_fee | R12a |
| test_R12b_amount_uses_quantity | R12b |
| test_R13a_check_after_refund_is_refused | R13a |
| test_R13b_second_payment_is_refused | R13b |
| test_R13c_other_lines_are_not_blocked | R13c |
| test_R14a_payment_records_RF_0001 | R14a |
| test_R14b_refused_payment_records_nothing | R14b |
| test_R14c_refused_attempt_uses_no_number | R14c |
| test_R14d_second_refund_is_RF_0002 | R14d |
| test_R14e_refund_list_stores_normalized_sku_and_reason | R14e |
| test_R15a_ticket_with_order_id | R15a |
| test_R15b_empty_summary_is_refused | R15b |
| test_R15c_summary_200_ok_201_refused | R15c |
| test_R15d_unknown_order_is_refused | R15d |
| test_R15e_ticket_without_order_id | R15e |
| test_R16a_all_categories_and_priorities_ok | R16a |
| test_R16b_unknown_category_or_priority_refused | R16b |
| test_R17a_numbers_T_0001_and_T_0002 | R17a |
| test_R17b_refused_ticket_uses_no_number | R17b |
| test_R18a_two_stores_share_nothing | R18a |
| test_R18b_new_store_starts_empty | R18b |

## 7. Risks
- Off-by-one on the time limit (R11). Tests at day 0, 1 and 2 for fresh, and day 7 and 8 for others, catch it.
- PII patterns that are too wide hide order IDs or prices; too narrow ones leak data. R5f and R5g check both sides.
- Card and phone patterns overlap on long digit runs. Applying CARD before PHONE, with digit lookarounds, prevents a card being half masked.
- A relative `data_dir` depends on the folder the program starts in. If "data" is not found from the current folder, the store falls back to the `data/` folder next to the `copilot/` package.
- Refund numbering drifting when attempts fail. R14c and R17b check that refused attempts use no number.
