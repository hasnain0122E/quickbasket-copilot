# Tasks: Frontend (bonus)

- Plan: specs/phase1/06-frontend/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

"Red" means the new tests run and fail because the code is missing. Commit after every finished task (AGENTS.md section 10), on branch `bonus/frontend`. Before task 1 the baseline of `uv run pytest` is 368 passed, 3 skipped. Every later task must keep the old tests green.

### Tests first (all red until the code tasks)
- [x] 1 (F1 to F4, F5a, F9 to F11, F18c, F27a, F29a, F30a): tests for serving, safety and structure | Files: tests/test_web.py | Done when: the 15 tests run and are red because the page and its files do not exist
- [x] 2 (F5b to F26): tests for the pure functions, and the Node runner | Files: tests/test_web_logic.py, tests/js/run_logic.js | Done when: the 25 tests run and are red because `logic.js` does not exist (or they skip with a clear reason when Node is missing)

### Serving the page
- [x] 3 (F1 to F3): serve `/` and `/static` with the security headers, and add empty `index.html`, `styles.css`, `logic.js` and `app.js` so the service starts | Files: copilot/api.py, copilot/web/* | Done when: `test_F1a`, `test_F1b`, `test_F2a`, `test_F3a`, `test_F3b`, `test_F3c` pass and all old tests still pass

### The logic
- [x] 4 (F5 to F26): `copilot/web/logic.js` with every function of plan section 4 | Files: copilot/web/logic.js | Done when: all 25 logic tests pass; the file has no page access and no `innerHTML`

### The page
- [x] 5 (F1, F5a, F27 to F30): `index.html` and `styles.css`: header, chat panel, staff panel with four tabs, token form, examples, themes, responsive rules, focus marks, reduced motion | Files: copilot/web/index.html, copilot/web/styles.css | Done when: `test_F4a`, `test_F5a`, `test_F11a`, `test_F27a`, `test_F29a`, `test_F30a` pass and the page opens in a browser with no console error
- [x] 6 (F5 to F13): `app.js` part 1: state, `api`, sending a message, bubbles, tool labels, typing sign, new chat, counter, examples, waiting card in the chat, health sign | Files: copilot/web/app.js | Done when: `test_F9a`, `test_F10a` pass, and a message sent in the browser shows the reply and its tools
- [x] 7 (F14 to F19, F24): `app.js` part 2: token form, decision cards (approve with confirm, reject with reason), the reply into the right chat, 401, 404, 409 and the several-refunds notice | Files: copilot/web/app.js | Done when: `test_F18c` passes and a refund can be approved and rejected in the browser
- [x] 8 (F20 to F23, F25, F26): `app.js` part 3: Approvals, Tickets, Refunds and Log summary lists with counts and empty words, refresh button, timers, friendly errors | Files: copilot/web/app.js | Done when: the four lists fill in the browser and the timers skip while the page is hidden

### Polish and check
- [x] 9 (F27 to F30): polish: animations, spacing, dark mode, mobile layout, keyboard order, live region, toast, empty and error states | Files: copilot/web/styles.css, copilot/web/index.html, copilot/web/app.js | Done when: the page looks right at 1280, 768 and 375 px in light and dark, and all tests pass
- [x] 10 (F18a, F28a, F29b and the full run): check in a real browser with a scripted stand-in AI: chat, card, approve, reject, the lists, wrong token, a blocked message, a waiting refund when typing, narrow screen, keyboard only; fix what is found | Files: copilot/web/*, a script in the scratchpad (not committed) | Done when: every item is checked and written down for the report, and `uv run pytest` is green

### Finish
- [x] 11 (docs): README (frontend bonus ticked, how to open the page), AGENTS.md (one line in section 3), spec status Done | Files: README.md, AGENTS.md, specs/06-frontend/spec.md | Done when: `uv run pytest` is green (the baseline plus 15 web tests plus 25 logic tests) and the work is committed
