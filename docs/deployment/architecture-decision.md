# Architecture Decision — Production Hosting

- **Status:** Implemented on branch `claude/deployment-audit` (C1–C8). C9 (webhook) is not done. Nothing has been deployed.
- **Date:** 2026-12-16
- **Based on:** [`docs/audit/REPOSITORY_AUDIT.md`](../audit/REPOSITORY_AUDIT.md)

## Context
The repository contains four runtime processes and one database (audit §2, verified):

| Process | Command | Kind |
|---|---|---|
| API | `uvicorn app.main:app` | HTTP |
| Bot | `python -m app.bot.runner` | Long-running, polls Telegram |
| Scheduler | `python -m app.worker.main` | Long-running loop |
| Mini App | `npm run build` → static `dist/` | Static SPA |
| Database | PostgreSQL 16 | Relational, durable |

The Mini App loads `/api`, `/media` and `/seed-assets` with **relative URLs**, so it must be served same-origin with the API, or through a proxy that rewrites those paths to the API.

## Decision
| Component | Platform | Service type | Instances |
|---|---|---|---|
| API | Render | **Web Service** (Docker, root `backend/`), health check `/health/ready` | 1 (in-memory rate limiter, see audit F5) |
| Bot | Render | **Background Worker** (same image), `BOT_MODE=polling` | **exactly 1** |
| Scheduler | Render | **Background Worker** (same image) | **exactly 1** |
| Database | Render | **PostgreSQL**, same region as the services; internal connection string | 1 |
| Mini App | **Vercel** (Vite preset, root `frontend/`) | Static site with rewrites: `/api/*`, `/media/*` and `/seed-assets/*` go to the Render API URL | — |
| Admin uploads | Render **persistent disk** on the API at `/app/media` (only needed if admins upload media) | — | — |
| DNS / TLS | Cloudflare, **optional**, only for a custom domain | — | — |
| Object storage (R2) | **Not required now.** Revisit if uploads must outgrow one API instance | — | — |

### Why
- **Polling, not webhook.** Webhook mode is broken (audit F1). Polling needs no public bot endpoint and runs naturally as a Render Background Worker. Never run polling and webhook for the same token at once.
- **The bot and scheduler stay separate workers.** That is how the code is built. Merging them would be a code change made only to save cost. It is possible later if the owner wants it.
- **Vercel for the frontend.** It is a real Vite SPA, and Vercel rewrites keep it same-origin with the API, so no CORS or media-URL changes are needed. *Equal alternative:* a Render **Static Site** with the same rewrite rules keeps everything in one dashboard. Either works; pick one, not both.
- **No serverless for the bot or scheduler.** Both are infinite loops.

### Cost note

Render Background Workers and persistent disks have no free tier. The owner should check current Render pricing for 1 web service, 2 workers, 1 Postgres and an optional disk. No price is claimed here.

## Code changes (C1–C8 made; C9 open)
| # | Change | Fixes |
|---|---|---|
| C1 | Normalize `DATABASE_URL`: rewrite `postgres://` and `postgresql://` to `postgresql+asyncpg://` in `config.py` and `alembic/env.py` | F2 |
| C2 | Remove `\|\| true` from `docker-entrypoint.sh`; move migrations and seed into `backend/release.sh` (using the `alembic` command, not `python -m alembic`) and run it as Render's **pre-deploy command** | F3, F15 |
| C3 | Install the backend in the Dockerfile from `pyproject.toml` (`pip install .`), not from a hand-written list | F4 |
| C4 | Set `FORWARDED_ALLOW_IPS=*` on the Render API (uvicorn reads it) so the rate limiter sees real client IPs | F5 |
| C5 | Call `validate_production()` in the bot and worker entry points | F9 |
| C6 | Fix `STRICT_INITDATA_REPLAY` → `STRICT_INIT_DATA_REPLAY` in `.env.example` | F8 |
| C7 | Add `render.yaml` (Blueprint) and `frontend/vercel.json` (rewrites) | — |
| C8 | Correct `docs/PRODUCTION_DEPLOYMENT.md` (remove non-existent variables and the unverified "deployment date") and add `render.md`, `vercel.md`, `environment-variables.md` and `cloudflare.md` | F7 |
| C9 | *(Optional, separate approval)* Mount the webhook route so webhook mode works | F1 |

## Rollback

Each Render service keeps its previous deploys, and "Rollback" redeploys one. Database migrations are the only non-trivially reversible step. Take a Render Postgres backup before the first production migration, and before any later one. Each Alembic migration has a `downgrade` that CI tests.
