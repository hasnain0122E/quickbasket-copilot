# Tasks: Help center knowledge base

- Plan: specs/phase2/04-knowledge-base/plan.md

> Write tests before code. Tick [x] only when the check passes. Commit after every task. Do one task, then stop.

### Tests first (red)
- [x] 1 (K1, K2): tests for loading and splitting | Files: tests/phase2/test_knowledge.py | Done when: the K1 and K2 tests are red because `copilot.knowledge` is missing
- [x] 2 (K3 to K8, G13): tests for building and searching | Files: tests/phase2/test_knowledge.py | Done when: they are red for the same reason
- [x] 3 (K5-f, K5-g, S-a): tests for the command and the settings | Files: tests/phase2/test_knowledge.py | Done when: they are red

### Code (green)
- [x] 4 (K1, K2): `load_help_pages` and `split_pages` | Files: copilot/knowledge.py | Done when: the K1 and K2 tests pass
- [x] 5 (K3 to K5, S-a): the settings and `build_index` | Files: copilot/config.py, copilot/knowledge.py, .env.example | Done when: the S-a, K4 and K5-a to K5-e tests pass
- [x] 6 (K6 to K8, G13): `HelpSearch` | Files: copilot/knowledge.py | Done when: the K3, K6, K7, K8 and G13 tests pass
- [x] 7 (K5-f, K5-g): the `rebuild-index` command | Files: copilot/cli.py, README.md, AGENTS.md | Done when: its tests pass

### With the real model
- [ ] 8 (E1): the E1 part of the evals, then rebuild the real index and run it | Files: evals/run_phase2.py | Done when: at least 17 of 20 are found, and both numbers are written in spec section 7
- [ ] Last: run all tests, set the spec status to Done | Done when: all tests are green and Phase 1 is unchanged
