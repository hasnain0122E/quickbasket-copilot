# Plan: Unified web UI (Staff Copilot + Customer Assistant)

- Spec: specs/phase2/09-unified-ui/spec.md

## 1. Approach
Keep the existing Phase 2 Customer Assistant files (`web/logic.js`, `web/app.js`, and `/api/login`, `/api/logout`, `/api/chat`, `/api/tickets`) and the standalone Phase 1 app (`copilot/phase1/`) untouched so all existing contracts and tests stay green. Extend `copilot/api.py` with token-protected `/api/staff/*` routes backed by a lazily initialized Phase 1 `ChatService` sharing the same `Store`, and extend `web/` with a top mode switcher (`Customer Support` | `Staff Copilot`) plus `web/staff_logic.js` and `web/staff.js` in the same Karachi kiryana shop style.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/api.py | Changed | Adds optional `staff_token` arg, `require_staff` dependency, lazy `StaffDesk` wrapping Phase 1 `build_agent` + `ChatService`, `/api/staff/*` routes, and `X-Staff-Token` in CORS `allow_headers` |
| web/index.html | Changed | Adds top `#mode-bar` (`Customer Support` / `Staff Copilot`), wraps customer UI in `#customer-mode`, adds `#staff-mode` (`#staff-gate` + `#staff-workspace`), and loads `staff_logic.js` + `staff.js` |
| web/styles.css | Changed | Updates layout so `#mode-bar` stays visible above `.shutter` (`position: absolute` inside `#customer-mode`) and styles the Staff gate, simulation chat, refund cards, and 4 staff tabs |
| web/staff_logic.js | New | Pure functions for the Staff Copilot UI (no DOM, no network), testable under Node |
| web/staff.js | New | Mode switcher + Staff Copilot UI controller (`textContent`-only, `sessionStorage` key `qb-staff-token`, calls `/api/staff/*` and `/api/health`) |
| tests/phase2/test_unified_api.py | New | Tests `U2`, `U3`, `U8` against `copilot.api.create_app` |
| tests/phase2/test_unified_web.py | New | Tests `U1`, `U4`, `U5`, `U6`, `U7` serving, security headers, XSS, no secrets, and labels |
| tests/phase2/test_unified_web_logic.py | New | Runs `web/staff_logic.js` under Node (`U4-a`) |
| tests/phase2/js/run_staff_logic.js | New | Small Node test runner for `web/staff_logic.js` |
| README.md, AGENTS.md | Changed | Documents the unified two-tab UI at `http://localhost:8000/` |

No new Python or JS package and no new `.env` setting (`STAFF_TOKEN` already exists in `copilot/config.py` and `.env.example`).

## 3. Data
- **Browser `sessionStorage`:**
  - Customer Support keeps `qb-customer-chat` (unchanged in `web/app.js`).
  - Staff Copilot uses `qb-staff-token` (token string only, removed on Lock, `401`, or tab close).
- **Browser `localStorage`:** not used by `staff.js` (and `app.js` stays untouched).
- **Backend state:**
  - Customer chats/sessions/rate-limits remain in `copilot/api.py`.
  - Staff Copilot `ChatService` + `InMemorySaver` are initialized lazily on first `/api/staff/*` call, sharing `the_store` (`Store`) and `log_path` with Customer Support.

## 4. Functions & Endpoints
### `copilot/api.py`
- `create_app(..., staff_token: str | None = None)`: optional parameter; when `None`, reads `config.staff_token()`.
- `require_staff(request, x_staff_token)`: constant-time check via `secrets.compare_digest`; returns `401` `{"detail": "A valid staff token is required."}` when empty/missing/wrong.
- `StaffDesk`: lazy, lock-protected holder for `build_agent(the_model, the_store, InMemorySaver(), log_path=log_path)` + `ChatService(agent, the_store, log_path)`.
- Routes (all on `staff_router` with `Depends(require_staff)` and `include_in_schema=False` so `/openapi.json` keeps the exact Phase 2 customer API contract `T13a`):
  - `POST /api/staff/verify` -> `{"ok": True}`
  - `POST /api/staff/chat` -> `TurnResponse` (`409` on `RefundWaiting`)
  - `POST /api/staff/approve` -> `TurnResponse` (`404` on `UnknownChat`, `409` on `NothingWaiting`/`SeveralWaiting`)
  - `GET /api/staff/pending` -> `list[PendingResponse]`
  - `GET /api/staff/tickets` -> `list[dict]`
  - `GET /api/staff/refunds` -> `list[dict]`
  - `GET /api/staff/logs/summary` -> `dict[str, int]`

### `web/staff_logic.js` (`QBStaff`)
- `formatRs`, `shortId`, `sendHint`, `canSend`, `sendBlockedReason`, `countState`, `buildChatBody`, `toolLabels`, `reduceTurn`, `cardLines`, `approveLabel`, `nextApproveStep`, `canReject`, `canDecide`, `decisionBody`, `staffHeaders`, `belongsToCurrentChat`, `errorMessage`, `conflictPending`, `conflictNotice`, `shouldPoll`, `totalPaid`, `ticketOrder`, `emptyText`, `summaryRows`.

## 5. Screens
1. **Top Mode Bar (`#mode-bar`):** `Customer Support` | `Staff Copilot` tabs always accessible above both views.
2. **Customer Support (`#customer-mode`):** Exact existing shutter login + kiryana shop chat + My tickets.
3. **Staff Copilot Gate (`#staff-gate`):** Pistachio/green kiryana sign asking for the staff token (`#staff-token-input`), `Unlock` button, and error message (`#staff-login-error`).
4. **Staff Copilot Workspace (`#staff-workspace`):** Green signboard (`QuickBasket · Staff Copilot`, service status pill, `Lock` button), left column (customer-simulation chat, 4 example chips, tool pills, inline waiting-refund cards), right column (`Refresh` button + 4 tabs: `Approvals` with count badge, `Tickets`, `Refunds` with total, `Log summary` tiles).

## 6. Test plan
- Automated backend tests in `tests/phase2/test_unified_api.py` (offline with `FakeChatModel` + `StubSearch`).
- Automated web safety/DOM/headers tests in `tests/phase2/test_unified_web.py`.
- Automated Node logic tests in `tests/phase2/test_unified_web_logic.py`.
- Real-AI browser check across desktop (`1280x800`) and mobile (`360x740`), light & dark mode, Customer tab + Staff tab.

## 7. Risks
- **Shared `FakeChatModel.bound_tools` in tests:** Building the Phase 1 staff agent eagerly inside `create_app` would overwrite `model.bound_tools` with the 5 Phase 1 tools instead of the 8 customer tools. Initializing `StaffDesk` lazily on the first `/api/staff/*` call avoids this completely.
- **`.shutter` fixed positioning:** Changing `.shutter` from `position: fixed; inset: 0` to `position: absolute; inset: 0` inside `#customer-mode` ensures the top `#mode-bar` stays clickable even before customer login.
- **Existing `test_W8a` checks on `web/app.js` and `web/*`:** Keeping `web/app.js` untouched and avoiding the substring `STAFF_TOKEN` anywhere in `web/` ensures all existing Phase 2 web tests remain green.
