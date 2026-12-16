# Deployment Handoff

## 1. Goal
Run English_bot in production on Render (API, polling bot, reminder scheduler and PostgreSQL), with the Mini App on Vercel. Cloudflare is optional, for a custom domain.

## 2. Current stopping point
- The patch is applied on branch `claude/deployment-audit` (2 commits) and verified locally (see §5).
- **Nothing is deployed.** No Render, Vercel or Cloudflare account was touched.
- Service URLs: none yet. They will be filled in after the owner applies `render.yaml` and deploys `frontend/` on Vercel.

## 3. Files changed
| File | Change |
|---|---|
| `backend/app/config.py` | `normalize_database_url()` plus a validator on `database_url` |
| `backend/alembic/env.py` | Uses the same normalization |
| `backend/app/bot/runner.py`, `backend/app/worker/main.py` | Call `validate_production()` on start |
| `backend/release.sh` (new) | Migrations (`alembic upgrade head`) plus idempotent seed. Fails loudly |
| `backend/docker-entrypoint.sh` | Calls `release.sh`. No more `\|\| true` |
| `backend/Dockerfile` | Installs dependencies from `pyproject.toml`; copies `release.sh` |
| `docker-compose.yml` | Removes a stale note |
| `.env.example` | `STRICT_INITDATA_REPLAY` → `STRICT_INIT_DATA_REPLAY` |
| `render.yaml` (new) | Blueprint: DB, API, bot worker, scheduler worker |
| `frontend/vercel.json` (new) | Vite build plus rewrites of `/api`, `/media` and `/seed-assets` to Render |
| `backend/tests/test_database_url.py` (new) | 7 tests |
| `docs/audit/REPOSITORY_AUDIT.md`, `docs/deployment/*.md` (new) | Audit, architecture, Render, Vercel, Cloudflare and variable docs |
| `docs/PRODUCTION_DEPLOYMENT.md` | "Outdated" warning banner |

## 4. What changed and why
Provider database URLs now work (F2). Migration failures stop the deploy instead of being hidden (F3). Migrations actually run in Docker; before, `python -m alembic` always failed silently (F15). The image installs the same dependencies as CI (F4). The rate limiter sees real client IPs on Render (F5). The bot and worker refuse an unsafe production config (F9). One `.env.example` key is fixed (F8). The deployment config and docs are new or corrected (F7).

## 5. Verification (local, run by this session on 2026-12-17, Windows, Python 3.12.10, Node 26.13.0)
| Check | Command | Result |
|---|---|---|
| Backend tests | `cd backend && APP_ENV=test BOT_TOKEN=123456:CI_TOKEN SECRET_KEY=ci-secret-key-ci-secret-key-32b DATABASE_URL="sqlite+aiosqlite:///:memory:" MINIAPP_URL=http://localhost:5173 python -m pytest -p no:warnings -q` | **passed**: 153 passed (0 skipped) |
| New URL tests | same env, `python -m pytest ... tests/test_database_url.py` | **passed**: 7 passed |
| Lint | `ruff check app tests` | **passed**: all checks passed after fixing import grouping in the new test |
| Type check | `mypy app` | **passed**: no issues in 46 files |
| Frontend install + build | `cd frontend && npm ci && npm run build` | **passed**; `npm ci` reported 2 audit vulnerabilities (1 moderate, 1 high) |
| `docker build ./backend` | `docker build` | **not run**: Docker CLI 29.10.1 exists, daemon unavailable |
| PostgreSQL migration up/down/up + seed | — | **not run locally**: no PostgreSQL/Docker here; covered by GitHub CI |
| API in `APP_ENV=production`, rate limiting, bot/worker fail-fast | — | **not run in this session** (reported as run by the audit session on 2026-12-16) |
| Real Telegram, Render and Vercel | — | **blocked**: need the owner's token and accounts |

## 6. What did not work / still open
- **Docker build** was not verified locally (no daemon).
- **F1 webhook mode** is still not wired up, so stay on `BOT_MODE=polling`.
- **F6 uploads** need a Render disk (or R2 later).
- **F10** has no scheduler lock: keep 1 instance.
- **F12** licence is the owner's choice. **F13** history and dependency scanning are not added.

## 7. Next exact step
1. Check that GitHub CI goes green on `claude/deployment-audit` (including the Postgres migration job), then merge to `main` when the owner asks.
2. Run `docker build ./backend` once, locally or in CI.
3. Follow [render.md](render.md) → Blueprint, then [vercel.md](vercel.md), then the verification lists in both docs.
