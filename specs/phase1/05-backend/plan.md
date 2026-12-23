# Plan: Backend service (bonus)

- Spec: specs/phase1/05-backend/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 0. Spec change needed first (task 2)
One decision made after the spec was written changes its text, so the spec gets v2 before any test or code.

| # | Change | Where in the spec |
|---|---|---|
| 1 | The list of refunds waiting for staff is `GET /pending` (the first draft called it by an older name; decided by the lead). Only the name changes; the rule, the 7 keys, the order (oldest first) and the token requirement stay. | B11, B16 (list of staff endpoints), B8b, B11a to B11d, section 5, section 7 (row "Which extra endpoints") |

Not changed: B17f (a minimum token length) is **not** added, because it was not approved. See the risks (section 7).

### What was checked before planning
The two docs pages do not state some facts the plan depends on, so they were tried in a scratch script outside the repo (nothing was added to the project):

| Fact | Result |
|---|---|
| The saved state shows a waiting refund: `agent.get_state(config).interrupts` | Yes. One interrupt whose `.value["action_requests"]` has the tool name and args. A chat that was never used gives an empty tuple. After `Command(resume=...)` it is empty again and the refund is recorded. It is read from the checkpointer, not from the stream, so another request can read it. |
| A dependency on a router answers 401 before a body error becomes 422 | Yes: wrong body and no token gives 401; wrong body and a good token gives 422 (B17e is safe). |
| `HTTPException(409, detail={...})` | The body is `{"detail": {...}}` (B8, B10 shape). |

From the LangChain human-in-the-loop page: this project uses the default **batched** mode (one pause per model turn holds all `action_requests`). The decisions go in one list, in the same order. The page warns that if one of several decisions is invalid, the others can run while their pauses still show as pending, and answering again would run them twice. So the service **checks every decision before it resumes** (section 4, `_check_decisions`). From the FastAPI testing page: `TestClient` needs `httpx`; headers go in `headers=`, a body in `json=`; tests are plain `def`. It says nothing about threads, so B22 uses separate threads with a small helper, and the first run shows if it is safe.

## 1. Approach
**One engine, two front ends.** The terminal and the service must not behave differently, so the logic that runs a message, detects the approval pause and resumes lives once, in a new `copilot/service.py`. `cli.py` and `api.py` are thin: the CLI prints and asks, the API turns the engine's answer into JSON.

- `ChatService(agent, store, log_path)` is one object per running program. It holds the agent, the store, the set of chats it has seen, the order of waiting refunds and one lock per chat. `main()` makes one for the terminal and `create_app()` makes one for the service. No module-level data (AGENTS.md section 13).
- `ChatService.send` runs a customer message. `decide_one` and `decide_all` resume a waiting refund. All return a `TurnResult` (B2). The plain-Python checks (B8 to B10, B22) are in the engine, so the terminal gets them too.
- The checkpointer stays the only truth about a chat. The engine reads the waiting refunds from the saved state and keeps only the order in which chats started to wait (for B11).
- **The CLI keeps its behaviour.** It still prints "Using ...", asks "Approve or reject?" and prints `Copilot: ...`. Tool lines are printed live through an `on_tool` callback the engine calls, so R27a still shows them before the reply. All existing tests must stay green after the refactor (tasks 16 and 17).
- **The API** is `create_app(model=None, store=None, log_path=DEFAULT_LOG_PATH)` in new `copilot/api.py`. If `model` is none it calls `get_model()` from `config.py`; if `store` is none it makes `Store()`. It makes its own `InMemorySaver`, calls `build_agent(model, store, checkpointer, log_path)` (unchanged) and one `ChatService`, and keeps `store`, `agent`, `checkpointer`, `service`, `log_path` and the staff token in `app.state`. Routes are plain `def` functions (FastAPI runs them in its thread pool; the agent is synchronous). `main()` in `api.py` runs it with uvicorn on 127.0.0.1, one worker.
- **The staff token** is read once by `create_app` through a new `staff_token()` in `config.py` (the only file that reads settings). Tests set it with `monkeypatch.setenv("STAFF_TOKEN", ...)`; "no token" is `monkeypatch.delenv`. A dependency on a router holding the 5 staff routes checks the header first. `/chat` and `/health` are on a router without it.
- **Errors** are FastAPI's default `{"detail": ...}`. The engine raises small error classes; `api.py` maps them: waiting refund → 409 with the refund, nothing waiting → 409, several waiting → 409 with the list, never-seen chat → 404.
- **Pydantic models** are used for every request body and every response (`ChatRequest`, `ApproveRequest`, `TurnResponse`, `PendingResponse`). `/tickets`, `/refunds` and `/logs/summary` return the store's and the log's own data without a model, so their shapes cannot drift (B12 to B14).

### Middleware order
Not changed. The service uses `build_agent`, so it gets the same agent and the same order as the terminal. The existing order test stays and covers both:

1. `AuditLogMiddleware` (L3, L6)
2. `PrivacyMiddleware` (G7)
3. `HumanInTheLoopMiddleware` (G8): before the limits, so they are checked before staff are asked
4. `ReplyingModelCallLimit` (G9)
5. `ReplyingToolCallLimit` (G9)
6. `GuardrailMiddleware` (G1 to G4, G6)

No middleware is added. The token check is a web dependency, not agent middleware.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/service.py | New | `ChatService`, `TurnResult`, `PendingRefund`, the error classes, `SORRY_TEXT`, `new_chat_id` (moved from `cli.py`) |
| copilot/api.py | New | `create_app`, request and response models, the 7 routes, the token check, `main()` for uvicorn |
| copilot/cli.py | Changed | `_answer`, `_ask_decision`, `_chat`, `main` use `ChatService`; printed text and `main`'s signature do not change |
| copilot/config.py | Changed | new `staff_token()`; `secret_values()` also returns the token (B18) |
| pyproject.toml, uv.lock | Changed | `uv add fastapi uvicorn`, `uv add --dev httpx` (task 1) |
| tests/test_api.py | New | one test per B criterion (section 6) |
| tests/test_service.py | New | five engine tests the API cannot show alone |
| tests/test_setup.py | Changed | two small tests for `staff_token()` and `secret_values()` |
| tests/test_agent.py, test_logs.py | Not changed | they run `cli.main` and must pass after the refactor |
| tests/fakes.py | Not changed | the fake model is enough; a gated variant for B22 lives inside `test_api.py` |
| AGENTS.md | Changed (one line, task 24) | adds `uv run python -m copilot.api` to section 3 |
| specs/05-backend/spec.md | Changed (task 2) | section 0 |

`agent.py`, `guardrails.py`, `store.py`, `logs.py` and `safety.py` are only used. Nothing changes in them, so the contract in TECH-REQUIREMENTS sections 4 to 6 is untouched.

## 3. Data
Nothing new is stored on disk. In memory, inside one `ChatService`:
```
_seen:    set of thread IDs that got a message                              (B1c, B9b)
_waiting: dict thread_id -> number, in the order the chat started to wait    (B11)
_locks:   dict thread_id -> Lock, made on first use under one guard lock     (B22)
```
What a waiting refund is, and everything about a chat, is read from the checkpointer. In `app.state`: `store`, `agent`, `checkpointer`, `service`, `log_path`, `staff_token`.

The turn result (B2), for the kettle example (B3a):
```
{
  "status": "approval_needed",
  "thread_id": "qkzmwhgdtyabxcpe",
  "reply": null,
  "pending": [{
    "thread_id": "qkzmwhgdtyabxcpe", "order_id": "QB-1003", "sku": "E-401",
    "reason": "damaged", "amount": 6500, "eligible": true,
    "message": "<the store's own message>"
  }],
  "tools_used": ["check_refund"]
}
```
A 409 for B8 or B10 is `{"detail": {"message": "A refund is waiting for staff.", "pending": [ ...the same items... ]}}`. Other errors are `{"detail": "text"}`; a 422 is FastAPI's standard list.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `PendingRefund` (dataclass, frozen) | `thread_id`, `order_id`, `sku`, `reason`, `amount`, `eligible`, `message` | one waiting refund | B3 |
| `TurnResult` (dataclass, frozen) | `status`, `thread_id`, `reply`, `pending`, `tools_used` | the answer of one step | B2 |
| `RefundWaiting`, `NothingWaiting`, `SeveralWaiting`, `UnknownChat` (errors) | the pending list or the thread ID | raised by the engine, mapped to 409, 409, 409, 404 | B8 to B10 |
| `new_chat_id()` | none | 16 random letters | B1, R26 |
| `ChatService(agent, store, log_path)` | | the engine | |
| `ChatService.send(thread_id, text, on_tool=None)` | chat ID, customer text | `TurnResult`. Under the chat's lock: marks the chat as seen; if a refund waits raises `RefundWaiting` (the AI is not asked, nothing is logged); else runs the message | B1, B8, B19, B22 |
| `ChatService.decide_one(thread_id, decision, on_tool=None)` | chat ID, one decision (`{"type": "approve"}` or `{"type": "reject", "message": reason}`) | `TurnResult`. Under the lock: `UnknownChat` if never seen, `NothingWaiting` if none waits, `SeveralWaiting` if more than one, else resumes | B5 to B7, B9, B10, B22 |
| `ChatService.decide_all(thread_id, decisions, on_tool=None)` | chat ID, one decision per waiting refund | `TurnResult`. Same checks; the number of decisions must equal the number of waiting refunds. The terminal uses it because staff see all refunds there | G8 |
| `_check_decisions(decisions, waiting)` | the list and the waiting refunds | nothing, or raises `ValueError` before anything runs: wrong count, a type other than approve or reject, or a reject without a reason. Needed because LangChain can run the valid decisions of a bad batch | G8 |
| `ChatService.pending(thread_id)` | chat ID | the waiting refunds of that chat from the saved state, each with the store's own `check_refund` result (amount 0 when not eligible) | B3, G8 |
| `ChatService.all_pending()` | none | every waiting refund of every chat, oldest first; a chat that no longer waits is dropped | B11 |
| `ChatService._run(thread_id, payload, on_tool, approved)` | chat ID, the first input or a `Command(resume=...)`, a callback, the number of approved refunds | `TurnResult`. Streams the agent as `cli._answer` does today: collects tool names from `AIMessage.tool_calls` (never `issue_refund`), finds the `__interrupt__`, reads the final reply from `get_state(...).values["messages"][-1].text`. `issue_refund` is added to `tools_used` once per approved refund, before the run. Any exception becomes `SORRY_TEXT` and one `error` log line (`where="model"`), then the waiting state is re-read | B2, B4, B6, B21, R27, R28 |
| `ChatService._refresh_waiting(thread_id)` | chat ID | puts the chat in `_waiting` when it waits, removes it when not | B11 |
| `ChatService._lock_for(thread_id)` | chat ID | that chat's lock | B22 |
| `ChatRequest`, `ApproveRequest` (Pydantic) | JSON body | `thread_id: str \| None` with pattern `^[A-Za-z]{1,64}$`; `message: str`; `decision: Literal["approve", "reject"]`; a reject with an empty or spaces-only `reason` is a validation error | B1, B5, B24 |
| `TurnResponse`, `PendingResponse` (Pydantic) | engine results | exactly the 5 keys of B2 and the 7 keys of B3 | B2, B3 |
| `staff_token()` (config) | none | the STAFF_TOKEN setting, or `""` | B16, B17 |
| `require_staff(request, x_staff_token)` (api) | the header | nothing, or raises 401 with one fixed text. Compares with `secrets.compare_digest`; an app with no token always raises 401. The text never holds a token | B16 to B18 |
| `create_app(model=None, store=None, log_path=DEFAULT_LOG_PATH)` | as in section 1 | a new `FastAPI` app with its own store, agent, checkpointer and service in `app.state` | B23 |
| `chat(body)` | `ChatRequest` | `TurnResponse`. Makes an ID if none, calls `send`, maps `RefundWaiting` to 409 | B1, B8 |
| `approve(body)` | `ApproveRequest` | `TurnResponse`. Calls `decide_one`; maps the errors | B5 to B10 |
| `pending()` | none | list of `PendingResponse` from `all_pending()` | B11 |
| `tickets()`, `refunds()` | none | `store.list_tickets()`, `store.list_refunds()` unchanged | B12, B13 |
| `logs_summary()` | none | `summarize_logs(log_path)` unchanged | B14 |
| `health()` | none | `{"status": "ok"}` | B15 |
| `main()` (api) | none | `get_model()`, prints "Setup problem: ..." and returns 1 on `ConfigError`, else runs uvicorn for `create_app(model)` on 127.0.0.1:8000, one worker | B16 |
| `cli._answer(service, line, thread_id, input_fn, output_fn)` | the engine and staff's input and output | prints tool lines live, asks for each waiting refund with `_ask_decision(pending, input_fn, output_fn)`, calls `decide_all`, prints `Copilot: ...`. If a refund already waits (after an error) it asks for it first | R27, G8 |

Notes:
- **The refund amount never comes from the AI.** `PendingRefund` is built from the store's `check_refund`, as `_ask_decision` does today (B3d, G8). The AI's arguments only say which order, item and reason.
- **Order of checks in `decide_one`**, inside the chat's lock: never seen → 404; nothing waits → 409; more than one → 409 with the list; then resume. Check and resume share one lock, so two decisions at the same moment make one resume and one 409 (B22c).
- **The apology text** is the CLI's `SORRY` without the `Copilot: ` prefix, moved to `service.py` as `SORRY_TEXT`. The CLI prints `Copilot: ` plus it.
- **Error logging:** the engine writes the `error` line with `log_event` (same fields the CLI writes today). `_chat` in the CLI keeps only end of input and Ctrl+C.
- Each rule in code gets a comment with its number, for example `# B8`.

## 5. Screens
No screen. Routes (all JSON):

| Route | Token | Answer |
|---|---|---|
| `POST /chat` `{"thread_id"?, "message"}` | no | turn result (200), 409 when a refund waits, 422 |
| `POST /approve` `{"thread_id", "decision", "reason"?}` | yes | turn result (200), 404, 409, 422 |
| `GET /pending` | yes | list of 7-key refunds, oldest first |
| `GET /tickets` | yes | the store's ticket list |
| `GET /refunds` | yes | the store's refund list |
| `GET /logs/summary` | yes | the 8 counts |
| `GET /health` | no | `{"status": "ok"}` |

A staff request sends the header `X-Staff-Token`. Without a good one the answer is 401 with the same body every time. The terminal looks the same as today:
```
You: Refund the kettle in QB-1003, it is damaged
Using check_refund...
Approval needed: refund
  Order: QB-1003   Item: E-401   Reason: damaged   Amount: Rs 6,500
Approve or reject? approve
Using issue_refund...
Copilot: Your refund RF-0001 for Rs 6,500 has been approved.
```

## 6. Test plan
All tests use `FakeChatModel` and `TestClient`, never the network and never `.env`. The test token is "test-staff-token", set with `monkeypatch.setenv("STAFF_TOKEN", ...)` before `create_app`. Logs go to `tmp_path`. Helpers in `test_api.py` import `copilot.api` inside the helper, so a missing module makes each test fail on its own (red) and not the whole file. A gated fake model (a small subclass of `FakeChatModel` that waits on a `threading.Event`) is used for B22 only. Expected values come from the brief, `data/` and the spec, never from running the code.

### tests/test_api.py (89 tests, one per criterion)
| Group | Test names (each `test_<ID>_...`) | Criteria |
|---|---|---|
| Sending a message | `test_B1a_new_chat_gets_an_id_and_reply`, `test_B1b_same_thread_remembers`, `test_B1c_unseen_thread_id_starts_that_chat`, `test_B1d_threads_do_not_mix` | B1a to B1d |
| Turn result | `test_B2a_exact_five_keys`, `test_B2b_finished_step_shape`, `test_B2c_waiting_step_shape` | B2a to B2c |
| Waiting refund | `test_B3a_kettle_refund_waits_with_store_numbers`, `test_B3b_nothing_paid_while_waiting`, `test_B3c_ineligible_refund_shows_zero`, `test_B3d_amount_comes_from_the_store` | B3a to B3d |
| Tools used | `test_B4a_issue_refund_not_listed_before_approval`, `test_B4b_issue_refund_listed_after_approve`, `test_B4c_reject_lists_no_tool`, `test_B4d_no_tool_gives_empty_list`, `test_B4e_repeated_tool_is_listed_twice` | B4a to B4e |
| Decision | `test_B5a_approve_pays_and_replies`, `test_B5b_refund_list_after_approve`, `test_B5c_reject_pays_nothing`, `test_B5d_reject_needs_a_reason`, `test_B5e_approve_ignores_reason`, `test_B5f_store_still_refuses_day_8`, `test_B5g_approve_is_logged_with_thread_id`, `test_B5h_reject_is_logged_with_reason`, `test_B5i_second_refund_waits_again` | B5a to B5i |
| One decision only | `test_B7a_second_approve_is_409`, `test_B7b_approve_after_reject_is_409` | B7a, B7b |
| Message while waiting | `test_B8a_message_while_waiting_is_409`, `test_B8b_refund_still_waiting_after_409`, `test_B8c_other_chat_is_not_blocked`, `test_B8d_chat_resumes_after_decision` | B8a to B8d |
| Cannot decide | `test_B9a_nothing_waiting_is_409`, `test_B9b_unknown_chat_is_404`, `test_B10a_two_waiting_refunds_are_409_with_both` | B9a, B9b, B10a |
| Waiting list | `test_B11a_two_chats_oldest_first`, `test_B11b_decided_refund_leaves_the_list`, `test_B11c_empty_when_nothing_waits`, `test_B11d_numbers_come_from_the_store` | B11a to B11d (route `/pending`) |
| Tickets and refunds | `test_B12a_tickets_empty`, `test_B12b_ticket_exact_shape`, `test_B12c_three_blocks_make_a_ticket`, `test_B13a_refunds_empty`, `test_B13b_refunds_plain_list` | B12a to B13b |
| Log summary | `test_B14a_new_log_all_zero`, `test_B14b_one_question_counts`, `test_B14c_approved_and_rejected_counts`, `test_B14d_blocked_counts` | B14a to B14d |
| Health | `test_B15a_health_needs_no_token` | B15a |
| Token | `test_B16a_staff_routes_work_with_token`, `test_B16b_approve_works_with_token`, `test_B16c_chat_needs_no_token`, `test_B16d_health_needs_no_token`, `test_B17a_approve_without_token_is_401`, `test_B17b_wrong_token_is_401`, `test_B17c_no_token_in_settings_is_401_everywhere`, `test_B17d_all_401_bodies_are_equal`, `test_B17e_no_token_is_401_not_404`, `test_B18a_token_is_nowhere_in_the_log`, `test_B18b_wrong_token_is_nowhere` | B16a to B18b |
| Guardrails | `test_B19a_jailbreak_gets_refusal_reply`, `test_B19b_empty_message_is_blocked_not_422`, `test_B19c_too_long_is_blocked_and_cut_in_log`, `test_B19d_third_block_flags_the_chat`, `test_B19e_leak_is_replaced`, `test_B19f_phone_is_hidden_both_ways`, `test_B19g_refund_never_paid_without_approve`, `test_B19h_third_refund_gets_limit_reply`, `test_B19i_order_note_cannot_pay_a_refund` | B19a to B19i |
| Log | `test_B20a_message_lines_in_order_with_thread_id`, `test_B20b_phone_is_masked_in_log`, `test_B20c_long_message_is_cut_to_500`, `test_B20d_blocked_message_lines`, `test_B20e_cli_and_api_logs_are_equal` | B20a to B20e |
| Broken steps | `test_B21a_model_error_is_a_200_apology`, `test_B21b_chat_continues_after_error`, `test_B21c_error_after_approve_is_an_apology`, `test_B21d_error_line_has_no_key_or_token`, `test_B21e_broken_tool_is_ok_false` | B21a to B21e |
| Concurrency | `test_B22a_same_chat_is_one_at_a_time`, `test_B22b_other_chat_does_not_wait`, `test_B22c_double_approve_pays_once` | B22a to B22c |
| Chats do not mix | `test_B23a_decision_for_other_chat_is_refused`, `test_B23b_two_apps_share_nothing` | B23a, B23b |
| Input checks | `test_B24a_missing_message_is_422`, `test_B24b_number_message_is_422`, `test_B24c_bad_thread_id_is_422_and_not_logged`, `test_B24d_thread_id_64_ok_65_422`, `test_B24e_bad_decision_is_422`, `test_B24f_missing_fields_on_approve_are_422` | B24a to B24f |

`test_B20e` runs the same prepared conversation through `cli.main` and through the API and compares the two logs without `time` and `thread_id`. `test_B22a` also reads every log line as JSON, to notice two writers mixing lines.

### tests/test_service.py (the engine, without the web)
| Test name | Checks |
|---|---|
| `test_service_send_returns_reply_and_tools` | B1, B4 on the engine alone |
| `test_service_waiting_order_is_oldest_first` | B11 (`all_pending` order) |
| `test_service_decide_all_needs_one_valid_decision_per_refund` | G8: wrong count, bad type or a reject without a reason raise before anything runs, and nothing is paid |
| `test_service_error_is_logged_once_as_model_error` | R28, B21 (one `error` line, not two) |
| `test_service_on_tool_is_called_in_order` | R27 (live tool lines) |

### tests/test_setup.py (two small additions)
`test_staff_token_reads_the_setting` and `test_staff_token_is_hidden_by_mask_text` (L4, B18).

### Existing tests
`test_agent.py` and `test_logs.py` run `cli.main` (R27, G8, R28, L8). They must pass unchanged after the refactor. If one fails, check the spec first (AGENTS.md section 9); do not edit the test only to make it pass.

## 7. Risks
- **The refactor touches the working terminal chat.** If `cli._answer` changes behaviour, a hidden CLI test could fail. Mitigation: the refactor is two small tasks (16, 17) that change only `cli.py`, run the whole suite after each, and come before any API code. `main`'s signature and all printed text stay the same.
- **A step that breaks after staff approve (B21c).** The refund may be recorded but the reply fails, or the pause may still be saved. The engine re-reads the saved state after every run, so `/pending` stays true, and the answer is the apology with status `reply`, as the spec says. This is a known rough edge, not hidden.
- **A short token hides letters in the log.** `secret_values()` replaces the token with `[KEY]` everywhere. A token like `a` would damage every log line. A minimum length (formerly B17f) was not approved, so it is not in the spec; the real token must be long and random. Raise it again if you want the rule.
- **Log writes from several threads.** The agent's log has its own lock and the engine writes its `error` line with `log_event`. Lines are short and appended, but two writers could interleave on Windows. `test_B22a` reads every line as JSON to notice this. If it fails, the fix is one lock inside `log_event`, a change to `logs.py` that needs approval (the file is in the contract).
- **A blocked caller on the thread pool.** A request waiting for a chat's lock keeps one pool thread. Many parallel messages to one chat could fill the pool. Accepted for a staff tool.
- **State is memory.** A restart loses chats, waiting refunds, tickets and refunds (spec section 6). More than one worker would split the memory, so `main()` never sets workers.
- **`/approve` moves money.** The token is the only protection and it travels in a header: use HTTPS when it goes online. Wrong tokens are not rate-limited.
- **`TestClient` and threads.** The docs do not say it is thread-safe. If B22 is flaky because of the client and not the service, the test uses one client per thread.
- **Noticing a problem:** `B3d` fails if the amount ever comes from the AI; `B7a` and `B22c` fail if a refund can be paid twice; `B17a` to `B17e` fail if a staff route works without the token; `B20e` fails if the terminal and the service ever log differently; the existing `test_agent.py` tests fail if the refactor changed the terminal.
