# Telegram English Practice Platform

A complete **Telegram Mini App** + **bot** for systematic English learning on **CEFR** levels — not a set of scattered commands.

> **Honesty notice.** Level checks produce a *preliminary placement estimate*, never an official CEFR certificate, and are **not** statistically calibrated on a representative sample. Writing and Speaking feedback are automatic teaching feedback, not official scoring; without a configured provider an attempt is saved but receives **no score** rather than a fabricated one, and pronunciation is never scored. Watch progress is technical, not proof of attention. See [docs/assessment_methodology.md](docs/assessment_methodology.md) and [docs/security.md](docs/security.md).

## What it does

- **Telegram bot** entry point, communication, reminders (`/start /app /help /progress /settings /reminders /vocab /level /speak`).
- **Telegram Mini App** (mobile-first, React + TS) as the main learning space; official Telegram `initData` verified **server-side**.
- **Onboarding** + multi-skill **placement check** (Reading / Listening / Use of English / Writing) → preliminary CEFR profile + confidence + per-skill + recommendations. **Speaking is not part of the placement test** — it is practised separately and reported only as an indicative, low-confidence estimate.
- **Video lessons** inside the Mini App via provider-agnostic `VideoProvider` (**direct** mp4/HLS + **YouTube IFrame API** + transcript-only + external fallback); resume; captions/subtitles/transcript; per-lesson completion threshold; **quiz after video** with explanations; timestamps to rewatch; vocab harvest. *No copyrighted video; original demo assets generated.*
- **Reading** catalog by CEFR/topic/length/type/status; main-idea/detail/inference/word-in-context/position/sequence; true/false/not-given; short answer; results + explanations + suggested vocab + history.
- **Writing** tasks (sentences, message, paragraph, opinion, email, retell, describe, topic); saved draft + preserved original; **transparent rubric `writing-rubric-v1`** (Task Achievement, Coherence & Cohesion, Grammar Range & Accuracy, Lexical Resource, Mechanics, 0–4); per-criterion + concrete error quotes + corrected variant + stronger example; **LLM provider (OpenAI-compatible, server-side key, strict JSON, prompt-injection-safe, versioned) OR honest offline basic check**; submission never lost on provider failure; history + rewrite-compare + appeal.
- **Speaking** (voice practice): record in the Mini App (or send a Telegram voice message after `/speak`); provider-agnostic **speech-to-text** → **transparent rubric `speaking-rubric-v1`** (Task Completion, Fluency, Coherence, Grammar, Vocabulary, Pronunciation, 0–4); curated level-aware prompts; history; **honest degradation** — without an STT provider the attempt is saved and reported as *feedback unavailable* and **no score is invented**; **pronunciation is never scored** (a text transcript carries no phonetic signals); provider outages degrade instead of 500; voice files are **not kept on disk by default** and never land in the public `/media` tree; indicative skill estimate feeds the profile (low confidence, `source="learning"`).
- **Vocabulary + SRS**: visual cards with **original generated SVG illustrations** (concrete words → picture card; abstract words → context card with the example sentence), **verified IPA** for all seeded words, pronunciation audio (original TTS for seeds), emoji, part of speech, translation in the chosen interface language, example + translation + collocations + CEFR + topics; **daily new-word goal** (separate from mandatory reviews; pause; backlog suggestion); **FSRS-style scheduler** (simplified FSRS-family implementation, **not** trained FSRS-6) with **SM-2** selectable via `SRS_ALGORITHM=sm2`; grades **Again/Hard/Good/Easy**; modes **Learn/Recall/Recognition/Audio/Context**; add words from lessons/reading/writing/tests/manual; dedupe; stats; transparent **learned** status.
- **Daily goals / XP / streaks / achievements**: meaningful actions only; **idempotent** (no double XP); local-date streaks.
- **Progress**: CEFR profile, per-skill, reading/listening/writing dynamics, vocab, lessons, regularity, next-week recommendations; not one opaque score.
- **Profile**: dedicated profile screen — identity, goal, target/diagnosed level, confidence, streak, achievements, consents, registration date, and one-tap **export / delete** of all personal data.
- **Re-diagnosis**: the level check can be **retaken at any time** from Progress/Profile to see how the level changed; the backend reuses an in-progress attempt instead of duplicating it.
- **Reminders** (opt-in; per-type; local time + **IANA timezone + DST**; days-of-week; quiet hours; pause; anti-spam; **durable queue + retries + idempotency + ledger + cancel-on-change + blocked-bot + Telegram 429**); **scheduler worker**.
- **Admin / CMS**: secure roles (**Super Admin / Content Manager / Teacher-Reviewer / Support / User**) and a **full tabbed CMS UI** in the Mini App (Overview, Courses, Lessons + video + quiz questions, Reading, Writing, Vocabulary, Media, Writing appeals, Users & roles, Audit); courses/lessons/video/subtitles/questions/reading/writing/vocab CRUD; publish/unpublish/archive/order; **secure upload** (no SSRF); **JSON + CSV import/export** for vocabulary; placement-item stats; problem-question; writing-appeal queue; delivery stats; **audit log**; least privilege.
- **Analytics** (privacy-safe learning events; admin reports).
- **i18n**: interface language **en + ru + uz(partial)**, separate from learned English; **not** hardcoded single language.
- **Security & privacy**: server-side `initData` HMAC + TTL + optional replay; session tokens; no bot token/secrets in frontend; user isolation; rate limiting; no-secret logs; account export + **deletion**; consents; webhook secret. See [docs/security.md](docs/security.md). **No hidden tracking.**
- **Accessibility**: large targets, contrast, labels, alt, no color-only meaning, captions/transcript; Telegram theme + safe areas + BackButton.

## Tech stack (justified — see docs/architecture.md)

**Backend:** Python 3.12 + **FastAPI**; **aiogram v3**; **SQLAlchemy 2.x async** + **Alembic**; **PostgreSQL** (prod) / SQLite (dev+tests); asyncpg/aiosqlite; pydantic-settings; httpx. **Worker** scheduler over a **DB-backed queue** (no Redis needed for MVP; Redis-compatible later). **Frontend:** **TypeScript + React + Vite**; official `telegram-web-app.js`. **Docker Compose.** No business-logic mixing; thin handlers → services.

## Quick start (local dev)

```bash
# backend
python -m venv .venv && . .venv/Scripts/activate        # Windows: .venv\Scripts\activate
pip install -e backend[dev]
cd backend
alembic upgrade head                                     # migrations
python -m app.cli seed                                   # original content (idempotent)
python -m app.cli generate-media                         # optional: original TTS/video (Windows SAPI + ffmpeg)
uvicorn app.main:app --reload --port 8000                # API
python -m app.bot.runner                                 # bot (BOT_TOKEN from @BotFather)
python -m app.worker.main                                # notification scheduler

# frontend
cd ../frontend && npm install && npm run dev             # http://localhost:5173
```

Copy `.env.example` → `.env`, set `BOT_TOKEN`, `SECRET_KEY`, `DATABASE_URL`, `MINIAPP_URL`. **Never** put secrets in the frontend.

### Docker Compose

```bash
cp .env.example .env        # fill BOT_TOKEN, SECRET_KEY...
docker compose up --build
```

Services: `postgres`, `api`, `bot`, `worker`, `frontend`. Migrations + seed run on `api` start.

### Real Telegram

Create bot via **@BotFather** → set `BOT_TOKEN`. The Mini App needs a **public HTTPS URL** (`MINIAPP_URL`); for local testing use a tunnel (e.g. `ngrok http 5173`) and point BotFather's Web App URL / menu button at it. Webhook mode: `BOT_MODE=webhook`, `WEBHOOK_URL=https://...`, `WEBHOOK_SECRET=...`, mount at `WEBHOOK_PATH`. See [docs/deployment.md](docs/deployment.md).

## Tests / quality

```bash
cd backend
python -m pytest -p no:warnings      # unit + integration + API end-to-end
ruff check app tests
mypy app
# frontend
cd ../frontend && npm run build      # tsc -b && vite build
```

CI (`.github/workflows/ci.yml`) runs on every push/PR: ruff, mypy, pytest, Alembic
migrations up/down/up against PostgreSQL 16, frontend `tsc -b && vite build`, and a
secret scan that fails if `.env` is tracked or `.env.example` contains real values.

## Docs

- [docs/architecture.md](docs/architecture.md) · [docs/product_requirements.md](docs/product_requirements.md)
- [docs/assessment_methodology.md](docs/assessment_methodology.md) · [docs/content_authoring.md](docs/content_authoring.md)
- [docs/security.md](docs/security.md) · [docs/deployment.md](docs/deployment.md)
- [docs/database.md](docs/database.md) (ER + entities) · [docs/api.md](docs/api.md) · [docs/telegram_commands.md](docs/telegram_commands.md)
- [docs/roles.md](docs/roles.md) · [docs/test_scenarios.md](docs/test_scenarios.md) · [docs/privacy.md](docs/privacy.md) · [docs/terms.md](docs/terms.md)
- [PRODUCTION_READINESS_AUDIT.md](docs/PRODUCTION_READINESS_AUDIT.md)
- [SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)
- [PRODUCTION_DEPLOYMENT.md](docs/PRODUCTION_DEPLOYMENT.md)
- [BACKUP_RESTORE_RUNBOOK.md](docs/BACKUP_RESTORE_RUNBOOK.md)
- [OPERATIONS_RUNBOOK.md](docs/OPERATIONS_RUNBOOK.md)
- [PILOT_TEST_PLAN.md](docs/PILOT_TEST_PLAN.md)
- [RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md)
- [PHASE_1_IMPLEMENTATION_REPORT.md](docs/PHASE_1_IMPLEMENTATION_REPORT.md)
- [PHASE_2_IMPLEMENTATION_REPORT.md](docs/PHASE_2_IMPLEMENTATION_REPORT.md)
- [PHASE_3_IMPLEMENTATION_REPORT.md](docs/PHASE_3_IMPLEMENTATION_REPORT.md)
- [PHASE_4_IMPLEMENTATION_REPORT.md](docs/PHASE_4_IMPLEMENTATION_REPORT.md)
- [FINAL_PROJECT_REPORT.md](docs/FINAL_PROJECT_REPORT.md)
- [STATUS_SUMMARY.md](STATUS_SUMMARY.md) · [CONTINUATION_STATUS.md](CONTINUATION_STATUS.md)

## Known limitations (honest)

- **No live Telegram client run in this environment** → the **server-side `initData` HMAC validation is verified** (signed with the real `BOT_TOKEN`: valid → 200, tampered → 401, missing → 401), bot handlers + webhook secret + sender are tested with a fake sender, and the API was probed over real HTTP. What is still **Not run** is Telegram *delivering* `initData` to a real Android/iOS/Desktop client over a public HTTPS domain. (P0 external dependency — see docs/SECURITY_AUDIT.md F-01; docs/PILOT_TEST_PLAN.md §9.)
- **Placement** is original + **not psychometrically calibrated** (no pilot data); confidence is heuristic; not official; **Speaking is not part of the placement test** (it is practised separately and feeds an *indicative*, low-confidence skill estimate); **Listening** needs audio (original generated TTS shipped; missing audio → not assessed). (Phase 2 calibrated path exists; empirical pilot pending.) 
- **Writing** without an LLM key uses an **offline basic check**, clearly labeled, not full grammar/meaning evaluation; LLM quality needs a golden-set eval. Human review/appeal scaffolding exists. (Phase 4 golden-set harness implemented; real LLM provider validation pending.)
- **Speaking** without a speech-to-text key records and saves the attempt but returns **no score** — the UI states this up-front via `/speaking/capabilities`. Pronunciation is **never** scored (text-only transcription). The offline evaluator is a heuristic, not a graded assessment; the speaking level estimate is indicative (confidence ≤ 0.4), never a certification.
- **SRS** uses the **FSRS-style scheduler** (simplified FSRS-family implementation; **not** the trained FSRS-6 model) with **SM-2** selectable via `SRS_ALGORITHM=sm2`; review history preserved via `ReviewEvent`. (Phase 3 completed; migration preserving history.)
- **Rate limiting** in-memory per-process (Redis-ready); **single scheduler** recommended for MVP. (Phase 2 documented; F-05 in SECURITY_AUDIT.md.)
- **Video**: direct provider playback across all Telegram WebViews not verified; YouTube embedding depends on owner; HLS needs a provider; original demo videos are generated. (P2 external — F-06 in audit.)
- **Uzbek UI** partial (falls back to en); content translations focus en+ru.
- **Security See** [SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md) for full P0–P3 findings and remediation plan.
- See [docs/deployment.md#known-limitations](docs/deployment.md) for production deployment notes.

## Original content & licensing

All seeded lessons, reading texts, writing tasks, placement items, vocabulary, generated audio/video are **original for this project**. No third-party copyrighted media is bundled. External video/audio/images require **licensed** sources + attribution; never download/copy without permission. See [docs/content_authoring.md](docs/content_authoring.md).



