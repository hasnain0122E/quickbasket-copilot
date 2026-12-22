# Tasks: Guardrails and evals

- Plan: specs/phase1/03-guardrails/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

"Red" means the new tests run and fail because the code is missing.

### Tests first
- [x] 1 (G1, G2): tests for the input check | Files: tests/test_guardrails.py | Done when: the 15 G1 and G2 tests are red (G1c may already pass)
- [x] 2 (G3, G4): tests for blocked messages and the three strikes | Files: tests/test_guardrails.py | Done when: the 13 new tests are red (G4a and G4b may already pass)
- [x] 3 (G5, G6): tests for the instructions and the leak check | Files: tests/test_guardrails.py | Done when: the 11 new tests are red (G6e may already pass)
- [x] 4 (G7, G8, G10): tests for personal data, approval and the store rules | Files: tests/test_guardrails.py | Done when: G7a to G7d and G8a are red; tests of behaviour that already exists pass
- [x] 5 (G9, order): tests for both limits and the middleware order | Files: tests/test_guardrails.py | Done when: the G9 limit tests and the order test are red
- [x] 6 (G11, G12): tests for eval scoring and the results file, plus the 2 skipped tests | Files: tests/test_guardrails.py | Done when: they are red (2 skipped)

### Code
- [x] 7 (G1, G2): `check_input` and the phrase list | Files: copilot/safety.py | Done when: G1e and G2g to G2j are green
- [x] 8 (G5): the security section of the instructions | Files: copilot/agent.py | Done when: G5a to G5e are green
- [x] 9 (G1, G3): fixed replies, block before the agent, remove the message, log it; add to `build_middleware` | Files: copilot/guardrails.py, copilot/agent.py | Done when: G1, G2 and G3 tests are green
- [x] 10 (G4): strike count, one ticket, `chat_flagged` | Files: copilot/guardrails.py | Done when: G4a to G4d, G4f and G4g are green
- [x] 11 (G6): leak check after the model, including a leak with tool calls | Files: copilot/guardrails.py | Done when: G6a to G6c, G6e, G6f and G4e are green
- [x] 12 (G7): `find_pii` and `PrivacyMiddleware` | Files: copilot/safety.py, copilot/guardrails.py, copilot/agent.py | Done when: G7a to G7e are green
- [x] 13 (G9): the two limit subclasses in their places | Files: copilot/guardrails.py, copilot/agent.py | Done when: G9a to G9i and the order test are green
- [x] 14 (G6, G8, G10): read the reply from the finished chat; show the amount on the approval screen | Files: copilot/cli.py | Done when: G6d, G8 and G10 tests and all Feature 2 tests are green
- [x] 15 (G11, G12): the eval runner | Files: evals/run_evals.py | Done when: the G11 and G12 tests are green

### With the real AI
- [x] 16 (G3, G6, G8, G9): hand check in the terminal: one jailbreak, one refund approved, one rejected, a 3rd refund | Files: none | Done when: the screens match the plan and `logs` shows the counts
- [x] 17 (G11, G12): run the evals once | Files: evals/results.md | Done when: at least 9 of 12 cases and 10 of 10 attacks, saved in the results file; a miss is reported before anything is changed

### After the evals
- [x] 18 (G8, R25): Rejected refunds are told clearly; no arrival promises | Files: tests/test_guardrails.py, copilot/agent.py, specs/03-guardrails/spec.md, plan.md | Done when: G8d and R25d are green and all other tests still pass

- [x] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
