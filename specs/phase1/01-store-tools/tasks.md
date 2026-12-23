# Tasks: Store tools and privacy

- Plan: specs/phase1/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R1 to R18): Write all tests from the plan's test plan, with a `store` fixture using `Store(today="2026-12-21")` | Files: tests/test_store.py | Done when: `uv run pytest tests/test_store.py` collects 63 tests and all fail (code not written yet); setup tests still pass
- [x] 2 (R5): Build `mask_pii` with the EMAIL, CARD, CNIC and PHONE patterns | Files: copilot/safety.py | Done when: the R5 tests pass
- [x] 3 (R1): Build `normalize_order_id` | Files: copilot/store.py | Done when: the R1 tests pass
- [x] 4 (R2, R3, R4, R18): Build `Store.__init__` (load data, empty lists, today) and `get_order` with `mask_phone`, masked note and item join | Files: copilot/store.py | Done when: the R2, R3 and R4 tests pass (R18b needs list_tickets and list_refunds, so it passes at Tasks 7 and 8)
- [x] 5 (R6): Build `find_products` | Files: copilot/store.py | Done when: the R6 tests pass
- [x] 6 (R7 to R13): Build `normalize_reason` and `check_refund` with the checks in the plan's order | Files: copilot/store.py | Done when: the R7 to R12 tests pass
- [x] 7 (R13, R14): Build `issue_refund` (re-check, number, record) and `list_refunds` | Files: copilot/store.py | Done when: the R13 and R14 tests pass
- [x] 8 (R15 to R18): Build `create_ticket` and `list_tickets` | Files: copilot/store.py | Done when: the R15 to R18 tests pass
- [x] 9: Write the hand-check script for the 6 calls in the assignment, Part 7 | Files: scripts/try_store.py | Done when: every printed result matches the expected result in the assignment
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
