# Tasks: Vercel deployment readiness

- Plan: specs/phase2/10-vercel-deploy/plan.md

> Write tests before code. Tick [x] only when the check passes. Commit after every task.

### Tests first (red)
- [x] 1 (V1, V2, V3): offline tests for `/tmp` defaults under `VERCEL=1`, `copilot.vercel_app:app`, `pyproject.toml`, `vercel.json`, and `.vercelignore` | Files: tests/phase2/test_vercel_deploy.py | Done when: the new tests fail because the Vercel config and entrypoint do not exist yet; existing tests pass

### Code (green)
- [x] 2 (V1): add `is_vercel()`, `log_path()`, `fastembed_cache_path()`, `/tmp` defaults in `copilot/config.py`, and use `config.log_path()` when `log_path is None` in `copilot/api.py` | Files: copilot/config.py, copilot/api.py | Done when: `V1` tests and all existing setup/API tests pass
- [x] 3 (V2, V3): add `copilot/vercel_app.py`, `[tool.vercel]` in `pyproject.toml`, `vercel.json`, and `.vercelignore` | Files: copilot/vercel_app.py, pyproject.toml, vercel.json, .vercelignore | Done when: `tests/phase2/test_vercel_deploy.py` passes completely

### Finish
- [ ] Last (docs): update `README.md`, run full `uv run pytest`, set `spec.md` status to Done | Files: README.md, specs/phase2/10-vercel-deploy/spec.md | Done when: all tests pass with zero regressions
