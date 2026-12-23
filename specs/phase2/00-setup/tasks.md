# Tasks: Phase 2 setup

- Plan: specs/phase2/00-setup/plan.md

> Write tests before code. Tick [x] only when the check passes.

- [x] 1 (P2, P5): Pinecone in the settings example and the rules | Files: .env.example, AGENTS.md | Done when: neither file names a Qdrant setting
- [x] 2 (P1): add the packages with `uv add` | Files: pyproject.toml, uv.lock | Done when: they import, and Phase 1 tests pass
- [x] 3 (P1 to P5, G18): write the tests | Files: tests/phase2/* | Done when: the tests for missing code are red
- [x] 4 (P4): the two test helpers | Files: tests/fakes.py | Done when: the P4 tests pass
- [x] 5 (P3, G18): embeddings, client and check | Files: copilot/config.py | Done when: the P3 and G18 tests pass
- [ ] 6 (docs): README | Files: README.md | Done when: the setup steps name the new settings and the check
- [ ] Last (P6, P7): run all tests, set the spec status to Done | Done when: all tests are green, Phase 1 unchanged
