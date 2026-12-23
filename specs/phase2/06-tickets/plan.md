# Plan: Tickets, handover and staff desk

- Spec: specs/phase2/06-tickets/spec.md

## 1. Approach
The ticket desk from Feature 5 gets its staff side. The store learns to save its refunds in the same SQLite file. The staff commands are a thin layer in the terminal: they call the desk and print the answer. All rules are in `tickets.py` and `store.py`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/store.py | Changed | `Store(..., db_path=None)`: refunds and Phase 1 tickets in SQLite |
| copilot/tickets.py | Changed | `MOVES`, `open_tickets`, `set_status`, `reply`, `approve_refund_ticket`, `reject_refund_ticket`, and saving the triage result |
| copilot/customer_agent.py | Changed | `Handover` triages each new ticket; order ID from the message |
| copilot/api.py | Changed | The store uses `DB_PATH`; the handover gets the model |
| copilot/cli.py | Changed | The `staff` commands; the staff chat's store uses `DB_PATH` |
| copilot/phase1/api.py | Changed, 1 line | The store uses `DB_PATH` |
| tests/phase2/test_store_db.py, test_staff_desk.py, test_triage_tickets.py | New | One test per criterion |
| README.md, AGENTS.md | Changed | The staff commands |

No new package and no new setting. `data/`, the Phase 1 tests and the Feature 5 tests are not edited.

## 3. Data
The file of `DB_PATH` has three tables:

| Table | Fields |
|---|---|
| `tickets` (exists) | Not changed |
| `refunds` (new) | number, order_id, sku, reason, amount. **Unique: order_id + sku** |
| `staff_tickets` (new) | number, summary, category, priority, order_id (Phase 1 tickets) |

- The unique rule makes the database itself refuse a second refund of an item (R13), also from another program.
- With a file, the store always reads from it and keeps no copy in memory, so a refund paid by another program is seen at once.
- Without `db_path`, the Phase 1 lists in memory stay as they are.

## 4. Functions
| Function | Notes | Rules |
|---|---|---|
| `Store.issue_refund` | Same checks and answers. A refund the database refuses gives the "already refunded" answer | R13, R14, X3 |
| `desk.open_tickets()` | Sorted by priority, then number | T11 |
| `desk.set_status(ticket_id, status)` | Checks `MOVES`, then T7 when a ticket is reopened | T3, T7 |
| `desk.reply(ticket_id, text)` | Allowed when `MOVES` allows `waiting_on_customer`, or when the ticket already has that status. An older reply goes to the note | T11 |
| `desk.sort(ticket_id, category, priority, note)` | Our own addition: saves the triage result. Raises the priority, never lowers it | T6 |
| `approve_refund_ticket(desk, store, ticket_id)` | Needs an unfinished ticket with a SKU. Pays first, then resolves and writes the refund number in the staff reply | T11, R14 |
| `reject_refund_ticket(desk, ticket_id, reason)` | Staff reply with the reason, then resolved | T11 |

- **Two programs, one file:** the backend and the terminal can change the same ticket. Each change reads and writes inside one `BEGIN IMMEDIATE` transaction, so no note is lost.
- **Triage in `Handover.open`:** the ticket is saved first, with the defaults of its reason. Only then, and only for a new ticket, `triage_message` runs on the customer's message. Any error is logged and the ticket stays as it is. `ticket_created` is logged after triage, with the final priority.
- **When the AI is not used for triage:** for a message that `check_input` blocks (also `chat_flagged`), and when the model itself has just failed. Then `fallback_triage` (Python only) is used.
- **`Handover` gets the model** as an optional argument. The contract signatures do not change.
- **Staff commands:** `main` gets an optional `desk`, so tests pass their own. They need no model and no key.

## 5. Screens
Terminal only. Example of the list:

```
T-0003  urgent  open         safety         QB-1012  Smoke from the kettle
T-0001  high    open         refund_review  QB-1008  Refund of Rs 12500 for E-403 in QB-1008
```

## 6. Test plan
One test per criterion, named after its ID, such as `test_T11f_not_eligible_any_more_pays_nothing`. Database files only in `tmp_path`. Triage answers come from `structured_responses` of the fake model. At the end, one round by hand with the real AI: a customer asks for a big refund, staff approve it in the terminal, and the customer sees the reply.

## 7. Risks
- **Slower handovers.** Triage is one more AI call for a new ticket. With 6 Groq calls a minute, that can add about 10 seconds to that reply.
- **Late approvals are refused** (time limits). See the note for the client in spec section 6.
- **The terminal has no login.** Anyone who can use that computer and the file can approve refunds. This is as in the brief (T11).
