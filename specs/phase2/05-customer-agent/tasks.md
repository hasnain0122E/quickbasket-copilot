# Tasks: Customer assistant and backend

- Plan: specs/phase2/05-customer-agent/plan.md

> Write tests before code. Tick [x] only when the check passes. Commit after every task.

### Tests first (red)
- [x] 1 (T4, T5, T7, T10): ticket desk and handover words | Files: tests/phase2/test_tickets.py | Done when: red because `copilot.tickets` is missing
- [x] 2 (A1, A3, A4, A7, T8): login check and the 8 tools | Files: tests/phase2/test_customer_agent.py | Done when: red because `copilot.customer_agent` is missing
- [ ] 3 (A5, A6, A9, A11, G-a, T4-c, T4-d): the assistant in a chat | Files: tests/phase2/test_customer_agent.py | Done when: red
- [ ] 4 (A1, A2, A8 to A12, T9): the backend | Files: tests/phase2/test_api.py | Done when: red because `copilot.api` is missing

### Code (green)
- [ ] 5 (T4, T5, T7, T10): `detect_handover` and the first part of `TicketDesk` | Files: copilot/tickets.py | Done when: test_tickets.py passes
- [ ] 6 (A1, A3, A4, A7, T8): customers, login check and tools | Files: copilot/customer_agent.py | Done when: the task 2 tests pass
- [ ] 7 (A5, A6, A9, A11, G-a, T4-c, T4-d): instructions, middleware and `chat_once` | Files: copilot/customer_agent.py, copilot/guardrails.py | Done when: test_customer_agent.py passes and all Phase 1 tests still pass
- [ ] 8 (A1, A2, A8 to A12, T9): settings and the backend | Files: copilot/config.py, copilot/api.py | Done when: test_api.py passes

### With the real AI
- [ ] 9 (A5-b): start the backend, log in as C-101 and ask the 3 questions, one help question and one order question | Files: spec.md (the result) | Done when: nothing is made up and the result is in spec section 7
- [ ] Last (docs): README and AGENTS.md, all tests, spec status Done | Done when: all tests are green and Phase 1 is unchanged
