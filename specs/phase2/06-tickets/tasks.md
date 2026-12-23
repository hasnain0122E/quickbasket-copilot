# Tasks: Tickets, handover and staff desk

- Plan: specs/phase2/06-tickets/plan.md

> Write tests before code. Tick [x] only when the check passes. Commit after every task.

### Tests first (red)
- [x] 1 (X3-a to X3-g, R13): refunds in the file | Files: tests/phase2/test_store_db.py | Done when: red because `Store` has no `db_path`
- [x] 2 (T3, T11-a to T11-i): statuses, replies and refund tickets | Files: tests/phase2/test_staff_desk.py | Done when: red because the new functions are missing
- [x] 3 (T6): triage of new tickets | Files: tests/phase2/test_triage_tickets.py | Done when: red (T6-b and half of T6-h already pass: they protect what is true today)
- [x] 4 (T11-j, T12, T13): staff commands, logs and safety | Files: tests/phase2/test_staff_desk.py | Done when: red (T13 may already pass: it protects what is true today)

### Code (green)
- [x] 5 (X3, R13): the store with a file, used by all three programs | Files: copilot/store.py, copilot/api.py, copilot/cli.py, copilot/phase1/api.py | Done when: test_store_db.py passes and all Phase 1 tests still pass
- [x] 6 (T3, T11): the staff side of the desk | Files: copilot/tickets.py | Done when: the task 2 tests pass
- [x] 7 (T6): triage in the handover | Files: copilot/customer_agent.py, copilot/tickets.py, copilot/api.py | Done when: the task 3 tests and all Feature 5 tests pass
- [ ] 8 (T11 to T13): the staff commands | Files: copilot/cli.py | Done when: the task 4 tests pass

### With the real AI
- [ ] 9 (T6, T11): C-108 asks for a refund of the blender, staff approve it in the terminal, C-108 sees the reply, and the backend is restarted | Files: spec.md (the result) | Done when: it is paid once, still there after the restart, and the result is in spec section 7
- [ ] Last (docs): README and AGENTS.md, all tests, spec status Done | Done when: all tests are green and Phase 1 is unchanged
