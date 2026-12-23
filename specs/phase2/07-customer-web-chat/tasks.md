# Tasks: Customer web chat

- Plan: specs/phase2/07-customer-web-chat/plan.md

> Write tests before code. Tick [x] only when the check passes. Commit after every task.

### Tests first (red)
- [x] 1 (W1, W2, W3, W4, W5, W7): the page's logic | Files: tests/phase2/test_web_chat_logic.py, tests/phase2/js/run_logic.js | Done when: red because `web/logic.js` is missing
- [x] 2 (W8): serving, headers, safety and structure of the page | Files: tests/phase2/test_web_chat.py | Done when: red because the page is missing
- [x] 3 (W6): "Talk to a person" and the last messages on the ticket | Files: tests/phase2/test_web_chat.py | Done when: W6-b is red (W6-c may already pass: it protects what is true today)

### Code (green)
- [x] 4 (W1 to W5, W7): the pure functions | Files: web/logic.js | Done when: the task 1 tests pass
- [ ] 5 (W6): the last messages on a handover ticket | Files: copilot/api.py, copilot/customer_agent.py | Done when: the task 3 tests and all earlier tests pass
- [ ] 6 (W1 to W8): the page and its serving | Files: web/index.html, web/styles.css, web/app.js, copilot/api.py | Done when: test_web_chat.py passes

### In a real browser, with the real AI
- [ ] 7 (all criteria marked H): log in, ask, ticket, staff reply, new chat, log out, wrong login; computer and phone size | Files: spec.md (the result) | Done when: every (H) criterion is checked and the result is in spec section 7
- [ ] Last (docs): README and AGENTS.md, all tests, spec status Done | Done when: all tests are green and Phase 1 is unchanged
