# Deployment Handoff

## 1. Goal
Run English_bot in production on Render (API, polling bot, reminder scheduler and PostgreSQL), with the Mini App on Vercel. Cloudflare is optional, for a custom domain.

## 2. Current stopping point
- The audit and the code/config changes are done on branch `claude/deployment-audit`, and verified locally (see §5).
- **Nothing is deployed.** No Render, Vercel or Cloudflare account was touched.
- The branch could not be pushed (no write access to the GitHub repo). It is delivered as a patch.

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

## 5. Verification (local, 2026-12-16)
| Check | Result |
|---|---|
| `pytest -q` | 151 passed, 2 skipped |
| `ruff check app tests`, `mypy app` | clean |
| `npm ci && npm run build` | pass |
| `alembic upgrade head` + seed against **PostgreSQL 16** using a `postgresql://` URL, run twice | pass; second seed inserted 0 rows |
| `alembic downgrade base && alembic upgrade head` on PostgreSQL 16 | pass |
| API in `APP_ENV=production`: `/health`, `/health/ready`, `/seed-assets/...` | 200, DB ok |
| Rate limiting with `FORWARDED_ALLOW_IPS=*` | separate bucket per forwarded IP |
| Bot/worker with a short `SECRET_KEY` in production | exit with `Unsafe production configuration` |
| `docker build` | **not run** (no Docker available) |
| Real Telegram, Render and Vercel | **blocked**: need the owner's token and accounts |

## 6. What did not work / still open
- **Pushing to GitHub**: no write access from the audit session.
- **F1 webhook mode** is still not wired up, so stay on `BOT_MODE=polling`.
- **F6 uploads** need a Render disk (or R2 later).
- **F10** has no scheduler lock: keep 1 instance.
- **F12** licence is the owner's choice. **F13** history and dependency scanning are not added.

## 7. Next exact step
1. Apply the patch and push `claude/deployment-audit`. Check that GitHub CI goes green (including the Postgres migration job), then merge.
2. Run `docker build ./backend` once, locally or in CI.
3. Follow [render.md](render.md) → Blueprint, then [vercel.md](vercel.md), then the verification lists in both docs.
