# Environment Variables

**Source of truth:** `backend/app/config.py`. Names are not case-sensitive, and each variable maps to the field of the same name.
**Never commit real values.** Set them in the Render or Vercel dashboard. `.env.example` lists every variable with a safe placeholder.

Services: **API** = `english-bot-api` (web), **BOT** = `english-bot-telegram` (worker), **SCH** = `english-bot-scheduler` (worker), **FE** = Vercel.

## Required in production
| Variable | Services | Value | Notes |
|---|---|---|---|
| `APP_ENV` | API, BOT, SCH | `production` | Turns on `validate_production()` fail-fast checks |
| `DATABASE_URL` | API, BOT, SCH | Render internal connection string | `postgres://` and `postgresql://` are rewritten to `postgresql+asyncpg://` automatically |
| `SECRET_KEY` | API, BOT, SCH | Random, ≥32 characters | Signs session tokens. `render.yaml` generates it on the API and copies it to the workers |
| `BOT_TOKEN` | API, BOT, SCH | From @BotFather | Server-only. The API uses it to verify Mini App `initData`; the scheduler uses it to send reminders |
| `MINIAPP_URL` | API, BOT, SCH | `https://<project>.vercel.app` | Used for the bot's "Open app" button and the API's CORS allow-list. Comma-separated if there are several |
| `BOT_MODE` | BOT | `polling` | `webhook` is **not wired up** yet (audit F1); `disabled` turns the bot off |

## Recommended
| Variable | Services | Value | Notes |
|---|---|---|---|
| `PUBLIC_BASE_URL` | API | `https://english-bot-api.onrender.com` | The API's public URL |
| `BOT_NAME` | API, BOT | `@YourBot` | Used for deep links |
| `INITIAL_ADMIN_TELEGRAM_IDS` | API | `123456789` | Comma-separated. These users become SUPER_ADMIN on first login |
| `SUPPORT_CONTACT` | BOT | `@handle` or an email address | Shown to users |
| `FORWARDED_ALLOW_IPS` | API | `*` | Read by **uvicorn**, not the app. Needed behind Render's proxy so the rate limiter sees real client IPs |
| `PORT` | API | `8000` | Tells Render which port the container listens on |
| `MEDIA_DIR` | API | `/app/media` | Mount a Render disk here if admins upload media |

## Optional features (off by default)
| Variable(s) | Default | Purpose |
|---|---|---|
| `WRITING_EVAL_PROVIDER`, `LLM_API_BASE`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_INPUT_CHARS` | `offline` | AI writing feedback (any OpenAI-compatible API). Keep the key server-side |
| `SPEAKING_EVAL_PROVIDER`, `STT_PROVIDER`, `STT_API_BASE`, `STT_API_KEY`, `STT_MODEL`, `STT_TIMEOUT_SECONDS`, `STT_MAX_BYTES` | `offline` / `unavailable` | Speech-to-text for speaking practice |
| `SPEAKING_STORE_AUDIO`, `SPEAKING_AUDIO_RETENTION_DAYS`, `SPEAKING_AUDIO_DIR` | `false` | Keep voice files. This is personal data and needs a persistent disk |
| `NOTIFICATIONS_ENABLED_DEFAULT`, `SCHEDULER_INTERVAL_SECONDS`, `NOTIFICATION_*`, `TELEGRAM_API_BASE`, `TELEGRAM_SEND_RATE_PER_SECOND` | see `.env.example` | Reminder scheduler tuning |
| `RATE_LIMIT_PER_MINUTE`, `AUTH_RATE_LIMIT_PER_MINUTE`, `WRITING_SUBMIT_RATE_LIMIT_PER_HOUR` | 120 / 20 / 60 | In-memory, per API instance |
| `INIT_DATA_TTL_SECONDS`, `INIT_DATA_CLOCK_SKEW_SECONDS`, `STRICT_INIT_DATA_REPLAY`, `SESSION_TTL_SECONDS` | see `.env.example` | Telegram `initData` checks |
| `SRS_ALGORITHM`, `DAILY_NEW_WORDS_*`, `SRS_RETRY_MINUTES_AGAIN`, `OVERDUE_BACKLOG_THRESHOLD` | `fsrs` … | Vocabulary scheduling |
| `DEFAULT_INTERFACE_LANGUAGE`, `SUPPORTED_INTERFACE_LANGUAGES` | `en`, `en,ru,uz` | Interface languages |
| `MAX_UPLOAD_BYTES`, `ALLOWED_*_MIMES` | see `.env.example` | Upload limits |
| `ACCOUNT_DELETION_GRACE_DAYS` | `0` | Privacy |
| `DB_ECHO` | `false` | Never `true` in production (it logs SQL) |
| `WEBHOOK_URL`, `WEBHOOK_SECRET`, `WEBHOOK_PATH` | empty | Only after webhook mode is fixed |

## Frontend (Vercel)

No variables are needed: the app calls `/api`, which `frontend/vercel.json` rewrites to Render.
`VITE_API_BASE` exists but leave it unset. **Anything prefixed `VITE_` is public**, so never put a token or key in one.

## Variables that do NOT exist

Older docs mention `ADMIN_TOKEN`, `RATELIMIT_BACKEND` and `REDIS_URL`. The code never reads them, so setting them does nothing.
