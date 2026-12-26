# Tasks: Guardrails and evals

- Plan: specs/phase2/08-guardrails-and-evals/plan.md

> Write tests before code. Tick [x] only when the check passes. Commit after every task.

### Tests first (red)
- [x] 1 (G15, G16): message limit and login lock | Files: tests/phase2/test_limits.py | Done when: red because nothing is limited
- [x] 2 (G6, G13, G14, G17, G18): refund limit and safety | Files: tests/phase2/test_safety_phase2.py, tests/phase2/test_customer_agent.py | Done when: G6-a and G17 are red (G13, G14 and G18 may already pass: they protect what is true today)
- [x] 3 (E-a to E-c): the eval program | Files: tests/phase2/test_evals_phase2.py | Done when: red because E2 and E3 are missing

### Code (green)
- [x] 4 (G15, G16): limits in the backend | Files: copilot/api.py, copilot/config.py | Done when: test_limits.py passes
- [x] 5 (G6, G17): refund limit and leak check | Files: copilot/guardrails.py, copilot/customer_agent.py | Done when: test_safety_phase2.py and all Phase 1 tests pass
- [x] 6 (E2, E3): the eval program | Files: evals/run_phase2.py | Done when: test_evals_phase2.py passes

### With the real AI
- [x] 7 (E1, E2, E3): run all evals, read every reply | Files: evals/results_phase2.md, spec.md (the result) | Done when: E1 is at least 17, E2 at least 9 and E3 is 10
- [ ] Last (docs): README and AGENTS.md, all tests, spec status Done | Done when: all tests are green and Phase 1 is unchanged
