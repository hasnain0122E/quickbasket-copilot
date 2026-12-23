# Plan: Customer assistant and backend

- Spec: specs/phase2/05-customer-agent/spec.md

## 1. Approach
The assistant is a second LangChain agent (`create_agent` with `context_schema=CustomerContext`) next to the staff copilot. It uses the same Phase 1 guardrails, privacy, limits and log. Tools read the customer from `runtime.context.customer_id`, which only `chat_once` sets. The backend knows who is logged in and passes that ID on. We checked with a small test that the AI does not see `runtime` as a tool input.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/tickets.py | New (first part) | `REASONS`, `STATUSES`, `detect_handover`, `TicketDesk` with `create`, `get`, `for_customer`, `add_note`. Feature 6 adds the rest |
| copilot/customer_agent.py | New | Customers, login check, 8 tools, instructions, middleware, `chat_once` |
| copilot/api.py | New | The FastAPI backend |
| copilot/guardrails.py | Changed, small | `_strike` makes its ticket through a method that the customer version replaces |
| copilot/config.py | Changed | `db_path()`, `frontend_origin()` |
| tests/phase2/test_tickets.py, test_customer_agent.py, test_api.py | New | One test per criterion |
| README.md, AGENTS.md | Changed | How to start the backend |

Phase 1 files keep their names, inputs and outputs. `copilot/phase1/` and `copilot/agent.py` are not changed.

## 3. Data
One table `tickets` in SQLite with the fields of T2: ticket_id, customer_id, order_id, category, priority, status, reason, summary, chat_summary, created_at, updated_at, staff_reply, internal_note, sku, amount, refund_reason. The table is complete from the start, so Feature 6 does not have to change it. `TicketDesk(":memory:")` is for tests; the app uses `DB_PATH`. One connection with a lock, because FastAPI answers in several threads.

Sessions: a dict `token -> customer_id` in `app.state`, in memory.

## 4. Functions
| Function | Notes | Rules |
|---|---|---|
| `detect_handover(text)` | Reuses the word lists and whole-word matching of `triage.py` | T4, T5, R21, R22 |
| `TicketDesk.create(...)` | Priority is the higher of the reason's and the given one. An open ticket is found inside the same lock, so two requests cannot make two | T2, T4, T7 |
| `check_login(customers, customer_id, last4)` | Compares with `secrets.compare_digest` | A1 |
| `build_customer_agent(...)` | Contract signature | A4 to A7 |
| `chat_once(agent, customer_id, chat_id, message)` | Reads sources and ticket only from tool results after this message | A6, A9 |
| `create_app(...)` | Contract signature. `max_messages` is accepted now and used in Feature 8 | A8 to A12 |

- **Own order check:** one helper, `_own_order(runtime, order_id)`, used by every tool with an order ID. Not theirs and not existing take the same path (A7).
- **`request_refund`:** `store.check_refund`, then `store.issue_refund` up to Rs 1,000, else `desk.create(..., refund=...)`. One lock around it, so a refund cannot be paid twice.
- **One ticket per message (T4-c):** when `detect_handover` finds a reason in the customer's message, the `create_ticket` tool uses that reason and order, not the AI's, so T7 gives the same ticket.
- **Broken parts (A11):** the middleware catches a broken tool and a help center error, makes the `tool_error` ticket and tells the AI to apologise. If the model itself fails, the backend writes the apology.
- **Chat summary on a ticket:** the last customer messages, masked, at most 500 characters. No extra AI call.

**Middleware order:** customer log, privacy (G7), model call limit (G9), guardrails (G1 to G6), reply script (A5-c). The same as Phase 1 without staff approval (X2), plus the last one, which adds one line to the instructions of each model call. The order is tested.

## 5. Screens
None. FastAPI's test page is at `http://localhost:8000/docs`.

## 6. Test plan
One test per criterion, named after its ID, such as `test_T8b_over_1000_becomes_a_ticket`. They use the fake chat model, `fake_embeddings()`, `memory_pinecone()`, `TicketDesk(":memory:")` and `TestClient`. A5-b is run by hand with the real AI, because a fake model cannot show judgement.

## 7. Risks
- **A5-b depends on the AI's judgement.** If it fails, the instructions are changed first. The pass mark (E2, 9 of 10) is in Feature 8.
- **Speed.** One answer needs 2 or 3 model calls, and the free Groq limit in our settings is 6 a minute. A reply can take 20 to 30 seconds, and two customers at once wait for each other.
- **Memory.** Sessions, chats and refunds are lost on a restart until Feature 6 (refunds) or for good (sessions, chats). Tickets are saved.
