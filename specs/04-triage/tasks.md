# Tasks: Ticket triage

- Plan: specs/04-triage/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

"Red" means the new tests run and fail because the code is missing. Commit after every finished task (AGENTS.md section 10). Do one task, then stop and check it.

### Spec first
- [ ] 1 (R20, section 5, B): change the spec as listed in plan section 0 (AI ID kept when valid, no retry, input check in the command) | Files: specs/04-triage/spec.md | Done when: R20-f, R20-h, section 5, section 7 and the "Before the AI" paragraph match the plan, the change log has v2, and you have read the spec again

### Tests first
- [ ] 2 (R19): tests for the shape and the fallback | Files: tests/test_triage.py | Done when: the 6 R19 tests and the 2 contract tests (called once, new object) are red
- [ ] 3 (R20): tests for the order ID | Files: tests/test_triage.py | Done when: the 8 R20 tests are red
- [ ] 4 (R21): tests for the safety words, including "shocked", "fireworks" and "sicker" | Files: tests/test_triage.py | Done when: the 8 R21 tests (19 cases in R21b) are red
- [ ] 5 (R22): tests for the legal words | Files: tests/test_triage.py | Done when: the 8 R22 tests (9 cases in R22c) are red
- [ ] 6 (R23, T-1 to T-3): tests for the summary and the three "try it" messages | Files: tests/test_triage.py | Done when: the 5 R23 tests and T1, T2, T3 are red
- [ ] 7 (B-a to B-d, command): tests for the blocked messages, hidden personal data and the printed result | Files: tests/test_triage.py | Done when: the 4 B tests and `test_cli_triage_prints_six_lines` are red
- [ ] 8 (G11): tests for the triage score in the evals, using the fake model | Files: tests/test_triage.py | Done when: the 2 G11 tests are red

### Code
- [ ] 9 (R19): `TicketTriage` with the six fields, `Literal` types and `order_id` default none; `fallback_triage` | Files: copilot/triage.py | Done when: R19a to R19e pass (the ones that need `triage_message` stay red until task 13)
- [ ] 10 (R20): `_find_order_id`, `_choose_order_id` | Files: copilot/triage.py | Done when: R20a to R20h pass through `apply_priority_rules`
- [ ] 11 (R21, R22): the two word lists copied from the brief, `_word_pattern`, `_raise_priority` | Files: copilot/triage.py | Done when: all R21 and R22 tests pass, including "shocked", "fireworks", "sicker", "illegal" and "lawyers"
- [ ] 12 (R23): `_clean_summary` and the finished `apply_priority_rules` (a new object, order R20, R21, R22, R23) | Files: copilot/triage.py | Done when: R23a to R23e and the "new object" test pass
- [ ] 13 (R19, T-1 to T-3, B-d): `triage_message` with the instructions constant, hiding of personal data, one `with_structured_output` call, validation and fallback | Files: copilot/triage.py | Done when: R19f, the "called once" test, T1, T2, T3 and B-d pass; `triage.py` creates no model
- [ ] 14 (B-a to B-c, command): the `triage "message"` command: `check_input`, `guardrail_blocked` log, printed result | Files: copilot/cli.py | Done when: the 3 blocked tests and the printing test pass; `chat` and `logs` tests still pass
- [ ] 15 (G11): triage score and table in the eval runner | Files: evals/run_evals.py | Done when: the 2 G11 tests pass and the old eval tests still pass

### Proof and finish
- [ ] 16 (G11): run the evals once with the real model (needs `.env` and uses free quota) and look at the triage score | Files: evals/results.md | Done when: results.md shows the triage score, and it is at least 9/12 (if not, report the failing cases; do not change a rule or a list to raise the score)
- [ ] Last: run `uv run pytest`, set the spec status to Done, tick the bonus line in README.md | Done when: all tests are green and nothing else broke
