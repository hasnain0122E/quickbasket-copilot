# Plan: Frontend (bonus)

- Spec: specs/phase1/06-frontend/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
**One static page, served by the service, no build step, no new package.** Plain HTML, CSS and JavaScript in a new folder `copilot/web/`. The service (`copilot/api.py`) serves `index.html` at `/` and the other files under `/static/` (FastAPI's `StaticFiles`, which refuses paths outside its folder). The page calls the same service on the same address, so there is no CORS (feature 05, section 6).

**Logic apart from the screen.** Everything that is a decision (can this message be sent, which text for an error, how to show an amount, what body to send, what happens with a turn result) is a small pure function in `copilot/web/logic.js`. It touches no page element, so Node can test it without a browser. `app.js` only connects those functions to the page and to `fetch`. This keeps the tests honest: they test the real file, not a copy.

**Safety by construction.**
- The page never uses `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval` or `document.write`. All text goes in with `textContent` (F9). A test reads the script and fails if one appears.
- A Content-Security-Policy header on the page allows only the same origin (`default-src 'self'`, no inline script, no inline style attribute, `frame-ancestors 'none'`). So even a bug could not load something from another site (F2). Other headers: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on the page.
- The staff token lives in one JavaScript variable and in `sessionStorage` (this tab only, gone when the tab closes). It is sent only as the header `X-Staff-Token`. The token field is a password field, cleared after use (F18). The only value in `localStorage` is the theme (F27). A test reads the script for these rules.
- The page is the staff's view of what the customer wrote, so message text is shown as typed. Masking is the service's job for the AI and the log.

**What the service already gives** (nothing changes in B1 to B24): the turn result (B2), pending refunds with store numbers (B3), `/pending` (B11), tickets, refunds, summary, health, and 401/404/409/422 errors. The one limit the page cannot get around is B10 (several waiting refunds in one chat cannot be decided by `/approve`): the page shows them and says to use the terminal (F24).

### Middleware order
Not changed. The agent, its middleware and its order are built by `build_agent` as before; the existing order test covers it. The page adds only a web layer (static files and headers) around the service.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/web/index.html | New | The page structure: header, chat panel, staff panel with 4 tabs, templates for cards |
| copilot/web/styles.css | New | The look: theme colours (light and dark), layout, responsive rules, focus marks, reduced motion |
| copilot/web/logic.js | New | Pure functions (section 4), usable in the browser (`window.QB`) and in Node (`module.exports`) |
| copilot/web/app.js | New | Connects logic.js to the page: state, `fetch`, rendering, timers, keyboard |
| copilot/api.py | Changed | `GET /` and `/static` plus the page's security headers; no route changes |
| tests/test_web.py | New | Python tests of serving, safety and structure (F1 to F4, F5a, F9, F10, F11, F18, F27, F29, F30) |
| tests/test_web_logic.py | New | Runs `logic.js` in Node and checks every pure function (F5b to F26). Skips with a clear reason if Node is not installed |
| tests/js/run_logic.js | New | A tiny Node runner: reads a JSON call from the command line and prints the JSON result |
| README.md, AGENTS.md | Changed | How to open the page (task 11) |
| specs/06-frontend/* | New | This feature's spec, plan and tasks |

`agent.py`, `service.py`, `store.py`, `logs.py`, `guardrails.py`, `safety.py`, `cli.py` and `config.py` are not touched. The contract (TECH-REQUIREMENTS sections 4 to 6) is unchanged.

## 3. Data
Nothing is stored on disk. In the page's memory (`state` in app.js):
```
threadId:  the current chat's ID, or null            (F7)
waiting:   the pending refunds of the current chat   (F12, F13)
busy:      true while a request for a reply runs     (F5)
token:     the staff token, or ""                    (F18)
tab:       approvals | tickets | refunds | logs      (F20, F21)
lists:     pending, tickets, refunds, summary        (F20 to F22)
```
`sessionStorage["qb-token"]` holds the token for this tab (F18). `localStorage["qb-theme"]` holds `light` or `dark` (F27).

Element ids that the tests and the script rely on:
`service-status`, `theme-toggle`, `chat-form`, `message-input`, `send-button`, `char-count`, `messages` (role `log`, aria-live polite), `typing`, `new-chat`, `chat-id`, `examples` (buttons with `data-example`), `token-form`, `token-input`, `token-button`, `lock-note`, `refresh-button`, tabs `tab-approvals`, `tab-tickets`, `tab-refunds`, `tab-logs`, count `approvals-count`, panels `panel-approvals`, `panel-tickets`, `panel-refunds`, `panel-logs`, and `toast` (a polite status line for short notices).

## 4. Functions (logic.js, all pure)
| Function | Input | Output | Rules |
|---|---|---|---|
| `formatRs(amount)` | number | `"Rs 6,500"` (thousands marks, whole rupees) | F12 |
| `shortId(threadId)` | text | the first 6 letters, or "" | F7 |
| `canSend(text, busy, waiting)` | message, bool, pending list | true only when the trimmed text is not empty, not busy, and nothing waits | F5, F6, F13 |
| `sendBlockedReason(text, busy, waiting)` | same | `""` or a short reason for the box ("A refund is waiting for staff.") | F13 |
| `countState(length)` | number | `{text: "37 / 1000", warn: false}`; warn is true over 1000 | F6 |
| `buildChatBody(message, threadId)` | text, ID or null | `{message}` plus `thread_id` when there is an ID | F5, F7 |
| `toolLabels(toolsUsed)` | list | the same list, in order, one label per call | F8 |
| `reduceTurn(state, turn)` | `{threadId, waiting}` and a turn result | `{threadId, waiting, reply, toolLabels, needsApproval}`; the chat ID is kept from the answer | F7, F12, F16 |
| `cardLines(item)` | pending refund | the text lines of the card: order, item, reason, amount (via `formatRs`), eligibility and the store's message | F12, F14 |
| `approveLabel(item, step)` | refund, `idle` or `confirm` | `"Approve"`, `"Approve anyway"`, or `"Confirm approve Rs 6,500"` | F14, F15 |
| `nextApproveStep(step)` | `idle` / `confirm` / `sending` | the next step; `sending` stays `sending` | F15 |
| `canReject(reason)` | text | true when the trimmed reason is not empty | F15 |
| `canDecide(token)` | text | true when a token is set | F15, F18 |
| `decisionBody(threadId, decision, reason)` | ID, `approve`/`reject`, text | `{thread_id, decision}` plus `reason` for a reject | F15 |
| `staffHeaders(token)` | text | `{"X-Staff-Token": token}`, or `{}` when none | F18 |
| `belongsToCurrentChat(current, other)` | two IDs | true when equal | F17 |
| `errorMessage(status, detail)` | status number (0 = no connection), body detail | a short sentence, never raw JSON | F19, F25 |
| `conflictPending(detail)` | a 409 detail | the pending list inside it, or `[]` | F13, F24 |
| `conflictNotice(detail)` | a 409 detail | a sentence; for 2 or more refunds it says to use the terminal | F24 |
| `healthState(status)` | number, 0 for failure | `{running: bool, text}` | F26 |
| `shouldPoll(hidden, token)` | bool, text | true only when visible and a token is set | F23 |
| `totalPaid(refunds)` | refund list | the sum of amounts | F21 |
| `ticketOrder(ticket)` | ticket | the order ID, or `"-"` when none | F21 |
| `emptyText(kind)` | `pending`/`tickets`/`refunds` | "No refunds yet" and the like | F22 |
| `summaryRows(summary)` | the 8 counts | `[ [plain name, number], ... ]` in a fixed order | F21 |

app.js (browser only, not unit tested; checked by tests of its text and by the browser check):
| Function | What it does |
|---|---|
| `api(path, options)` | `fetch` to the same address; adds the token header for staff paths; returns `{status, data}`; a network failure is status 0 |
| `sendMessage()` | reads the box, shows the message, calls `/chat`, applies `reduceTurn`, handles 409 |
| `decide(item, decision, reason)` | calls `/approve`, shows the reply in the chat when it belongs to the current chat, else a short note (F17) |
| `renderMessages`, `renderCard`, `renderLists` | build elements with `createElement` and `textContent` only |
| `setToken`, `forgetToken` | keep the token in memory and `sessionStorage`; clear the field |
| `refreshStaff()`, `startTimers()` | read `/pending`, `/tickets`, `/refunds`, `/logs/summary`; 10 s staff timer; 30 s health timer; skip when `shouldPoll` is false |
| `applyTheme()` | light or dark from the system or the saved choice |

## 5. Screens
```
+--------------------------------------------------------------------------+
| QuickBasket Support Copilot   (staff tool)      * Service running  [Moon]|
+----------------------------------------+---------------------------------+
| Chat   chat id: qkzmwh   [New chat]    | Staff                           |
|                                        | [token ........] [Unlock]       |
|  (customer bubble)  Refund the kettle  | [Approvals 1][Tickets][Refunds] |
|  (copilot bubble)   ...  [get_order]   | [Logs]                [Refresh] |
|  +-- Refund waiting for staff -------+ |  +- QB-1003 / E-401 -----------+|
|  | QB-1003 E-401 damaged  Rs 6,500   | |  | Rs 6,500  eligible          ||
|  | Nothing is paid until staff agree | |  | [Approve] [Reject + reason] ||
|  +-----------------------------------+ |  +-----------------------------+|
|  [example chips]                       |                                 |
|  [ message box ......... ] [Send]      |                                 |
+----------------------------------------+---------------------------------+
```
Under 900 px the staff panel goes below the chat. Colours come from CSS variables (light and dark). The look: calm grocery-green accent, soft cards, rounded bubbles, clear focus ring, no heavy animation.

## 6. Test plan
Tests never call the real model and never need `.env`. The service is made with `create_app(model=FakeChatModel(...), store=Store(today="2026-12-21"), log_path=tmp_path / "web.jsonl")` and `TestClient`. Expected values come from the spec, never from running the code.

### tests/test_web.py (Python)
| Test name | Criteria |
|---|---|
| `test_F1a_page_is_served_without_token` | F1a |
| `test_F1b_style_and_scripts_are_served` | F1b |
| `test_F2a_no_other_website_is_used` (also the CSP header) | F2a |
| `test_F3a_staff_routes_still_need_the_token` | F3a |
| `test_F3b_path_outside_the_folder_is_not_served` | F3b |
| `test_F3c_unknown_static_file_is_404` | F3c |
| `test_F4a_no_secret_in_page_files` | F4a |
| `test_F5a_chat_controls_exist_with_names` | F5a |
| `test_F9a_script_never_builds_html_from_text` | F9a |
| `test_F10a_script_has_no_blocked_branch` | F10a |
| `test_F11a_examples_exist_and_only_fill_the_box` | F11a |
| `test_F18c_token_never_in_long_term_storage` (script text) | F18c |
| `test_F27a_theme_switch_and_only_theme_in_local_storage` | F27a |
| `test_F29a_names_live_region_and_reduced_motion` | F29a |
| `test_F30a_page_names_the_store_and_says_staff_tool` | F30a |

### tests/test_web_logic.py (Node runs logic.js)
`test_F5b_chat_body`, `test_F6a_empty_cannot_send`, `test_F6b_counter_warns_over_1000`, `test_F7a_next_message_carries_the_id`, `test_F7b_new_chat_has_no_id`, `test_F8a_tool_labels_in_order`, `test_F12a_card_lines`, `test_F12b_rupee_format`, `test_F13a_waiting_blocks_sending`, `test_F14a_ineligible_card_and_label`, `test_F15a_no_token_cannot_decide`, `test_F15b_reject_needs_a_reason`, `test_F15c_approve_needs_two_steps`, `test_F16a_reply_turn_clears_the_card`, `test_F16b_second_refund_shows_a_card`, `test_F17a_other_chat_is_not_the_current_one`, `test_F18b_token_only_in_header`, `test_F19a_401_message`, `test_F20a_two_cards_in_order` (reduceTurn/list order kept), `test_F21a_ticket_refund_and_summary_rows`, `test_F22a_empty_words`, `test_F23a_no_polling_when_hidden`, `test_F24a_two_waiting_say_use_the_terminal`, `test_F25a_every_error_is_a_short_sentence`, `test_F26a_health_failure_is_not_running`.

### By hand, in a real browser (task 10)
F18a, F28a (375 px), F29b (keyboard only), the look in light and dark, and one full run: send the kettle message, see the card, approve, see the reply, then the Refunds tab. The service is started with a scripted stand-in AI so no key is used. Results are written in the final report.

## 7. Risks
- **Only half of the page can be unit tested.** app.js is checked by reading its text (no `innerHTML`, no wrong storage) and by the browser run. Keep it thin and keep decisions in logic.js.
- **The Content-Security-Policy can block something we add later** (an inline style attribute, an inline script). That is intended; the browser console shows it. Style and script live in files.
- **B10 cannot be solved on the page.** Staff may have to use the terminal for a chat with two waiting refunds. This is stated in the spec (F24) and in the report.
- **The token is in page memory.** A script on the same page could read it; this is why there is no inline script, no `innerHTML` and a strict CSP. Use HTTPS when it goes online.
- **Polling every 10 s** reads four staff routes. Accepted for a staff tool; it stops when the page is hidden (F23).
- **Node missing on a laptop.** The logic tests then skip with a reason. They must run once before the PR; the report says how many ran.
- **Noticing a problem:** `test_F9a` fails if text ever goes through HTML; `test_F4a` and `test_F18c` fail if a secret is added to the page; `test_F2a` fails if an outside address is added.
