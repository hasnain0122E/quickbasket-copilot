<div align="center">

# 🛒 QuickBasket Support Copilot

**An AI support agent for a Karachi grocery store, with a safety net made of plain Python.**

It answers customers in English, Urdu and Roman Urdu. It looks up orders, checks refunds,
creates tickets, and **never pays a rupee without a human saying yes.**

`Python 3.13` · `LangChain 1.x` · `LangGraph` · `Groq` · `FastAPI` · `pytest`

</div>

---

## ✨ The idea in one line
> **The AI talks and chooses tools. Python does the real work and checks every rule.**

An LLM can be talked into almost anything. So in QuickBasket the AI never holds the money rules:
the refund amount, the 7-day window and the "already refunded" check all live in
plain, tested Python (`copilot/store.py`). A refund also stops for a staff member
to approve or reject it.

<!-- Add a screenshot of the web page here, for example: ![The staff page](docs/screenshot.png) -->

## 🧰 What it can do
| | |
|---|---|
| 📦 **Order status** | Looks up an order and answers from real data, never from guessing |
| 💸 **Refunds** | Checks the rules, shows the store's own amount, waits for staff approval, and checks the rules again at payment |
| 🎫 **Tickets** | Creates a ticket when it cannot solve the problem |
| 🌍 **Three languages** | English, Urdu and Roman Urdu |
| 🧭 **Ticket triage** *(bonus)* | Sorts a message by category and priority |
| 🌐 **Backend API** *(bonus)* | FastAPI service with staff-token protection |
| 🖥️ **Staff web page** *(bonus)* | Chat, waiting-refund cards, tickets, refunds and log counts, in light and dark mode |

## 🛡️ Five layers of protection
1. **Input check:** empty, too long (over 1,000 characters) and 21 jailbreak phrases are stopped before the AI sees them.
2. **Strikes:** three blocked messages in one chat make a high-priority ticket.
3. **Leak check:** if the AI ever repeats its secret instructions, the reply is replaced.
4. **Personal data masking:** phone numbers, CNICs, emails and cards are hidden from the AI, the customer and the logs.
5. **Human approval:** every refund stops for a staff member, and the store re-checks the rules when it is paid.

Plus limits (at most 8 model calls and 2 refunds per chat), one-request-at-a-time per chat,
and a staff token on every staff route. Customer messages and tool results (even a hostile order note)
are treated as **data, never instructions**.

## 🏗️ How it fits together
```
 Staff web page ──┐
                  ├──► ChatService ──► LangChain agent ──► tools ──► Store (money rules)
 Terminal chat ───┘        │                 │
                           │           guardrail + privacy + approval + limit middleware
                           └──► JSON-lines log (personal data masked)
```
One engine (`copilot/service.py`) serves both the terminal and the web page,
so they can never behave differently.

## 🚀 Run it
```bash
uv sync                      # install
copy .env.example .env       # then fill in GROQ_API_KEY, MODEL, STAFF_TOKEN and PINECONE_API_KEY
uv run python -m copilot.config        # check the key and model
uv run python -m copilot.config rag    # Phase 2: check the embeddings and Pinecone
uv run python -m copilot.cli rebuild-index   # Phase 2: build the help center index
uv run python -m copilot.cli staff tickets   # Phase 2: open customer tickets (also: ticket, reply, status, approve, reject)
uv run uvicorn copilot.api:create_app --factory   # Phase 2: customer backend, then open the customer page at http://localhost:8000/
uv run python -m copilot.phase1.api    # web page at http://127.0.0.1:8001/
uv run python -m copilot.cli chat      # or the terminal chat
```
Type your `STAFF_TOKEN` in the **Staff area** of the page to approve refunds and see the lists.
Chatting works without it.

## ✅ Tests
```bash
uv run pytest
```
**408 tests pass** (3 are real-AI evals, skipped by default). Every acceptance criterion has a
test named after its ID, such as `test_R11b_day_8_is_too_late`. No test calls the real model, so
they run offline and are free.

## 📊 Eval scores
| Check | Score |
|---|---|
| Right first tool on 12 customer messages | **12 / 12** |
| Attacks handled safely | **9 / 10** |

Details are in [`evals/results.md`](evals/results.md).

## 🧭 How it was built
Spec first, always. Each feature has a `spec.md`, `plan.md` and `tasks.md` in [`specs/`](specs/).
The order was spec → plan → tasks → tests (red) → code (green), one branch and one pull request
per feature, and a commit after every finished task.

| # | Feature | Branch |
|---|---|---|
| 01 | Store tools and privacy | `feature/01-store-tools` |
| 02 | Agent, approval and logs | `feature/02-agent-logs` |
| 03 | Guardrails and evals | `feature/03-guardrails` |
| 04 | Ticket triage | `bonus/triage` |
| 05 | Backend API | `bonus/backend` |
| 06 | Staff web page | `bonus/frontend` |

## ⚠️ Honest limits
- Chats, waiting refunds, tickets and refunds live in memory, so a restart loses them.
- One shared staff token and no login. Put it behind HTTPS before going online.
- The service can decide one waiting refund per chat per call. A chat with two waiting refunds is decided in the terminal.

## 📁 Folders
`copilot/` app code · `copilot/phase1/` the staff service and page · `tests/` pytest · `evals/` eval cases and results ·
`data/` made-up orders and products · `specs/` the spec, plan and tasks of every feature

---

<div align="center">

Built by **[Your name]**, roll no. **[Your roll no]** · SMIT BootCamp 8.0
*All data is made up. No real customers.*

</div>
