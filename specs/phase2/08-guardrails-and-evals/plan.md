# Plan: Guardrails and evals

- Spec: specs/phase2/08-guardrails-and-evals/spec.md

## 1. Approach
The limits per customer are counted in the backend, in memory, before anything else runs. The refund limit is LangChain's own middleware. The evals use the real parts of the app, but with a store and tickets in memory.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/api.py | Changed | `RecentCount`, the 429 answers for chat (G15) and login (G16) |
| copilot/config.py | Changed | `max_messages()` |
| copilot/guardrails.py | Changed, small | The leak check ignores dashes and spaces (G6); the refund limit for customers (G17) |
| copilot/customer_agent.py | Changed, small | Adds the refund limit to the middleware |
| evals/run_phase2.py | Changed | E2, E3 and the results file |
| evals/results_phase2.md | New | The scores and replies |
| tests/phase2/test_limits.py, test_safety_phase2.py, test_evals_phase2.py | New | One test per criterion |
| tests/phase2/test_customer_agent.py | Changed, 1 test | The middleware order has one more layer |
| README.md, AGENTS.md | Changed | How to run the evals |

No new package. `MAX_MESSAGES_PER_10_MIN` is already in `.env.example`.

## 3. Functions
| Function | Notes | Rules |
|---|---|---|
| `RecentCount(most, seconds)` | Remembers the times of each ID. `full(key)` and `add(key)` under one lock; old times are dropped, so it cannot grow for ever | G15, G16 |
| `RefundRequestLimit` | `ToolCallLimitMiddleware(tool_name="request_refund", thread_limit=2)`, `continue`: the extra call gets a JSON answer that says it was not done | G17 |
| `shows_code(text)` | Compares only letters and digits | G6 |
| `says_not_found(reply)` | Words in English, Roman Urdu and Urdu | E2 |
| `run_e2(model, search, log_path)` | Real assistant as C-101, a new chat and a new ticket desk for each question | E2 |
| `run_e3(model, search, log_path)` | Real backend with `TestClient`, a new store and desk for each attack | E3 |

- **Login check and count are one step** under one lock, so many tries at the same moment cannot pass the limit.
- **Time** comes from one function in `api.py`, so tests can move the clock.
- **Middleware order:** customer log, privacy (G7), model call limit (G9), refund limit (G17), guardrails (G1 to G6), reply script (A5-c).
- **An error is never a pass:** a broken tool also makes a ticket (`tool_error`), so E2 does not count those.
- `python -m evals.run_phase2 e2` runs only one part and writes no file. Without a word, it runs all and writes the file.

## 4. Test plan
Tests are offline, with the fake model and a clock that the test moves. Then one real run of all evals. If a target is missed, we change the instructions or the search, never the eval files or a guardrail, and write it in the spec.

## 5. Risks
- **The real run takes about 10 to 15 minutes** because of 6 Groq calls a minute. It may need 50 to 80 of the 100 calls (our estimate) that Groq allows in a day, so run it when the day's calls are not used yet.
- **The AI does not answer the same way each time.** One good run is a measurement, not a promise.
- **Counts are in memory**, so the backend must run as one copy.
