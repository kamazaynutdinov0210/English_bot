# Deployment

## Local dev
As README. SQLite quick path; Postgres via compose. `alembic upgrade head`; `app.cli seed`; `app.cli generate-media` (optional).

## Docker Compose
`docker compose up --build`. env `.env`. `api` runs migrations+seed. `bot`,`worker`,`frontend`,`postgres`. 

## Production (not auto-deployed; no production publishing without owner approval)
- `APP_ENV=production`; `SECRET_KEY`≥32 random; `BOT_TOKEN`; `DATABASE_URL` Postgres; `MINIAPP_URL` **HTTPS**; `PUBLIC_BASE_URL` HTTPS.
- `BOT_MODE=webhook` + `WEBHOOK_URL` HTTPS + `WEBHOOK_SECRET`; mount `WEBHOOK_PATH`; `set_webhook`. Or polling.
- **Migrations**: `alembic upgrade head`; review autogen; non-destructive; backup before; downgrade.
- **Backups**: `pg_dump`/basebackup; **test restore**; media/object backup; secrets manager; schedule.
- **Worker**: run exactly one `app.worker.main` (idempotent+recovery; safe if accidentally double). 
- **TLS/HTTPS**, reverse proxy, security headers, least DB privs, no debug.
- **Logging/monitoring**: structured, no secrets; `/health`,`/health/ready`; alerts; notification ledger.
- **AI**: `WRITING_EVAL_PROVIDER=llm` + `LLM_*` server-only; cost/timeout/rate; golden-set; fallback offline; no key leaks.
- **Media**: CDN/object; licensed; size limits.
- **Verify in real Telegram Android/iOS/Desktop** before launch; set Mini App URL; pin BotFather.

## External services (no verified commercial pricing asserted)
Telegram Bot API (free; rules/rate-limits); hosting; PostgreSQL; **optional** managed video (compare current terms; not locked); **optional** LLM provider (cost; not required); media storage/CDN; secret manager; monitoring. 

## Commands
```
python -m app.cli seed
python -m app.cli generate-media
python -m app.cli grant-admin <telegram_id> super_admin
alembic upgrade head | revision --autogenerate | downgrade -1
python -m app.bot.runner
python -m app.worker.main
uvicorn app.main:app --host 0.0.0.0 --port 8000
cd frontend && npm run build
```

## Known limitations
- No live Telegram/token/live-client verification here; no real LLM key; no verified commercial video pricing.
- Placement not calibrated; not official; **Speaking is not part of the placement test** (it is practised separately and reported only as an indicative, low-confidence estimate); Listening needs audio.
- Speaking needs a speech-to-text provider for feedback; without one the attempt is saved but returns **no score**. Pronunciation is **never** scored — a text transcript carries no phonetic signals, and the UI says "not measured".
- Writing offline basic if no LLM; LLM quality needs golden-set.
- FSRS-style scheduler (simplified, not trained FSRS-6) default; SM-2 selectable; history preserved via ReviewEvent; in-memory rate-limit; single scheduler; Uzbek partial; no hls.js bundling (native+provider; fallback); no browser-level E2E (Playwright) run; mypy/ruff/tests/build are run; backups documented not executed.
- Not penetration-tested; production hardening checklist required.
