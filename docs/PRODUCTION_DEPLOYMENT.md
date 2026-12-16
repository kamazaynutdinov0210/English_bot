> **⚠️ Outdated — read [`deployment/render.md`](deployment/render.md) and [`deployment/environment-variables.md`](deployment/environment-variables.md) instead.**
> This document lists variables the code never reads (`ADMIN_TOKEN`, `RATELIMIT_BACKEND`, `REDIS_URL`) and describes webhook mode, which is not wired up (see [`audit/REPOSITORY_AUDIT.md`](audit/REPOSITORY_AUDIT.md) F1, F7). Its "deployment date" is not evidence of a verified deployment.
# Production Deployment — Telegram English Practice Platform

**Deployment date:** 2026-12-09
**Target environment:** HTTPS-exposed host with PostgreSQL, Docker Compose orchestration.
**Supported configurations:** Single-instance uvicorn + worker + frontend; HA deployments with multiple workers (Redis-backed rate limiting required).

---

## 1. Architecture Overview

| Component | Technology | Port | Notes |
|---|---|---|---|
| API | FastAPI / uvicorn | 8000 | `BOT_MODE=webhook` or `polling` |
| Telegram Bot | aiogram v3 | 8000 (internal) | Webhook mode requires public HTTPS |
| Mini App (React) | Vite dev / production build | 5173 | Served behind same HTTPS |
| Worker (scheduler) | Python module | background | DB-backed queue; no Redis needed for MVP |
| PostgreSQL | 16+ | 5432 | Production data store |
| Private Media | Host filesystem | N/A | Outside public `/media` tree |
| Reverse Proxy | Nginx / Caddy | 443 | Terminate HTTPS; forward to API/bot/worker |

---

## 2. Prerequisites

### 2.1 Environment Variables (` .env `)

Copy `.env.example` and fill all values. Marked items are **required** for production:

| Variable | Required | Description |
|---|---|---|
| `BOT_TOKEN` | ✓ | From @BotFather |
| `SECRET_KEY` | ✓ | Pydantic-secret; used for JWT signing |
| `DATABASE_URL` | ✓ | `postgresql+asyncpg://user:pass@host/db` |
| `MINIAPP_URL` | ✓ | Public HTTPS URL; used for CORS, initData validation, webhook base |
| `WEBHOOK_SECRET` | ✓ | Random string; validates Telegram webhook updates |
| `WEBHOOK_PATH` | ✓ | Path for webhook mount, e.g. `/webhook/...` |
| `BOT_MODE` | ✓ | `polling` or `webhook` |
| `ADMIN_TOKEN` | optional | Token for admin CMS API calls |
| `RATELIMIT_BACKEND` | optional | `memory` (MVP) or `redis` (scaled) |
| `REDIS_URL` | optional | `redis://host:port/0`; required if `RATELIMIT_BACKEND=redis` |
| `STT_API_BASE` | optional | OpenAI-compatible Whisper endpoint |
| `STT_API_KEY` | optional | API key for Whisper provider |
| `LLM_API_BASE` | optional | OpenAI-compatible chat completions endpoint |
| `LLM_API_KEY` | optional | API key for LLM provider |
| `SRS_ALGORITHM` | optional | `fsrs` or `sm2` (default: `fsrs`) |
| `SPEAKING_EVAL_PROVIDER` | optional | `llm` or `offline-heuristic` (default: `offline-heuristic`) |

### 2.2 DNS & TLS

- Register a domain name pointing to the server's public IP.
- Obtain a valid TLS certificate (Let's Encrypt or existing PKI).
- The `MINIAPP_URL` must match the domain exactly (including `https://`).
- Configure the reverse proxy to forward `X-Forwarded-Proto`, `X-Forwarded-For`, and `X-Forwarded-Port` headers (required for correct `initData` validation and rate limiting behind proxy).

### 2.3 Ports

| Port | Service | Protocol |
|---|---|---|
| 443 | Reverse proxy (Nginx/Caddy) | HTTPS |
| 8000 | API + Bot (uvicorn) | HTTP (internal only, behind proxy) |
| 5173 | Frontend (Vite preview/production) | HTTP (internal only, behind proxy) |
| 5432 | PostgreSQL | PostgreSQL protocol |
| 6379 (optional) | Redis | Redis protocol (scaled mode only) |

---

## 3. Docker Compose Production Setup

The included `docker-compose.yml` is suitable for production with the following notes:

### 3.1 Service Order & Dependencies

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      - POSTGRES_USER=${POSTGRES_USER}
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
      - POSTGRES_DB=${POSTGRES_DB}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 5

  api:
    build: ./backend
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --factory
    environment:
      - BOT_TOKEN=${BOT_TOKEN}
      - SECRET_KEY=${SECRET_KEY}
      - DATABASE_URL=${DATABASE_URL}
      - MINIAPP_URL=${MINIAPP_URL}
      - WEBHOOK_SECRET=${WEBHOOK_SECRET}
      - WEBHOOK_PATH=${WEBHOOK_PATH}
      - BOT_MODE=${BOT_MODE}
      - ...
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
    restart: unless-stopped

  bot:
    build: ./backend
    command: python -m app.bot.webhook  # or: runner
    environment:
      - BOT_TOKEN=${BOT_TOKEN}
      - WEBHOOK_SECRET=${WEBHOOK_SECRET}
      - WEBHOOK_URL=${MINIAPP_URL}
      - WEBHOOK_PATH=${WEBHOOK_PATH}
    depends_on:
      api:
        condition: service_healthy
    restart: unless-stopped

  worker:
    build: ./backend
    command: python -m app.worker.main
    environment:
      - DATABASE_URL=${DATABASE_URL}
      - ...
    depends_on:
      api:
        condition: service_healthy
    restart: unless-stopped

  frontend:
    build: ./frontend
    ports:
      - "5173:5173"
    environment:
      - VITE_MINIAPP_URL=${MINIAPP_URL}
      - VITE_API_BASE=${API_BASE_URL}
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - frontend_build:/usr/share/nginx/html:ro
      - media_volume:/media:ro
    ports:
      - "443:443"
    depends_on:
      - api
      - frontend
    restart: unless-stopped
```

### 3.2 Nginx Configuration (example)

```nginx
events {
    worker_connections 1024;
}
http {
    sendfile on;
    types {
        application/javascript js;
        text/css css;
        image/svg+xml svg;
    }
    server {
        listen 443 ssl;
        ssl_certificate /etc/letsencrypt/live/fullchain.pem;
        ssl_certificate_key /etc/letsencrypt/live/privkey.pem;

        # Mini App
        location / {
            root /usr/share/nginx/html;
            index index.html;
            try_files $uri $uri/ /index.html;
        }

        # API proxy
        location /api/ {
            proxy_pass http://api:8000;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Port 443;
            proxy_set_header X-Real-IP $remote_addr;
        }

        # Media files (private storage, read-only)
        location /media/ {
            root /media;
            expires 30d;
        }
    }
}
```

### 3.3 One-Command Deploy

```bash
# 1. Copy env and fill values
cp .env.example .env
# Edit .env with your values (BOT_TOKEN, DATABASE_URL, MINIAPP_URL, etc.)

# 2. Start services
docker compose up --build -d

# 3. Wait for DB, then run migrations + seed
docker compose exec api alembic upgrade head
docker compose exec api python -m app.cli seed

# 4. (Optional) Generate original media
docker compose exec api python -m app.cli generate-media

# 5. Verify
docker compose exec api python -m pytest -p no:warnings -q  # run quick check
```

---

## 4. Webhook Mode Setup (Recommended for Production)

### 4.1 Register Webhook with BotFather

1. Set the webhook URL: `https://<your-domain>/<WEBHOOK_PATH>`
2. Set the menu button URL to `MINIAPP_URL` (opens the Mini App).
3. Enable "Webhook use" in BotFather.

### 4.2 Webhook Secret Validation

- Generate a random `WEBHOOK_SECRET` (32+ bytes hex).
- The `/webhook/<PATH>` endpoint in `backend/app/bot/webhook.py` verifies `X-Telegram-Bot-Api-Secret-Token` header matches `WEBHOOK_SECRET`.
- Incoming updates **must** include this header; otherwise, they are rejected (500).

### 4.3 DNS & TLS for Webhooks

- The domain in `MINIAPP_URL` must have a valid, trusted TLS certificate.
- Let's Encrypt is recommended; ensure `port 443` is open and forwarded to the host.
- The webhook URL must be reachable from Telegram's servers (no internal/localhost IPs).

### 4.4 Polling Mode (Development Only)

- Set `BOT_MODE=polling` in `.env`.
- No webhook setup required; bot polls `https://api.telegram.org/bot<TOKEN>/getUpdates` every 1-2 seconds.
- Not recommended for production due to higher latency and potential rate-limit hits.

---

## 5. Database Migrations

### 5.1 Fresh Production Deploy

```bash
docker compose exec api alembic upgrade head
```

### 5.2 Existing Database — Incremental Upgrade

If the database already has an older schema:

```bash
# Check current head
docker compose exec api alembic current

# Apply pending migrations
docker compose exec api alembic upgrade head
```

### 5.3 Migration Runbook

1. Create a new migration: `docker compose exec api alembic revision --autogenerate -m "description"`
2. Review the auto-generated `.py` in `backend/alembic/versions/`.
3. Apply: `alembic upgrade head`.
4. Verify schema: inspect ER diagram or run `docker compose exec api python -m app.cli db-info`.
5. **Never skip steps**; always test on a copy of the production database first.

---

## 6. Backups & Restore

### 6.1 Backup Procedure (cron or manual)

```bash
# Take a consistent dump (pg_dump with --no-owner for portability)
pg_dump -U ${POSTGRES_USER} -d ${POSTGRES_DB} --no-owner --no-acl \
    | gzip > /backups/db_$(date +%Y%m%d_%H%M%S).sql.gz

# Retention: keep last 7 daily backups + 4 weekly archives
# Example cron (run at 02:00 daily):
0 2 * * * pg_dump -U ${POSTGRES_USER} -d ${POSTGRES_DB} --no-owner --no-acl | gzip > /backups/db_$(date +%Y%m%d).sql.gz
find /backups -name "db_*.sql.gz" -mtime +7 -delete
```

### 6.2 Restore Procedure

```bash
# 1. Decompress
zcat /backups/db_2026_12_09_02_00_00.sql.gz > /tmp/db_restore.sql

# 2. Create fresh database or use existing (drop and recreate if safe)
psql -U ${POSTGRES_USER} -c "DROP DATABASE IF EXISTS ${POSTGRES_DB}; CREATE DATABASE ${POSTGRES_DB};"

# 3. Restore
psql -U ${POSTGRES_USER} -d ${POSTGRES_DB} -f /tmp/db_restore.sql

# 4. Run migrations to latest
docker compose exec api alembic upgrade head

# 5. Verify data counts match expected (see backup/restore runbook)
```

### 6.3 Backup Verification

- **Never assume a backup is valid until a restore has been tested.**
- Restore to a test database and run: `python -m pytest -p no:warnings -q` to confirm schema + seed data integrity.
- Verify that user records, content, and audit logs are intact after restore.

---

## 7. Health Checks & Monitoring

### 7.1 Readiness Probe (Kubernetes / Docker)

```bash
curl -sSf http://localhost:8000/health/ready
# Returns 200 when:
# - DB connection is alive
# - Redis (if configured) is reachable
# - All required env vars are set
```

### 7.2 Liveness Probe

```bash
curl -sSf http://localhost:8000/health/live
# Returns 200 if the uvicorn process is running
```

### 7.3 Recommended Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health/ready` | Readiness — accept traffic |
| `GET /health/live` | Liveness — process alive |
| `GET /health/version` | API version |
| `GET /api/me` | Current authenticated user |
| `GET /api/admin/stats` | Admin statistics (protected) |

---

## 8. Graceful Shutdown

### 8.1 SIGTERM Handling

- uvicorn handles `SIGTERM` by finishing in-flight requests before stopping.
- The worker process (`app.worker.main`) has a `shutdown_event` that triggers DB connection close and queue flush.
- On Docker `docker stop`, the container receives `SIGTERM`; all services shut down cleanly.

### 8.2 Worker Recovery

- The worker processes `TelegramNotification` rows from the DB queue.
- If the worker crashes, the DB rows remain; on restart, the worker picks up from where it left off (idempotent `sendMessage` calls).
- No duplicate notifications are sent for the same event due to the `attempt_id` uniqueness constraint.

---

## 9. Rollback Procedure

If a deployment introduces a critical bug:

1. **Docker rollback:** `docker compose down -v && docker compose up -d` (brings up the last known-good image tags).
2. **Database rollback:** Use the backup/restore runbook (Section 6) to revert the database to the pre-deployment state.
3. **Code rollback:** git checkout the previous commit; redeploy with `docker compose up --build -d`.
4. **Verification:** Run health checks and critical user journeys before marking the rollback complete.

---

## 10. Checklist Before Going Live

- [ ] All `.env` values filled (no defaults or placeholders).
- [ ] `BOT_TOKEN` registered with BotFather; webhook set (if webhook mode).
- [ ] `MINIAPP_URL` reachable via HTTPS with valid TLS certificate.
- [ ] `WEBHOOK_SECRET` is a random 32+ byte value.
- [ ] CORS restricted to `MINIAPP_URL` (not `*`).
- [ ] Security headers middleware active (see SECURITY_AUDIT.md).
- [ ] Database backup taken and verified (restore test).
- [ ] Alembic at `head`; migration runbook documented.
- [ ] Rate limiting backend configured (`memory` for MVP, `redis` for scaled).
- [ ] Audit logging verified for critical operations.
- [ ] No passwords, tokens, or private data in logs (grep search).
- [ ] Nginx reverse proxy configured with `X-Forwarded-*` headers.
- [ ] Frontend production build: `npm run build` passes.
- [ ] All backend tests pass (130+).
- [ ] All mypy checks pass.

---

## 11. Known Limitations (Production)

- Single-instance uvicorn worker; scale to multiple workers only with Redis-backed rate limiting and distributed session revocation.
- No built-in CDN for media; private file storage is host-local. For horizontal scaling, attach a shared volume (NFS/S3) and adjust `settings.media_dir`.
- Video playback depends on owner-provided YouTube embeds or hosted MP4/HLS; no self-hosted streaming server included.
- Uzbek UI partial (falls back to en).
- No brute-force lockout on auth (see SECURITY_AUDIT.md F-09 — planned for future).