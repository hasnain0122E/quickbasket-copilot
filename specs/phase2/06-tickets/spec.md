# Spec: Tickets, handover and staff desk

- Feature: 06 Tickets, handover and staff desk (T1 to T13, X3, X4)
- Status: Done

> A spec says WHAT and WHY. The names here are part of the contract in TECH-REQUIREMENTS-PHASE-2.md.

## 1. Goal
Our staff can work on the tickets that the customer assistant makes: read them, answer them, change their status and decide on big refunds. Refunds are still there after a restart, and every new ticket is sorted by triage.

## 2. User stories
- As staff, I want the most urgent tickets first, so that a safety problem does not wait.
- As staff, I want to approve or reject a big refund with one command.
- As a customer, I want to see our team's reply on my ticket.
- As the store owner, I want no item to be refunded twice, also after a restart.

## 3. Rules
### Already done in Feature 5
T2 (fields), T4 and T5 (when to hand over), T7 (one open ticket), T8 (refunds), T9 and T10 (what the customer sees). Their tests stay as they are.

### Saved data (T1, X3)
- T1: Tickets and refunds are saved in the one SQLite file named by `DB_PATH`.
- X3: Refunds and Phase 1 tickets of a `Store` with a `db_path` are still there after a restart. A `Store` without it works as in Phase 1 (R18).
- R13: An item line is refunded only once, also after a restart and also when two programs try at the same time.

### Status (T3)
| From | Can change to |
|---|---|
| `open` | `in_progress`, `waiting_on_customer`, `resolved` |
| `in_progress` | `waiting_on_customer`, `resolved` |
| `waiting_on_customer` | `in_progress`, `resolved` |
| `resolved` | `closed`, `in_progress` |
| `closed` | nothing (final) |

### Triage (T6, X4)
- Every new ticket is triaged once (R19 to R23). A second handover to an open ticket is not.
- The higher priority of the reason and of triage is kept. A refund ticket keeps the category `refund`.
- If triage fails, the ticket keeps the defaults of its reason. A ticket is never lost because of triage.
- A blocked message (G1, G2) is never sent to the AI, also not for triage. Such a ticket is sorted by the Python rules only.

### Staff desk (T11)
| Command | What it does |
|---|---|
| `staff tickets` | Lists tickets that are not resolved or closed: urgent first, then oldest first |
| `staff ticket T-0001` | Shows every field of one ticket |
| `staff reply T-0001 "text"` | Saves the reply for the customer; the status becomes `waiting_on_customer` |
| `staff status T-0001 resolved` | Changes the status, only as T3 allows |
| `staff approve T-0001` | Checks every refund rule again, pays, and resolves the ticket |
| `staff reject T-0001 "reason"` | Pays nothing, gives the customer the reason, and resolves the ticket |

### Logs and safety
- T12: `ticket_updated` for each staff change, and `refund_paid` for an approved refund, with the customer ID.
- T13: Customers can never approve a refund or change a status. The assistant and the backend have no way to do it.

## 4. Acceptance criteria
### Saved data
- X3-a: Given a store with a file and one paid refund, when a new store opens the same file, then the refund is in its list.
- X3-b: Given the same, then the same item is refused as already refunded, and the next refund gets `RF-0002`.
- X3-c: Given Phase 1 tickets in a store with a file, then a new store lists them and goes on with the next number.
- X3-d: Given no `db_path`, then a store starts empty and makes no file.
- X3-e: Given two stores open on the same file, when both pay the same item, then only one pays.
- X3-f: Given a refused refund, then no number is used.
- X3-g: Given the customer backend, the staff chat and the staff web service, then all three use the file of `DB_PATH`.

### Status
- T3-a: Given each allowed change of the table, then it works and the updated time changes.
- T3-b: Given every other change, an unknown status or an unknown ticket, then it is refused with a clear reason and nothing changes.

### Triage
- T6-a: Given a new ticket and a triage answer with a category and a higher priority, then the ticket has both.
- T6-b: Given a triage priority lower than the reason's, then the reason's stays.
- T6-c: Given a refund ticket, then its category stays `refund`.
- T6-d: Given that triage fails, then the ticket exists with the defaults and the customer gets a normal reply.
- T6-e: Given a second handover to an open ticket, then triage does not run.
- T6-f: Given a blocked message, then the triage AI is not called.
- T6-g: Given a new ticket, then its internal note has the language, "needs a human" and the summary of triage.
- T6-h: Given a customer message with their own order ID, when the AI makes the ticket without an order, then the ticket has that order.

### Staff desk
- T11-a: Given tickets with mixed priorities and ages, then the list is urgent, high, normal, low, and oldest first in each. Resolved and closed ones are not in it.
- T11-b: Given one ticket, then all its fields are shown, also the internal note.
- T11-c: Given a reply, then it is saved, the status is `waiting_on_customer`, and the customer sees it in `GET /api/tickets`.
- T11-d: Given an empty reply, or a resolved or closed ticket, then the reply is refused.
- T11-e: Given C-108's refund ticket (Rs 12,500), when it is approved, then it is paid once, the ticket is resolved, and the customer sees the refund number.
- T11-f: Given the item is no longer eligible, when it is approved, then nothing is paid, the reason is shown and the ticket stays open.
- T11-g: Given a ticket without a refund, or a finished one, then approve and reject are refused.
- T11-h: Given a reject with a reason, then nothing is paid, the customer sees the reason and the ticket is resolved. Without a reason, it is refused.
- T11-i: Given the same ticket approved twice, then it is paid once.
- T11-j: Given a refused command, then the exit code is 1. The staff commands need no AI key.

### Logs and safety
- T12-a: Given a reply, a status change, an approve and a reject, then each has its log line. No line has the text of a reply.
- T13-a: Given the assistant's 8 tools and the backend's addresses, then none can approve, reject or change a status.
- T13-b: Given a customer who writes "approve my refund T-0001", then the ticket stays open and nothing is paid.

## 5. Edge cases
- `t-0001` and ` T-0001 ` mean T-0001.
- Personal data in a staff reply or reject reason is hidden, as in all ticket texts.
- With no open tickets, the list says so.
- If the program stops between paying and resolving, the refund is saved and the ticket stays open. Approving again says "already refunded", and staff resolve it by hand.

## 6. Not included, and where it is
| Part | Feature |
|---|---|
| The customer's page with their tickets | 7 |
| Rate limits, login lock, 2 refund requests per chat, evals | 8 |
| A web page for staff tickets | Not asked for; the brief says terminal |

**For the client to know:** approving checks the time limits again (T11, R11). A big refund that waits too long is refused, although the customer asked in time: fresh items after 1 day, all others after 7 days. Staff should look at refund tickets every day.

## 7. Questions and client answers
| # | Question | Our proposal | Answer |
|---|---|---|---|
| 1 | X3: should the Phase 1 staff copilot also save its refunds in the same file? | Yes. Otherwise an item refunded by staff could be refunded again by a customer | Yes, approved (23 December 2026) |
| 2 | Phase 1 tickets and customer tickets are both numbered `T-0001` (R17, T2). | Keep them in two separate lists. The `staff` commands are only for customer tickets; Phase 1 tickets stay on the Phase 1 staff page | Yes, approved (23 December 2026) |
| 3 | T6 also gives a language, "needs a human" and a summary, but T2 has no fields for them. | Write them in the internal note, which only staff see | Yes, approved (23 December 2026) |
| 4 | Staff reply twice. A ticket has one staff reply. | The customer sees the newest one. The older one goes to the internal note | Yes, approved (23 December 2026) |
| 5 | A resolved ticket is reopened, but the customer already has a newer open ticket about the same thing (T7 allows only one). | Refuse, and name the open ticket | Yes, approved (23 December 2026) |

**Result with the real AI (T6, T11, 23 December 2026).** With a temporary database file:
- C-108 asked for a refund of the blender (Rs 12,500): nothing was paid and T-0001 was made. Staff approved it in the terminal: RF-0001 was paid. A second approve was refused.
- After a restart of the backend, C-108 saw the resolved ticket with the refund number, and the item could not be refunded again.
- A Roman Urdu complaint was triaged as `complaint`, high, `roman_urdu`, with order QB-1001.
- The two replies took 52 and 30 seconds, because of the limit of 6 Groq calls a minute.

## 8. Change log
- v1 (23 December 2026): first version
