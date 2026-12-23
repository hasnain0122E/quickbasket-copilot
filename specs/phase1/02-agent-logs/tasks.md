# Tasks: Support chat agent and logs

- Plan: specs/phase1/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

Tests (red). New modules are imported inside the tests or their helpers, so the tests are collected and then fail.

- [x] 1 (L1, L3, L4, L7, L8): Write the tests that need no agent: L1b, L3d, L4b, L7a to L7c, L8a to L8c | Files: tests/test_logs.py | Done when: `uv run pytest tests/test_logs.py` collects 9 tests and all fail
- [x] 2 (L1 to L6): Write the log tests that run the agent: L1a, L2a, L2b, L3a to L3c, L4a, L4c to L4g, L5a, L5b, L6a, L6b and masked-before-cut | Files: tests/test_logs.py | Done when: the file collects 26 tests and all fail
- [x] 3 (R24, R25, G8): Write the tool, prompt and approval tests: R24a to R24i, G8a to G8c, R25a, R25b | Files: tests/test_agent.py | Done when: `uv run pytest tests/test_agent.py` collects 14 tests and all fail
- [x] 4 (R26 to R29): Write R26a to R29b and the 3 edge tests in this file | Files: tests/test_agent.py | Done when: the file collects 28 tests; 26 fail, R29a passes (the model setup already exists) and R25c is skipped; older tests still pass

Code (green).

- [x] 5 (L1, L2, L4, L7): Build `log_event` and `summarize_logs` | Files: copilot/logs.py | Done when: L1b, L3d, L4b and L7a to L7c pass
- [x] 6 (L4, R25): Add `secret_values()` and the store's read-only `today`, and use the first in `log_event` | Files: copilot/config.py, copilot/store.py, copilot/logs.py | Done when: tests from features 00 and 01 and task 5 still pass
- [x] 7 (R24, R25, R26): Build `TOOL_NAMES`, the 5 tools, the system prompt and `build_agent` with memory | Files: copilot/agent.py | Done when: R24a to R24e, R24h, R24i, R25a, R25b, R26a and R26b pass
- [x] 8 (G8, R24): Add the built-in approval step for `issue_refund` | Files: copilot/agent.py | Done when: R24f, R24g and G8a to G8c pass
- [x] 9 (L1 to L5): Add `AuditLogMiddleware` with `message_in`, `message_out` and `tool_call` | Files: copilot/agent.py | Done when: L1a, L2a, L2b, L3a, L3b, L4a, L4c to L4f, L5a, L5b and masked-before-cut pass
- [x] 10 (R28, L3, L4, L6): Catch broken tools, log `error` and `approval`, add the lock | Files: copilot/agent.py | Done when: R28a, R28b, L3c, L4g, L6a and L6b pass
- [x] 11 (R27, R29, G8): Build the `chat` command with tool lines, approval questions, `new`, `exit` and error messages | Files: copilot/cli.py | Done when: R27a to R27c, R29b and the 3 edge tests in test_agent.py pass
- [x] 12 (L8): Build `logs` and `logs --last N` | Files: copilot/cli.py | Done when: L8a to L8c pass and all new tests are green (R25c skipped)
- [x] 13 (R25c): Chat by hand with the real model: "Where is my order qb1005?", "Mera order QB-1005 kahan hai?", "The milk in QB-1001 was spoiled", then reject the refund and run `logs` | Files: none | Done when: the replies follow R25c, no arrival time is invented, and the summary shows 1 rejected refund
  - Known issue (2026-12-19): after a rejected refund the real AI did not say it was refused, and still offered to process it. To check again with the Feature 3 evals.
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
