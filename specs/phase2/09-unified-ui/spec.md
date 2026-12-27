# Spec: Unified web UI (Staff Copilot + Customer Assistant)

- Feature: 09 Unified web UI
- Status: Draft
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. This merges the Phase 1 Staff Copilot UI and the Phase 2 Customer Assistant UI into one page and one FastAPI backend so a single deployment can serve both.

## 1. Goal
Customers and support staff open the same web address, switch between **Customer Support** (Phase 2) and **Staff Copilot** (Phase 1) using two tabs on screen, and use their own workspace without either mode leaking data or weakening existing rules.

## 2. User stories
- As a customer, I want to use the existing Customer Support login, chat, sources, and ticket views unchanged.
- As a staff member, I want to click the **Staff Copilot** tab, enter the staff token, and unlock the Phase 1 Staff Copilot in the same Karachi shop visual style.
- As the store owner, I want the entire Staff Copilot tab—including staff chat—to require the staff token before opening, so a public deployment never exposes staff AI calls to unauthenticated visitors.
- As the store owner, I want both the Phase 1 Staff Copilot and Phase 2 Customer Assistant served from one backend app (`copilot/api.py`) with a shared store so refunds paid in one mode cannot be refunded again in the other.

## 3. Rules
### Mode switcher (`U1`)
- **U1:** The main page shows two top-level mode tabs at the top of the screen: **Customer Support** (default) and **Staff Copilot**. Switching tabs hides the inactive workspace while preserving each tab's own in-memory/tab state and never sharing tokens, chats, or messages across modes.

### Staff authentication (`U2`)
- **U2:** Every staff endpoint on the unified backend (`/api/staff/verify`, `/api/staff/chat`, `/api/staff/approve`, `/api/staff/pending`, `/api/staff/tickets`, `/api/staff/refunds`, `/api/staff/logs/summary`) requires the `X-Staff-Token` header matching the configured staff token (`STAFF_TOKEN`, read only in `copilot/config.py`).
  - When no staff token is configured, every staff request returns `401` (`"A valid staff token is required."`)—closed by default.
  - A missing or wrong token returns the exact same `401` response.
  - Entering a token in the Staff tab verifies it against `/api/staff/verify` before unlocking the Staff workspace. A wrong token keeps the Staff workspace locked and shows `"The staff token was not accepted."`.

### Staff Copilot backend parity (`U3`)
- **U3:** Behind `/api/staff/*`, the unified backend runs the Phase 1 `ChatService` with the Phase 1 agent (`get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`, `data/policies.md`, `HumanInTheLoopMiddleware`, privacy, guardrails, and limits), sharing the backend's `Store` instance (so SQLite refunds and single-refund rules `R13` apply across both phases).
  - `POST /api/staff/chat` runs one customer-simulation turn and returns `TurnResponse` (`409` if a refund is already waiting in that chat).
  - `POST /api/staff/approve` approves or rejects (`reason` required) a single waiting refund (`404` unknown chat, `409` nothing waiting or more than one waiting refund, `422` missing reject reason).
  - `GET /api/staff/pending`, `GET /api/staff/tickets`, `GET /api/staff/refunds`, and `GET /api/staff/logs/summary` return the exact Phase 1 data shapes.

### Staff Copilot workspace in the unified UI (`U4`)
- **U4:** Once unlocked, the Staff Copilot tab provides all Phase 1 web features inside the Karachi kiryana shop design:
  - A **Lock** button that clears the staff token and returns to the Staff unlock screen, plus a **Refresh** button.
  - **Customer-simulation chat:** message box (Enter sends, Shift+Enter adds a newline), Send button, New chat button, character counter (`0 / 1000`, warning above 1,000), 4 clickable example chips (`Order status`, `Refund a kettle`, `Roman Urdu`, `Rule-breaking message`, filling the input only), `Tools used` chips, and waiting-refund decision cards showing the store's amount (`Rs ...`), eligibility note, 2-step `Approve` (`Confirm approve Rs ...`), `Approve anyway` when ineligible, and `Reject` requiring a non-empty reason. While a refund waits in the open staff chat, the message input is disabled.
  - **Staff panel tabs:** `Approvals` (with pending count pill), `Tickets`, `Refunds` (with `Total paid`), and `Log summary` (8 counts).
  - Staff lists refresh on unlock, after each chat turn/decision, on tab click, on `Refresh`, and every 10 seconds only while unlocked, visible, and on the Staff tab.
  - Any `401` locks the Staff workspace again, deletes the stored token, and shows `"The staff token was not accepted."`.

### Preservation of Phase 1 and Phase 2 contracts (`U5`)
- **U5:** `copilot/phase1/api.py`, `copilot/phase1/web/*`, all Phase 2 `/api/health`, `/api/login`, `/api/logout`, `/api/chat`, `/api/tickets` endpoints, and all existing Phase 1 and Phase 2 tests keep working unchanged.

### Security, safety, accessibility, and startup isolation (`U6`–`U8`)
- **U6:** No secret, API key, internal code, or `STAFF_TOKEN` identifier string appears anywhere in `web/`. Dynamic text is inserted with `textContent` only (never `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval`, `document.write`, or `new Function`). The staff token is stored only in `sessionStorage` (`qb-staff-token`), cleared from the input box on submit, never written to `localStorage`, cookies, URLs, or `console.*`. CORS allows `X-Staff-Token` alongside `Authorization` and `Content-Type`.
- **U7:** Mode switcher, Staff unlock gate, and Staff workspace support keyboard navigation, visible focus marks, `<label for="...">` on every input/textarea, live announcements, light/dark mode, reduced motion, and 360 px mobile screens without horizontal scrolling.
- **U8:** Creating the unified app does not alter the customer assistant's bound tools or consume calls on a shared test model unless a staff endpoint is called.

## 4. Acceptance criteria
### Mode switcher (`U1`)
- **U1-a:** Given `GET /`, when the HTML is parsed, then both mode tabs (`Customer Support`, `Staff Copilot`) and both mode containers (`customer-mode`, `staff-mode`) exist, with `Customer Support` selected by default.
- **U1-b:** Given the mode switcher, when switching between Customer and Staff views, then customer storage (`qb-customer-chat`) and staff storage (`qb-staff-token`) use separate keys and neither clears the other.

### Staff authentication (`U2`)
- **U2-a:** Given `STAFF_TOKEN` is set, when `POST /api/staff/verify` is called with the valid `X-Staff-Token`, then it returns `200` `{"ok": true}`.
- **U2-b:** Given a missing, empty, or wrong `X-Staff-Token`, or when `STAFF_TOKEN` is not configured, when calling any `/api/staff/*` endpoint (`verify`, `chat`, `approve`, `pending`, `tickets`, `refunds`, `logs/summary`), then every one returns `401` with `{"detail": "A valid staff token is required."}` and the AI model is never called.
- **U2-c:** Given the Staff unlock logic in `staff_logic.js`, when `401` is received on verify or any staff call, then the error message is `"The staff token was not accepted."`.

### Staff Copilot backend (`U3`)
- **U3-a:** Given a valid `X-Staff-Token`, when `POST /api/staff/chat` receives an order or product message, then it runs the Phase 1 agent (`build_agent`) and returns `200` `TurnResponse` (`status`, `thread_id`, `reply`, `pending`, `tools_used`).
- **U3-b:** Given a valid `X-Staff-Token` and a refund tool call in `POST /api/staff/chat`, then it pauses with `status="approval_needed"` and `pending` populated from `Store.check_refund`; sending another message while waiting returns `409`.
- **U3-c:** Given a waiting refund, when `POST /api/staff/approve` is called with `approve` or `reject` (with reason), then `approve` pays the refund in `Store`, `reject` pays nothing, and the resumed AI reply returns `200`. Rejecting without a reason returns `422`; unknown chat returns `404`; deciding with no waiting refund returns `409`.
- **U3-d:** Given a refund paid in Phase 1 staff chat (`POST /api/staff/approve`), when the same item is requested in Phase 2 customer chat (`POST /api/chat`), then `Store` refuses it as already refunded (`R13`), and vice versa.
- **U3-e:** Given a valid `X-Staff-Token`, when `GET /api/staff/pending`, `/api/staff/tickets`, `/api/staff/refunds`, and `/api/staff/logs/summary` are called, then each returns `200` with the Phase 1 list/summary structure.
- **U3-f:** Given a browser preflight `OPTIONS /api/staff/chat` from `FRONTEND_ORIGIN` requesting `X-Staff-Token`, then CORS allows it; from another origin, it does not.

### Staff UI & logic (`U4`)
- **U4-a:** Given `web/staff_logic.js`, when tested under Node, then `formatRs`, `canSend`, `reduceTurn`, `cardLines`, `approveLabel`, `nextApproveStep`, `canReject`, `canDecide`, `decisionBody`, `staffHeaders`, `errorMessage`, `conflictNotice`, `shouldPoll`, `totalPaid`, `ticketOrder`, `emptyText`, and `summaryRows` satisfy every Phase 1 UI rule (`F5`–`F26`).
- **U4-b:** Given `web/index.html`, then all Staff workspace IDs (`staff-token-form`, `staff-token-input`, `staff-login-error`, `staff-lock`, `staff-messages`, `staff-chat-form`, `staff-message-input`, `staff-send-button`, `staff-new-chat`, `staff-examples`, `staff-tab-approvals`, `staff-tab-tickets`, `staff-tab-refunds`, `staff-tab-logs`) exist and every `<input>`/`<textarea>` has a `<label for="...">`.

### Security & isolation (`U5`, `U6`, `U8`)
- **U5-a:** Given `GET /api/health`, `/api/login`, `/api/chat`, `/api/tickets`, and `web/app.js`, then all Phase 2 tests and all Phase 1 tests pass unchanged.
- **U6-a:** Given all files in `web/` (including `staff_logic.js` and `staff.js`), then none contain secrets, `STAFF_TOKEN`, `QB-SECRET`, `innerHTML`/`eval`, inline event handlers, external URLs, `localStorage` token writes, or `console.*`.
- **U6-b:** Given `web/staff.js`, then it calls only `/api/staff/*` paths and `/api/health`.
- **U8-a:** Given `create_app(model=FakeChatModel(...))`, when only customer endpoints are called, then `model.bound_tools` remains the 8 customer tools and the Phase 1 staff agent is not initialized until a staff endpoint is called.

## 5. Edge cases
- Pressing `Lock` while a staff request is in flight increments a visit/session counter so stale answers are ignored.
- Switching from Customer Support to Staff Copilot while Customer Support is logged in keeps the Customer session alive in the background (and vice versa).
- Polling in the Staff tab stops whenever the document is hidden, the Staff tab is inactive, or the Staff token is cleared.
- On 360 px screens, mode tabs fit side-by-side cleanly without wrapping off-screen or causing horizontal overflow.

## 6. Not included
- Managing Phase 2 customer escalation tickets (`TicketDesk`: `> Rs 1,000` customer refunds / customer handover tickets) in the web UI — those remain in `uv run python -m copilot.cli staff ...` (separate Phase 2 bonus item).
- Vercel deployment configuration (`api/index.py`, `vercel.json`, ephemeral `/tmp` storage adjustments) — handled on a dedicated follow-up branch.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should the whole Staff tab (including staff chat) require `STAFF_TOKEN` on the unified app while keeping `copilot/phase1/api.py` untouched? | Yes, approved (28 December 2026) |
| Should this branch cover the Unified UI only, keeping Vercel deployment setup on a separate branch? | Yes, approved (28 December 2026) |
| Should the unified UI reuse the existing Phase 2 `web/` Karachi shop UI and merge Phase 1 into it as two tabs? | Yes, approved (28 December 2026) |

**Result in a real browser (28 December 2026).** Checked in headless Chrome at `1280 x 800` (light mode) and `360 x 740` (dark mode) against `copilot.api.create_app` with a scripted `FakeChatModel`:
- Top mode bar shows `Customer Support` selected by default with login shutter visible and zero horizontal overflow.
- Customer Support: wrong login shows `"Wrong customer ID or digits."`, valid login (`C-101` / `4567`) greets Ayesha and answers `"How much is delivery fee?"` with source; conversation stays preserved when switching to Staff Copilot and back.
- Staff Copilot: wrong staff token shows `"The staff token was not accepted."` and stays locked; valid token (`test-staff-token`) unlocks the workspace and shows `"Service running"`.
- Clicking the refund example fills the box without sending; sending yields a `Rs 6,500` approval card with badge count `1`; two-step `Approve` -> `Confirm approve Rs 6,500` pays `RF-0001`, updates `Refunds` (`Total paid Rs 6,500`) and `Log summary` (`Refunds approved`).
- `Lock` clears `qb-staff-token` from `sessionStorage` and returns to the token gate; zero console/runtime errors and zero horizontal overflow at `1280x800` and `360x740`.

## 8. Change log
- v1 (28 December 2026): initial spec for unified two-tab Customer + Staff web UI and unified `/api/staff/*` backend routes
