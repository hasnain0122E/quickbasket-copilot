# Plan: Vercel deployment readiness

- Spec: specs/phase2/10-vercel-deploy/spec.md

## 1. Approach
Keep all environment checks strictly inside `copilot/config.py` (`is_vercel()`, `log_path()`, `fastembed_cache_path()`, updated `db_path()`). Update `copilot/api.py:create_app()` to resolve `log_path=None` through `config.log_path()`. Expose `app = create_app()` in `copilot/vercel_app.py` and declare `[tool.vercel] entrypoint = "copilot.vercel_app:app"` in `pyproject.toml`, along with `vercel.json` and `.vercelignore`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/config.py | Changed | Adds `is_vercel()`, `log_path()`, `fastembed_cache_path()`, and `/tmp` defaults when `VERCEL` is set |
| copilot/api.py | Changed | Resolves `log_path=None` via `config.log_path()` (preserving `DEFAULT_LOG_PATH` constant) |
| copilot/vercel_app.py | New | Exports module-level `app = create_app()` for Vercel |
| pyproject.toml | Changed | Adds `[tool.vercel]` `entrypoint = "copilot.vercel_app:app"` |
| vercel.json | New | Sets `maxDuration: 300` on `copilot/vercel_app.py` |
| .vercelignore | New | Excludes dev/test/eval/local DB & log files from Vercel uploads |
| tests/phase2/test_vercel_deploy.py | New | Automated offline tests for `V1`–`V3` |
| README.md | Changed | Documents Vercel deployment setup & `/tmp` caveat |

No new Python package.

## 3. Functions
- `config.is_vercel() -> bool`
- `config.log_path() -> str`
- `config.fastembed_cache_path() -> str`
- `config.db_path() -> str` (existing signature, returns `/tmp/quickbasket.db` when `VERCEL` is set and `DB_PATH` is unset)
- `copilot/vercel_app.py`: `app = create_app()`

## 4. Test plan
Offline unit tests in `tests/phase2/test_vercel_deploy.py` covering `V1-a` to `V1-d`, `V2-a`, and `V3-a` using `monkeypatch` and `tmp_path` without network calls or real `.env` keys.
