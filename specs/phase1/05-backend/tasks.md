# Tasks: Backend service (bonus)

- Plan: specs/phase1/05-backend/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

"Red" means the new tests run and fail because the code is missing. Commit after every finished task (AGENTS.md section 10), on branch `bonus/backend`. Do one task, then stop and check it. Before task 1, write down the number of tests that `uv run pytest` shows now (the "baseline"). Every later task must keep the old tests green.

### Setup
- [x] 1 (packages): add the web packages | Files: pyproject.toml, uv.lock | Done when: `uv add fastapi uvicorn` and `uv add --dev httpx` were used (not pip), `uv run python -c "import fastapi, uvicorn, httpx"` prints nothing, and `uv run pytest` shows the baseline, all green

### Spec first
- [x] 2 (B11): change the spec as listed in plan section 0 (the old list name becomes `/pending`) | Files: specs/05-backend/spec.md | Done when: a search for "approvals" in the spec and the plan finds nothing, B11, B16, B8b, B11a to B11d, section 5 and section 7 say `/pending`, the change log has v2, and you have read the spec again

### Tests first (all red until the code tasks)
- [x] 3 (B1, B2): helpers in `tests/test_api.py` (make the app with `FakeChatModel`, `Store()`, `tmp_path` log, monkeypatched STAFF_TOKEN; a client; a `say` and a `decide` helper; imports of `copilot.api` inside the helper) and the tests for sending a message and the turn result | Files: tests/test_api.py | Done when: the 4 B1 and 3 B2 tests are red with "no module copilot.api" and nothing else fails
- [x] 4 (B3, B4): tests for the waiting refund and the tools used | Files: tests/test_api.py | Done when: the 4 B3 and 5 B4 tests are red
- [x] 5 (B5, B7): tests for approve, reject and a second decision | Files: tests/test_api.py | Done when: the 9 B5 and 2 B7 tests are red
- [x] 6 (B8 to B11): tests for a message while a refund waits, for decisions that cannot be done, and for `GET /pending` | Files: tests/test_api.py | Done when: the 4 B8, 3 B9/B10 and 4 B11 tests are red
- [x] 7 (B12 to B15): tests for tickets, refunds, the log summary and health | Files: tests/test_api.py | Done when: the 3 B12, 2 B13, 4 B14 and 1 B15 tests are red
- [x] 8 (B16 to B18): tests for the staff token, plus the two small config tests | Files: tests/test_api.py, tests/test_setup.py | Done when: the 11 B16 to B18 tests and `test_staff_token_reads_the_setting` and `test_staff_token_is_hidden_by_mask_text` are red
- [x] 9 (B19): tests for the guardrails through the service (blocked, strikes, leak, personal data, approval, limits, order note) | Files: tests/test_api.py | Done when: the 9 B19 tests are red; each scripted AI answer comes from the guardrail tests of feature 03 (same messages and numbers)
- [x] 10 (B20, B21): tests for the log and for broken steps | Files: tests/test_api.py | Done when: the 5 B20 and 5 B21 tests are red; `test_B20e` runs the same conversation through `cli.main` and through the API
- [x] 11 (B22, B23): tests for one request at a time per chat and for chats not mixing, with a gated fake model (a small subclass inside the test file that waits on an event) | Files: tests/test_api.py | Done when: the 3 B22 and 2 B23 tests are red
- [x] 12 (B24): tests for the input checks | Files: tests/test_api.py | Done when: the 6 B24 tests are red; with tasks 3 to 11 the file holds 89 tests, one per criterion, each named after its ID
- [x] 13 (G8, B11, R27, R28): the five engine tests | Files: tests/test_service.py | Done when: the 5 tests are red (no module copilot.service)

### Refactor: the terminal on the shared engine
- [x] 14 (B2, B3, B11): `copilot/service.py` first part: `PendingRefund`, `TurnResult`, the four error classes, `SORRY_TEXT`, `new_chat_id`, and `ChatService.pending` and `all_pending` read from the saved state, with the store's own `check_refund` numbers | Files: copilot/service.py | Done when: `test_service_waiting_order_is_oldest_first` passes; the others stay red; `service.py` creates no model and has no module-level data
- [x] 15 (B1, B4, B8, B10, B21, B22, R27, R28, G8): `ChatService.send`, `decide_one`, `decide_all`, `_check_decisions`, `_run`, `_refresh_waiting` and the locks | Files: copilot/service.py | Done when: all 5 `test_service.py` tests pass and the whole old suite is still at the baseline, green
- [x] 16 (R27, G8): move `cli._ask_decision` and `cli._answer` onto `ChatService` (live "Using ..." lines through `on_tool`, `decide_all`, `Copilot: ...` printed once) | Files: copilot/cli.py | Done when: `uv run pytest` shows the baseline plus the tests of tasks 13 to 15, all green, with no old test edited; `cli.py` no longer calls `agent.stream` or `agent.get_state` itself
- [x] 17 (R26, R28, R29): move `_chat` and `main` onto `ChatService` (new chat ID from `service.new_chat_id`, the model-error log and the apology from the engine, a refund that already waits is asked first) | Files: copilot/cli.py | Done when: the whole suite is green again, `main`'s signature and every printed line are unchanged, and a hand run of `uv run python -m copilot.cli chat` with a real key answers "Where is my order qb1005?" with "Using get_order..." before the reply (or it is noted as not run because no key is set)

### Endpoints
- [x] 18 (B16 to B18): `staff_token()` in config and the token in `secret_values()` | Files: copilot/config.py | Done when: the 2 config tests pass and the old suite is green; the settings are still read only in `config.py`
- [x] 19 (B1 to B4, B8, B15, B16, B24): `copilot/api.py` part 1: the Pydantic models, `create_app` with `app.state` (store, agent, checkpointer, service, log path, token), `GET /health` and `POST /chat` with the 409 for a waiting refund and the 422 rules | Files: copilot/api.py | Done when: B1a to B1d, B2a to B2c, B3a, B3c, B3d, B4a, B4d, B4e, B8a, B8c, B15a, B16c, B16d and B24a to B24d pass; the other API tests are still red
- [x] 20 (B19 to B21): check the guardrails, the log and broken steps through `/chat` (they should pass with no new code; if one is red, find the gap in `api.py` or `service.py`, never weaken a guardrail) | Files: copilot/api.py, copilot/service.py (only if a test shows a gap) | Done when: B19a to B19f, B20a to B20d, B21a, B21b, B21d and B21e pass
- [x] 21 (B4, B5, B7, B9 to B11, B16, B17, B21, B23, B24): the staff router with the token check, `GET /pending` and `POST /approve` with the error mapping (404 and the three 409 cases) | Files: copilot/api.py | Done when: B4b, B4c, B5a, B5c to B5e, B5g to B5i, B7a, B7b, B8b, B8d, B9a, B9b, B10a, B11a to B11d, B16b, B17a, B17b, B17e, B21c, B23a, B24e and B24f pass
- [x] 22 (B3, B5, B12 to B14, B16 to B20): `GET /tickets`, `GET /refunds`, `GET /logs/summary` on the staff router | Files: copilot/api.py | Done when: B3b, B5b, B5f, B12a to B12c, B13a, B13b, B14a to B14d, B16a, B17c, B17d, B18a, B18b, B19g to B19i and B20e pass
- [x] 23 (B22, B23): check one request at a time per chat and two apps sharing nothing; fix the lock in `service.py` if a test is red (if the log lines mix, stop and report, do not change `logs.py` on your own) | Files: copilot/service.py (only if a test shows a gap) | Done when: B22a to B22c and B23b pass, and the full file `tests/test_api.py` shows 89 passed
- [x] 24 (B16): `main()` that runs uvicorn on 127.0.0.1 with one worker, and the new command in AGENTS.md section 3 | Files: copilot/api.py, AGENTS.md | Done when: `uv run python -m copilot.api` with a good `.env` starts and `GET /health` answers 200, and without a key it prints "Setup problem: ..." and stops (or it is noted as not run because no key is set)

### Finish
- [x] Last: run `uv run pytest`, set the spec status to Done, tick the backend bonus line in README.md if it has one | Done when: all tests are green (the baseline plus 89 API tests plus 5 service tests plus 2 config tests) and nothing else broke
