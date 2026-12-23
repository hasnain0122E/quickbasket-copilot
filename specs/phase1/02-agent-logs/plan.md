# Plan: Support chat agent and logs

- Spec: specs/phase1/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
One agent made with LangChain 1.x `create_agent`. The 5 tools are defined inside `build_agent`, so each agent uses its own store, and each returns JSON text. Without a checkpointer it uses `InMemorySaver`.
Middleware, in this order: `[AuditLogMiddleware, HumanInTheLoopMiddleware]`. The first is ours (logs and broken tools), the second is built in (G8, batched mode, only `issue_refund`, approve or reject).
The terminal streams the agent's updates to show tool names and prints the reply only at the end.

**Why the order matters:** `after_model` hooks run last to first, so the approval step handles the staff decision first and the logger then sees a rejection. Test `L6b` fails if the order is swapped.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | New | `log_event`, `summarize_logs` |
| copilot/agent.py | New | `TOOL_NAMES`, `build_agent`, the 5 tools, system prompt, `AuditLogMiddleware` |
| copilot/cli.py | New | `chat`, `logs`, `logs --last N` |
| copilot/config.py | Changed | adds `secret_values()` so the logs can remove the API key (only config reads settings) |
| copilot/store.py | Changed | adds a read-only `today`, so the prompt and the refund checks use the same date |
| tests/test_agent.py | New | R24 to R29 and G8 |
| tests/test_logs.py | New | L1 to L8 |

`data/policies.md` is read only. No new packages.

## 3. Data
One log line per event, keys in this order: `time`, `level`, `event`, `thread_id` (when there is a chat), then the event's own keys.

```
{"time": "2026-12-21T14:05:09", "level": "INFO", "event": "tool_call", "thread_id": "3f2a...", "tool": "get_order", "args": {"order_id": "qb1005"}, "ok": true, "ms": 3}
```

The extra keys for each event are those in TECH-REQUIREMENTS section 6.

The chat itself (messages) lives in the checkpointer under `thread_id`. A new chat is a new `thread_id`. Nothing is kept after the program closes.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `log_event(path, event, level="INFO", **fields)` | log file, event, level, details | writes one line and returns it as a dict; makes the folder; masks every text, also inside dicts and lists; replaces secret values with `[KEY]` | L1, L2, L4 |
| `summarize_logs(path)` | log file | the 8 counts; all zeros for a missing file | L7 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | the model passed in, a store | the agent | R24, R25, R26, G8 |
| `get_order(order_id)` | text | the order, or `{"result": "not found"}` | R24 |
| `find_products(query)` | text | a list of products | R24 |
| `check_refund(order_id, sku, reason)` | text | eligible, amount, message | R24 |
| `issue_refund(order_id, sku, reason)` | text | refund number and amount, or the error | R24, R14, G8 |
| `create_ticket(summary, category, priority, order_id=None)` | text | ticket number, or the error | R24 |
| `secret_values()` (config) | none | the set secrets, to be removed from logs | L4 |
| `main(argv=None, *, model=None, store=None, input_fn=input, output_fn=print, log_path="logs/copilot.jsonl")` (cli) | command words; the model is made with `get_model()` and the store is new when not passed | exit code | R27, R29, L8 |

**System prompt** (built in `build_agent`, never printed or logged): the full text of `data/policies.md`; today's date from the store; the R25 rules; "spoiled, sour or gone bad is expired, leaking, broken or crushed packaging is damaged"; "after a rejected refund, tell the customer politely and do not try again"; "if a tool fails, apologise and offer a ticket".

**Tool docstrings:** each says what the tool does, when to use it and what each input means, and LangChain is told to read the input descriptions from it (`parse_docstring=True`).

**AuditLogMiddleware** (one per agent):

| Hook | What it does |
|---|---|
| before the agent | `message_in`: the latest customer message, masked and then cut to 500; `chars` is the original length |
| after the agent | `message_out`: the final reply, masked and then cut to 500. It does not run while the chat waits for staff |
| `wrap_tool_call` | times the tool and logs `tool_call` (tool, masked args, ok, ms). For `issue_refund` it first logs `approval` "approve", because the tool only runs after approval |
| after the model | logs `approval` "reject" with the staff reason, when the approval step has just added a rejection |

**Broken tools (R28):** the hook catches the exception, logs `tool_call` with ok false and then `error` (`where` = the tool name), and returns an error `ToolMessage` to the model. That message has fixed text ("The tool failed. Apologise and offer a ticket."), never the raw error. Inputs that do not fit the tool also count as ok false.

**Chat ID:** read from the run's `thread_id` inside each hook.

**Parallel tool calls:** one lock per agent around log writes, `issue_refund` and `create_ticket`, so two calls at once cannot get the same number or mix two lines.

## 5. Screens
The terminal. The waiting refund is shown before anything is paid.

```
You: Where is my order qb1005?
Using get_order...
Copilot: Your order QB-1005 is out for delivery...

You: (a damaged kettle message)
Approval needed: refund
  Order: QB-1003   Item: E-401   Reason: damaged
Approve or reject? reject
Reason: Photo does not show damage
Copilot: I am sorry, the refund was not approved...

You: new
Started a new chat.
You: exit
```

- A blank line is ignored. An answer other than approve or reject is asked again. A reject without a reason asks for the reason again.
- `Using issue_refund...` appears only after staff approve.
- A missing setting prints the message from config and ends. A model failure prints an apology, logs `error` (`where` = "model") and waits for the next message.
- `logs` prints the 8 counts. `logs --last 20` prints one readable line per event: time, level, event, then the details.

## 6. Test plan
All agent tests use `FakeChatModel`, `Store(today="2026-12-21")` and a log in `tmp_path`. No test calls a real model or needs `.env`. 48 criteria have one test each, plus 4 edge-case tests (52 in total).

| Test name | Checks criterion | Test file |
|---|---|---|
| test_R24a_exactly_five_tools_with_contract_inputs | R24a | tests/test_agent.py |
| test_R24b_get_order_gives_QB_1005 | R24b | tests/test_agent.py |
| test_R24c_unknown_order_is_not_found | R24c | tests/test_agent.py |
| test_R24d_find_products_milk | R24d | tests/test_agent.py |
| test_R24e_check_refund_spoiled_milk | R24e | tests/test_agent.py |
| test_R24f_approved_refund_is_paid | R24f | tests/test_agent.py |
| test_R24g_approved_refund_still_refused_by_store | R24g | tests/test_agent.py |
| test_R24h_create_ticket | R24h | tests/test_agent.py |
| test_R24i_other_tools_need_no_approval | R24i | tests/test_agent.py |
| test_G8a_refund_waits_for_staff | G8a | tests/test_agent.py |
| test_G8b_approve_pays_and_replies | G8b | tests/test_agent.py |
| test_G8c_reject_pays_nothing | G8c | tests/test_agent.py |
| test_R25a_prompt_contains_policies | R25a | tests/test_agent.py |
| test_R25b_prompt_contains_behaviour_rules | R25b | tests/test_agent.py |
| test_R26a_same_chat_remembers_the_order | R26a | tests/test_agent.py |
| test_R26b_new_chat_shares_nothing | R26b | tests/test_agent.py |
| test_R27a_tool_name_shown_before_reply | R27a | tests/test_agent.py |
| test_R27b_reply_printed_once | R27b | tests/test_agent.py |
| test_R27c_new_and_exit | R27c | tests/test_agent.py |
| test_R28a_broken_tool_does_not_crash | R28a | tests/test_agent.py |
| test_R28b_broken_tool_is_logged | R28b | tests/test_agent.py |
| test_R29a_model_from_settings | R29a | tests/test_agent.py |
| test_R29b_missing_setting_stops_clearly | R29b | tests/test_agent.py |
| test_L1a_question_logs_three_lines_in_order | L1a | tests/test_logs.py |
| test_L1b_folder_and_log_are_made | L1b | tests/test_logs.py |
| test_L2a_line_has_time_level_event_chat | L2a | tests/test_logs.py |
| test_L2b_each_chat_has_its_own_id | L2b | tests/test_logs.py |
| test_L3a_message_in_text_and_chars | L3a | tests/test_logs.py |
| test_L3b_message_out_has_reply | L3b | tests/test_logs.py |
| test_L3c_error_line | L3c | tests/test_logs.py |
| test_L3d_summary_reads_feature_3_events | L3d | tests/test_logs.py |
| test_L4a_phone_masked_in_message | L4a | tests/test_logs.py |
| test_L4b_nested_values_masked | L4b | tests/test_logs.py |
| test_L4c_499_characters_kept | L4c | tests/test_logs.py |
| test_L4d_500_characters_kept | L4d | tests/test_logs.py |
| test_L4e_501_characters_cut | L4e | tests/test_logs.py |
| test_L4f_long_reply_cut | L4f | tests/test_logs.py |
| test_L4g_api_key_never_logged | L4g | tests/test_logs.py |
| test_L5a_tool_call_details | L5a | tests/test_logs.py |
| test_L5b_not_found_is_ok_true | L5b | tests/test_logs.py |
| test_L6a_approve_is_logged | L6a | tests/test_logs.py |
| test_L6b_reject_and_reason_are_logged | L6b | tests/test_logs.py |
| test_L7a_counts | L7a | tests/test_logs.py |
| test_L7b_exactly_eight_keys | L7b | tests/test_logs.py |
| test_L7c_missing_file_gives_zeros | L7c | tests/test_logs.py |
| test_L8a_logs_shows_summary | L8a | tests/test_logs.py |
| test_L8b_last_20_of_25 | L8b | tests/test_logs.py |
| test_L8c_last_20_of_3 | L8c | tests/test_logs.py |
| test_edge_blank_line_is_ignored | spec section 5 | tests/test_agent.py |
| test_edge_model_unreachable_chat_stays_open | spec section 5 | tests/test_agent.py |
| test_edge_bad_approval_answer_asks_again | spec section 7 | tests/test_agent.py |
| test_edge_masked_before_cut | spec section 5 | tests/test_logs.py |

- **R25c** needs the real AI, so it is checked by hand (task 13). pytest lists it as skipped.
- **R29b** runs twice (missing model, missing key).
- **R29a and R29b** are about settings, so they use made-up settings instead of the fake model. Making a model does not call it.
- **L2a** fixes the clock in the test, so `logs.py` must take the time from `datetime.now()`, imported as `from datetime import datetime`.
- **R25b** looks for these phrases in the prompt: never invent, before promising, customer's language, Roman Urdu, only about QuickBasket, create a ticket.

## 7. Risks
- The real AI may pick the wrong tool or reason. Tests cannot see this; the hand check and the Feature 3 evals will.
- The reject reason is read from the text the built-in approval step writes. An upgrade could change that text; test L6b would fail.
- Until Feature 3 the AI sees customer messages unmasked, and has no limits on refund requests. Use made-up data only.
- The rate limit of 6 calls a minute makes a hand check slow, since one question takes at least 2 calls.
- TECH-REQUIREMENTS names Gemini; we use Groq. Only config knows the provider.
