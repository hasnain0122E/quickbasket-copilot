# Spec: Vercel deployment readiness

- Feature: 10 Vercel deployment readiness
- Status: Draft
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. It prepares the unified QuickBasket app (`copilot/api.py` + `web/` + `data/`) to build and run on Vercel without changing local behavior or breaking Phase 1/Phase 2 contracts.

## 1. Goal
Make `main` ready for GitHub-connected Vercel deployment by providing a FastAPI ASGI entrypoint, routing writable runtime paths (SQLite, logs, FastEmbed cache) to `/tmp` when `VERCEL` is set, and excluding test/dev files via `.vercelignore`.

## 2. User stories
- As the developer, I want Vercel to detect and boot the unified FastAPI app automatically without failing on a missing `app` object.
- As the developer, I want SQLite, audit logs, and FastEmbed cache writes to use `/tmp` automatically on Vercel so runtime requests never fail on a read-only filesystem.
- As the developer, I want test, spec, eval, and local cache directories excluded from Vercel uploads so the bundle stays well below the 500 MB Python limit.

## 3. Rules
- **V1 (Writable runtime paths on Vercel):**
  - Only `copilot/config.py` reads environment variables (`G18`). It provides `is_vercel()`, `log_path()`, and `fastembed_cache_path()` alongside `db_path()`.
  - When `VERCEL` is unset/empty, `db_path()` defaults to `"db/quickbasket.db"`, `log_path()` defaults to `"logs/copilot.jsonl"`, and `fastembed_cache_path()` defaults to `Path.home() / ".cache" / "fastembed"`.
  - When `VERCEL` is set (`VERCEL=1`), `db_path()` defaults to `"/tmp/quickbasket.db"`, `log_path()` defaults to `"/tmp/copilot.jsonl"`, and `fastembed_cache_path()` defaults to `"/tmp/fastembed"` (and `HF_HOME` defaults there if unset).
  - Explicit environment overrides (`DB_PATH`, `LOG_PATH`, `FASTEMBED_CACHE_PATH`) always win over defaults.
  - `copilot/api.py:create_app()` uses `config.log_path()` whenever `log_path=None` (default), keeping `DEFAULT_LOG_PATH` exported for compatibility.
- **V2 (FastAPI ASGI entrypoint):**
  - `copilot/vercel_app.py` exports `app = create_app()` so Vercel can import the ASGI FastAPI instance directly.
  - `pyproject.toml` sets `[tool.vercel]` `entrypoint = "copilot.vercel_app:app"`.
- **V3 (Vercel configuration & upload exclusions):**
  - `vercel.json` configures `copilot/vercel_app.py` with `maxDuration: 300`.
  - `.vercelignore` excludes dev/test/local artifacts (`.venv/`, `.git/`, `.github/`, `.claude/`, `.pytest_cache/`, `__pycache__/`, `*.pyc`, `.env`, `.env.*`, `tests/`, `evals/`, `specs/`, `scripts/`, `db/`, `logs/`, `docs/`, `*.docx`, `try_store.py`, `quickbasket.db`, `*.npy`, `*.pkl`, `*.parquet`) while preserving `copilot/`, `data/`, `web/`, `pyproject.toml`, `uv.lock`, `.python-version`, and `vercel.json`.
- **V4 (Zero local regression):**
  - Running locally (`VERCEL` unset) behaves identically to before, and all Phase 1 and Phase 2 tests stay green.

## 4. Acceptance criteria
- **V1-a:** Given `VERCEL` is unset, then `config.is_vercel()` is `False`, `config.db_path() == "db/quickbasket.db"`, `config.log_path() == "logs/copilot.jsonl"`, and `config.fastembed_cache_path()` ends with `.cache/fastembed` (normalized).
- **V1-b:** Given `VERCEL=1` and no overrides, then `config.is_vercel()` is `True`, `config.db_path() == "/tmp/quickbasket.db"`, `config.log_path() == "/tmp/copilot.jsonl"`, and `config.fastembed_cache_path() == "/tmp/fastembed"`.
- **V1-c:** Given `VERCEL=1` and explicit `DB_PATH`, `LOG_PATH`, `FASTEMBED_CACHE_PATH`, then the explicit values win.
- **V1-d:** Given `VERCEL=1` and `create_app()` called without `log_path`, then customer login logs are written to `config.log_path()` (`/tmp/copilot.jsonl` when `LOG_PATH` is not overridden).
- **V2-a:** Given `VERCEL=1` and offline test stubs for `get_model`, `get_vector_client`, and `get_embeddings`, when `copilot.vercel_app` is imported, then `app` is a `FastAPI` instance whose `GET /` and `GET /api/health` return `200`.
- **V3-a:** Given `pyproject.toml`, `vercel.json`, and `.vercelignore`, then `[tool.vercel]` points to `copilot.vercel_app:app`, `vercel.json` is valid JSON with `maxDuration: 300`, and `.vercelignore` excludes `tests/`, `evals/`, `specs/`, `db/`, `logs/`, `.env`, and `*.docx` while keeping `copilot/`, `data/`, and `web/`.
- **V4-a:** Given the whole codebase, `test_G18a_settings_are_read_only_in_config` and all Phase 1 + Phase 2 tests still pass.

## 5. Edge cases
- In-memory sessions, rate limits (`RecentCount`), LangGraph checkpoints (`InMemorySaver`), and `/tmp` SQLite/logs are ephemeral per Vercel serverless instance (documented honestly in `README.md`).

## 6. Not included
- External Postgres/Redis session & ticket persistence (optional future scaling upgrade).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Fix the 3 Vercel blockers (ASGI entrypoint, `/tmp` paths under `VERCEL`, `.vercelignore` + `vercel.json`) before deploying? | Yes, requested (28 December 2026) |

## 8. Change log
- v1 (28 December 2026): initial spec for Vercel deployment readiness
