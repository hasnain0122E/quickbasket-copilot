# Tasks: Unified web UI (Staff Copilot + Customer Assistant)

- Plan: specs/phase2/09-unified-ui/plan.md

> Write tests before code. Tick [x] only when the check passes. Commit after every task. Do one task, then stop.

### Tests first (red)
- [x] 1 (U2, U3, U8): backend tests for unified `/api/staff/*` auth, chat, approve, shared store, CORS, and lazy agent isolation | Files: tests/phase2/test_unified_api.py | Done when: the new tests fail because `/api/staff/*` routes do not exist yet; all existing tests pass
- [x] 2 (U1, U4, U5, U6, U7): serving, security, XSS, DOM structure, and `staff_logic.js` Node tests | Files: tests/phase2/test_unified_web.py, tests/phase2/test_unified_web_logic.py, tests/phase2/js/run_staff_logic.js | Done when: the new tests fail because the Staff tab HTML/scripts do not exist yet; all existing tests pass

### Code (green)
- [ ] 3 (U2, U3, U8): add `require_staff`, lazy `StaffDesk`, `/api/staff/*` routes, and `X-Staff-Token` CORS header to `copilot/api.py` | Files: copilot/api.py | Done when: `tests/phase2/test_unified_api.py` and all existing Phase 1 + Phase 2 tests pass
- [ ] 4 (U4, U6): implement pure staff UI logic | Files: web/staff_logic.js | Done when: `tests/phase2/test_unified_web_logic.py` passes
- [ ] 5 (U1, U4, U6, U7): add two-tab mode bar + Staff Copilot gate & workspace to the unified page | Files: web/index.html, web/styles.css, web/staff.js | Done when: `tests/phase2/test_unified_web.py` and all existing Phase 1 + Phase 2 tests pass

### Browser check & Finish
- [ ] 6 (U1 to U7): check in a real browser (1280x800 and 360x740, light and dark mode): Customer tab login/chat, switch to Staff tab, wrong token -> 401 message, right token -> chat/refund approval/lists/Lock, record in `spec.md` section 7 | Files: specs/phase2/09-unified-ui/spec.md | Done when: every item is verified and recorded
- [ ] Last (docs): update README.md and AGENTS.md, run full `uv run pytest`, set `spec.md` status to Done | Files: README.md, AGENTS.md, specs/phase2/09-unified-ui/spec.md | Done when: all tests are green and Phase 1 + Phase 2 stay intact
