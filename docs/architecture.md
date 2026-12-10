# Architecture

## Product summary

One coherent English-learning product inside Telegram:

- **Bot** = entry point + communication + reminders; not a duplicate UI.
- **Mini App** = main learning space.
- **Backend** = single modular monolith (no microservices for MVP).

## Key scenarios

1. `/start` → bot onboarding pointer → open Mini App (server-verified) → consent → language/goal/timezone/daily words/reminders opt-in → placement → Today.
2. Daily loop: due reviews + new words + lesson/reading/writing + daily goal + reminder + streak/XP.
3. Video lesson → progress → quiz → completion → vocab harvest.
4. Writing → saved original → rubric evaluation (offline/LLM) → feedback → history → rewrite-compare → appeal.
5. Speaking → session + task prompt → voice attempt (saved) → STT → rubric evaluation (offline/LLM) → rubric feedback → history. **Attempt is always saved; without an STT provider the result is an honest `failed` with no score.**
6. Admin manages content safely; analytics; audit.

## Diagram

```mermaid
flowchart TB
  TG[Telegram client] --> Bot[aiogram v3 Bot]
  TG --> App[Telegram Mini App<br/>React+TS+Vite]
  App -->|initData once| API[FastAPI]
  App -->|Bearer session| API
  Bot --> Services
  API --> Services
  Services[app.services<br/>assessment · quiz · writing_eval · speaking · speech<br/>vocab_srs · engagement · notifications · video]
  Services --> DB[(PostgreSQL / SQLite)]
  Worker[Scheduler worker<br/>python -m app.worker.main] --> DB
  Worker -->|sendMessage| TelegramAPI[Telegram Bot API]
  Bot --> TelegramAPI
  Services -.optional.-> LLM[OpenAI-compatible LLM]
  Services -.optional.-> STT[Speech-to-text provider]
  Services --> Media[(media / CDN / managed video)]
  Admin[Admin/CMS in Mini App] --> API
```

## Stack justification

- **Python 3.12 + FastAPI** — async, typed, OpenAPI, good Telegram/async ecosystem.
- **aiogram v3** — current stable async bot framework.
- **SQLAlchemy 2.x async + Alembic** — production ORM + reproducible migrations; **PostgreSQL** target; SQLite for dev/tests; portable types.
- **PostgreSQL** — relational + JSON + transactions + unique constraints for idempotency.
- **Modular monolith** — separation of handlers/API/services/data; no microservice overhead.
- **DB-backed notification queue + separate worker** — reliability without adding Redis for MVP. Redis-ready later for rate-limit/multi-instance (not wired). _Justified rejection of extra components._
- **Frontend TS + React + Vite** + official `telegram-web-app.js`.
- **VideoProvider** abstraction (direct/HLS/YouTube/none) + managed/CDN + local original; no self-hosted streaming for MVP.
- **WritingEvaluator** abstraction; LLM optional + offline basic fallback; versioned rubric; strict JSON.
- **SpeechToTextProvider** abstraction + **SpeakingEvaluator** abstraction; STT optional, offline evaluator fallback; provider errors degrade to an honest `failed` attempt, never a 500.
- **Docker Compose.**

## Module layout

```
backend/app/
  config.py db.py models.py security.py i18n.py timeutil.py cli.py main.py
  api/routes/{auth,me,assessment,lessons,reading,writing,speaking,vocab,progress,admin,media}.py
  bot/{main,webhook,runner}.py
  services/{users,assessment,quiz,writing_eval,speaking,speaking_eval,speaking_tasks,speech,
            vocab_srs,engagement,notifications,video,audit}.py
  worker/main.py
  seed/{seed.py,generate_media.py,content/*,assets/*}
  alembic/...
frontend/src/
  telegram api i18n components screens (+admin +speaking +profile)
```

## Data flow & transactions

Handlers thin → services. Multi-entity ops in **one transaction**; **unique keys** + `begin_nested` for idempotency; **403 user-isolation** on every user-scoped query; eager loading to avoid async lazy loads. Writing saved **before** evaluation; eval failure doesn't lose work. Reviews/XP/notifications/achievements idempotent. Speaking attempts are saved **before** transcription/evaluation, and an STT or evaluator outage degrades to an honest `failed` evaluation instead of losing the attempt or returning a 500. The speaking idempotency key is unique **per user** (`(user_id, idempotency_key)`).

## Security model

See [security.md](security.md).

## Extensibility

Add skills/CEFR items, providers, notification types, achievements, languages (i18n tables), content via CMS + seed (bulk import Phase 2). FSRS-style scheduler can replace SM-2 keeping `ReviewEvent` history. CAT/IRT later with pilot data. Redis backends.

The speaking **task catalog is code-curated** (`backend/app/services/speaking_tasks.py`); moving it into the CMS is the natural next step. A speech-to-text provider that emits **phonetic features** would be needed for real pronunciation scoring — until then the rubric leaves pronunciation explicitly unmeasured rather than guessing.

## Known limits

See [deployment.md](deployment.md#known-limitations).


