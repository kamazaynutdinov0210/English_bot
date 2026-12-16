# Repository Audit — English_bot

- **Audited commit:** `b0a77f6` (branch `main`, 2026-12-11)
- **Audit date:** 2026-12-16
- **Scope:** full source tree, CI, Docker and the existing docs. Read-only: no
  provider account was touched and nothing was deployed.

Status labels used below:

| Label | Meaning |
|---|---|
| **verified** | Confirmed by reading the code or running a command; evidence given |
| **assumed** | Inferred, not proven |
| **not checked** | Out of reach in this audit |
| **blocked** | Needs access or an action this audit could not take |

---

## 1. Verification evidence (run during the audit)
| Check | Command | Result |
|---|---|---|
| Backend install | `pip install -e "backend[dev]"` (Python 3.13 locally; the project targets 3.12) | **passed** |
| Backend tests | `python -m pytest -p no:warnings -q` (same env vars as CI, SQLite in memory) | **passed**: 144 passed, 2 skipped |
| Lint | `ruff check app tests` | **passed** |
| Type check | `mypy app` | **passed**: no issues in 46 files |
| Frontend install + build | `npm ci && npm run build` (`tsc -b && vite build`) | **passed** |
| PostgreSQL migration cycle | CI job `alembic upgrade/downgrade` on Postgres 16 | **not run locally** (no Postgres here); exists in CI |
| Docker image builds | `docker build` | **not run** (no Docker daemon here) |
| Secret scan (tracked files) | grep for Telegram-token-shaped strings; `.env` is not tracked | **passed**: nothing found. Git history was cloned at depth 1 only, so older history was **not checked** |
| Real Telegram run | — | **blocked**: needs a bot token |

---

## 2. Stack and structure
| # | Item | Finding | Status |
|---|---|---|---|
| 1 | Languages / runtime | Python ≥3.12 (`backend/pyproject.toml`), TypeScript + React 18 + Vite 5 (`frontend/`). Docker images: `python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine` | verified |
| 1 | Dependency manager | Backend: setuptools/pip via `pyproject.toml` with **no lockfile** (`>=` ranges only). Frontend: npm with `package-lock.json` | verified |
| 2 | Telegram library | aiogram v3 (`backend/app/bot/main.py`) | verified |
| 2 | Bot entry point | `python -m app.bot.runner` | verified |
| 3 | Polling vs webhook | **Polling works.** In webhook mode `runner.py` registers the webhook with Telegram, but the FastAPI app **never mounts** the webhook route: `make_webhook_router`/`build_webhook_router` are defined in `app/bot/webhook.py` and called nowhere (`grep` finds no caller). Telegram would get 404s and the bot would go silent. **Webhook mode is currently broken.** | verified |
| 3 | Polling start | `run_polling` calls `delete_webhook(drop_pending_updates=True)` and then `start_polling`, so a stale webhook is cleared on start | verified |
| 4 | HTTP API | FastAPI `app.main:app`. Routes under `/api/*`, plus `/health`, `/health/ready` (DB check), `/media/*` (uploads) and `/seed-assets/*` (bundled originals) | verified |
| 4 | Workers / schedulers | `python -m app.worker.main`: notification scheduler loop over a DB-backed queue, every `SCHEDULER_INTERVAL_SECONDS` (30 s) | verified |
| 5 | Database | SQLAlchemy 2 async. PostgreSQL via asyncpg in production; SQLite for dev and tests. Alembic with 3 migrations; CI runs an up/down/up cycle on Postgres 16 | verified |
| 5 | Seed data | `python -m app.cli seed`, described as idempotent | verified (command exists), idempotency **assumed** from docs and tests |
| 6 | File/media storage | Admin uploads are written to `MEDIA_DIR` on **local disk** and served at `/media/...`. Optional voice storage goes to `SPEAKING_AUDIO_DIR` (off by default). Bundled seed assets ship inside the image | verified |
| 7 | Frontend | Real Vite + React SPA (Telegram Mini App). It calls `VITE_API_BASE` (default `/api`) and loads media through **relative** `/media/...` and `/seed-assets/...` URLs, so it expects to be served **same-origin** with the API (the nginx config proxies those paths) | verified |
| 8 | Tests | 20 pytest modules (API end-to-end, bot, migrations, SRS, writing eval, initData, …) | verified |
| 8 | CI | `.github/workflows/ci.yml`: ruff, mypy, pytest, Postgres migration cycle, frontend build, basic secret scan | verified (file read); CI run status on GitHub **not checked** |
| 8 | Docker | `backend/Dockerfile`, `frontend/Dockerfile` (+ nginx), `docker-compose.yml` with postgres, api, bot, worker and frontend services | verified |
| 8 | Existing deploy files | No `render.yaml`, no `vercel.json` | verified |
| 9 | External integrations | Telegram Bot API; optional OpenAI-compatible LLM (`LLM_*`) and speech-to-text (`STT_*`) | verified |

---

## 3. Environment variables the code reads

These come from `backend/app/config.py` (pydantic-settings, not case-sensitive). The full list is in
[`docs/deployment/environment-variables.md`](../deployment/environment-variables.md).
In production, `Settings.validate_production()` makes the API refuse to start when
`SECRET_KEY` is the default or shorter than 32 characters, when `BOT_TOKEN` is empty, or when webhook mode lacks an
https `WEBHOOK_URL` and a `WEBHOOK_SECRET`. — **verified**

---

## 4. Findings: risks, defects and technical debt

Severity is the impact on a Render deployment.

| ID | Severity | Finding | Evidence | Status |
|---|---|---|---|---|
| F1 | **High** | **Webhook mode is broken.** The route is never mounted, so `BOT_MODE=webhook` silently drops every update. Deploy in **polling** mode until this is fixed. | `app/bot/webhook.py`, `app/main.py` | verified |
| F2 | **High** | **The `DATABASE_URL` driver prefix is required.** The app and Alembic both need `postgresql+asyncpg://…`. Render (and most providers) hand out `postgresql://…`, which makes SQLAlchemy try the sync `psycopg2` driver. psycopg2 is not installed, so startup fails. | `app/db.py`, `alembic/env.py` | verified (code); failure mode **assumed** from SQLAlchemy behaviour |
| F3 | **High** | **Migration failures are hidden.** `docker-entrypoint.sh` runs `alembic upgrade head \|\| true` and `seed \|\| true`, so a failed migration still starts the API against a stale schema. | `backend/docker-entrypoint.sh` | verified |
| F4 | Medium | **The Dockerfile drifts from `pyproject.toml`.** It installs an unpinned, hand-written package list instead of the project, so the image and CI can resolve different versions. Nothing is pinned anywhere. | `backend/Dockerfile` | verified |
| F5 | Medium | **Rate limiting behind a proxy.** The limiter keys on `request.client.host`. Uvicorn trusts `X-Forwarded-For` only from 127.0.0.1 by default, so behind Render's load balancer every user may share one per-path bucket (120/min API, 20/min `/auth`). This can throttle all users together. The limiter is also in-memory, so it only works correctly with a **single API instance**. | `app/main.py`, `app/security.py` | code verified; production behaviour **assumed** |
| F6 | Medium | **Media is stored on local disk.** Admin uploads go to the container filesystem. On Render this is **wiped on every deploy** unless a persistent disk is attached. A disk limits the service to one instance and turns off zero-downtime deploys. | `app/api/routes/media.py` | verified |
| F7 | Medium | **Existing docs are inaccurate.** `docs/PRODUCTION_DEPLOYMENT.md` lists `ADMIN_TOKEN`, `RATELIMIT_BACKEND` and `REDIS_URL`, which the code never reads. It suggests `python -m app.bot.webhook` (a module with no entry point) and gives a "Deployment date" with no evidence of a real deployment. | `grep` of `backend/app` | verified |
| F8 | Low | **Misspelt variable in `.env.example`.** `.env.example` sets `STRICT_INITDATA_REPLAY`, but the setting is `strict_init_data_replay`, whose env name is `STRICT_INIT_DATA_REPLAY`. The example value is silently ignored. | `.env.example:38`, `config.py:50` | verified |
| F9 | Low | **The bot and worker skip the production config check.** Only the API lifespan calls `validate_production()`, so a misconfigured bot or worker starts anyway. | `app/bot/runner.py`, `app/worker/main.py` | verified |
| F10 | Low | **Two schedulers can run at once.** The worker docs say "run exactly one". Uniqueness and status transitions make a double run "safe", but there is no lock. Render must run exactly **1** instance of each worker, and of the polling bot (Telegram returns 409 Conflict for two pollers). | `app/worker/main.py` | verified (code); concurrency safety **not checked** |
| F11 | Low | **No-op frontend lint script.** `npm run lint` is `eslint . \|\| true`, but eslint is not a dependency, so the script does nothing. | `frontend/package.json` | verified |
| F12 | Info | **No LICENSE file.** The README asserts original content but grants no licence. This is the owner's decision; do not invent one. | repo root | verified |
| F13 | Info | **The CI secret scan is minimal.** It is a pattern grep of `.env.example` plus a tracked-`.env` check, with no history scan (e.g. gitleaks) and no dependency audit (`pip-audit`, `npm audit`). | `ci.yml` | verified |
| F15 | **High** | **Migrations never ran in Docker.** `python -m alembic` fails in this project: `backend/alembic/` (the migrations folder) has an `__init__.py` and shadows the installed Alembic package. The old entrypoint used exactly that command, and `\|\| true` hid the error, so in Docker the schema was never migrated by the entrypoint. Use the `alembic` console script (as CI does). | Reproduced: `python -m alembic upgrade head` → `No module named alembic.__main__` | verified |
| F14 | Info | **Bundled seed audio is large** (`.wav`), which inflates every image. Acceptable for now. | `backend/app/seed/assets/audio` | verified |
### Positive findings (verified)
- Telegram `initData` HMAC is checked server-side. The bot token never reaches the frontend (`frontend/src/api/client.ts` only sends a Bearer session token).
- The production config check fails fast on an unsafe `SECRET_KEY`, a missing `BOT_TOKEN` or an unsafe webhook config.
- `/health` (liveness) and `/health/ready` (DB) endpoints exist and suit Render health checks.
- The unhandled-exception handler returns a generic 500 and never leaks internals.
- CORS is restricted to `MINIAPP_URL` origins in production.
- `.env` is git-ignored and not tracked.

---

## 5. Fixes applied on branch `claude/deployment-audit`

| Finding | Fix | Evidence |
|---|---|---|
| F2 | `normalize_database_url()` in `config.py`, also used by `alembic/env.py` | New tests in `tests/test_database_url.py`; Alembic upgraded a real Postgres 16 DB from a `postgresql://` URL |
| F3, F15 | New `backend/release.sh` (`set -eu`, `alembic upgrade head`, seed); entrypoint calls it without `\|\| true`; Render runs it as the pre-deploy command | Ran twice on Postgres 16: migrated to head; second seed added 0 rows |
| F4 | Dockerfile installs dependencies read from `pyproject.toml` | Extraction command run locally. `docker build` **not run** (no Docker here) |
| F5 | `FORWARDED_ALLOW_IPS=*` on the Render API (read by uvicorn) | Local run: two `X-Forwarded-For` IPs got separate 20/min `/auth` buckets |
| F7 | New `docs/deployment/*` docs; warning banner on `docs/PRODUCTION_DEPLOYMENT.md` | — |
| F8 | `.env.example` → `STRICT_INIT_DATA_REPLAY` | — |
| F9 | `validate_production()` in the bot and worker entry points | Bot and worker exit with `Unsafe production configuration` on a short key |
| — | `render.yaml`, `frontend/vercel.json` | Both parse. Applying them on Render/Vercel is **blocked** (owner accounts) |

Still open: F1 (webhook route), F6 (media needs a disk or R2), F10 (no scheduler lock), F11, F12 (licence: owner decision), F13.

After the fixes: `pytest` 151 passed, 2 skipped; `ruff` and `mypy` clean; `npm run build` passes.

## 6. Not checked / blocked
- **Blocked:** a real Telegram run, a Render/Vercel deploy and restart-persistence tests. These need the owner's bot token and provider accounts.
- **Blocked:** pushing changes to GitHub. This session has read-only access to the repository.
- **Not checked:** full git history for leaked secrets (depth-1 clone); `docker build`; the Postgres migration cycle locally (CI covers it); load or concurrency behaviour.
