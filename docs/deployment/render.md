# Deploying on Render

Architecture: [architecture-decision.md](architecture-decision.md) · Variables: [environment-variables.md](environment-variables.md)

| Render resource | Type | Command | Instances |
|---|---|---|---|
| `english-bot-db` | PostgreSQL | — | 1 |
| `english-bot-api` | Web Service (Docker) | Dockerfile `CMD` (uvicorn :8000). Pre-deploy: `/app/release.sh` | 1 |
| `english-bot-telegram` | Background Worker (Docker) | `python -m app.bot.runner` | **exactly 1** |
| `english-bot-scheduler` | Background Worker (Docker) | `python -m app.worker.main` | **exactly 1** |

All four are defined in `render.yaml` at the repository root, in region `frankfurt`. Change the region in every block if needed, keeping them identical so the services use the database's internal network.

## Before you start
- A Telegram bot token from @BotFather. **Stop any other process that polls this token** (a laptop, another server), or Telegram returns 409 Conflict.
- The Render plan supports Background Workers and pre-deploy commands (paid instance types). Check current pricing.

## Option A — Blueprint (recommended)

1. https://dashboard.render.com → **New → Blueprint**.
2. Connect GitHub and choose `kamazaynutdinov0210/English_bot`, branch `main`.
3. Render reads `render.yaml` and asks for every `sync: false` value:
   - `BOT_TOKEN` (the same value for all three services)
   - `MINIAPP_URL`: the Vercel URL. If Vercel isn't deployed yet, enter a placeholder and update it later
   - `PUBLIC_BASE_URL`: `https://english-bot-api.onrender.com`, or the URL Render shows
   - `BOT_NAME`, `SUPPORT_CONTACT`, `INITIAL_ADMIN_TELEGRAM_IDS`
4. Choose a database plan. Don't use the free plan for real users, because it expires.
5. **Apply.** Render creates the database first, then the services.

## Option B — Manual

Create the database first. Then create each service with these settings:
- **Runtime:** Docker
- **Root Directory:** empty
- **Dockerfile Path:** `./backend/Dockerfile`
- **Docker Build Context:** `./backend`

Per service:
- **API:** Web Service. Health Check Path `/health/ready`. Pre-Deploy Command `/app/release.sh`. Leave the Docker command empty to use the Dockerfile `CMD`.
- **Bot:** Background Worker. Docker Command `python -m app.bot.runner`.
- **Scheduler:** Background Worker. Docker Command `python -m app.worker.main`.

Add the variables from [environment-variables.md](environment-variables.md). For `DATABASE_URL`, use the database's **Internal Database URL**. Use one `SECRET_KEY` value for all three services.

## Uploaded media (optional)

If admins will upload video, images or audio in the CMS, uncomment the `disk:` block in `render.yaml`, or add a disk in the dashboard: mount path `/app/media`, 1 GB.
Without a disk, uploads are **deleted on every deploy**. Seeded content is unaffected because it ships in the image.

## Verify (a green build is not enough)

1. **API logs:** the pre-deploy step prints Alembic `Running upgrade …` (first deploy) and `seeded: {...}`. `https://<api>.onrender.com/health/ready` returns `{"status":"ready","db":"ok"}`.
2. **Bot logs:** no `Unsafe production configuration` and no `TelegramConflictError`. Send `/start` to the bot from a test account; it should answer and offer the Mini App button.
3. **Scheduler logs:** `scheduler started; interval=30s`.
4. **Mini App:** open it from the bot. Onboarding loads, and the network tab shows `/api/...` returning 200.
5. **Persistence:** finish one lesson step, click **Manual Deploy → Restart** on the API and bot, and check the progress is still there.
6. Check that **exactly one** bot worker instance is running.

Record the service URLs and this evidence in [DEPLOYMENT_HANDOFF.md](DEPLOYMENT_HANDOFF.md).

## Backups and rollback
- Before every deploy that adds a migration, take a backup (Render's PostgreSQL page → Backups / Export). Paid plans have point-in-time recovery.
- **Code rollback:** service → Events → choose a previous deploy → **Rollback**.
- **Schema rollback**, only if a migration must be undone: open the API **Shell** and run `alembic downgrade -1` **before** rolling back the code. Every migration has a tested `downgrade` (CI runs an up/down/up cycle).

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| `ModuleNotFoundError: psycopg2` | Should not happen now that URLs are normalized. Check `DATABASE_URL` is a Postgres URL |
| `Unsafe production configuration: SECRET_KEY…` | Set `SECRET_KEY` to ≥32 random characters, the same value on all services |
| Bot log `Conflict: terminated by other getUpdates request` | Another process polls the same token. Stop it, and keep 1 bot instance |
| Mini App shows a network error | Check the API URL in `frontend/vercel.json` and that `/health/ready` is up |
| All users get `429 rate limit exceeded` | `FORWARDED_ALLOW_IPS=*` is missing on the API |
