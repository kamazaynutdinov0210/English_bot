# Test scenarios

Automated (pytest; see `backend/tests`). Browser-level Playwright not run here.

## Auth (implemented)
valid initData; tampered sig; swapped user id; wrong token; expired; future; missing hash; arbitrary `user_id` field not trusted; no dup account; session token roundtrip/tamper/expiry; webhook secret; admin 403; user isolation (can't read/review others' card; own attempts).

## Placement
≥10 items; no correct answer leak; correct revealed post-finish; per-skill; not_assessed; **speaking is not part of the placement test** (it is practised separately and reported only as an indicative, low-confidence estimate with `source="learning"`); not official; not calibrated; confidence cap; overall weakest-link; boundary; scoring unit tests; saved; idempotent finish; reassess history.

## Video
answers withheld; provider built; watch progress monotonic; watch_condition; quiz submit; explanations; completion; idempotent quiz; recommended vocab; technical-not-attention note. (live playback Not run.)

## Reading
catalog; level; no answer leak; correct+explanation; percent; history; suggested vocab; TFNG.

## Writing
saved original; per-criterion 0–4; strengths/errors/corrected/recommendations/stronger; not official; offline label; **prompt-injection**; strict LLM JSON validate; clamp; eval-failure keeps work + message; retry; history; rewrite-compare; appeal; idempotent. 

## Speaking
capabilities probe (honest: `pronunciation_measurable=false`, `is_official_certification=false`); task catalog by level; session from `task_id`; unknown task → 404; **STT provider raises → honest `failed`, no score, HTTP 200** (not 500); **evaluator raises → honest `failed`, no score**; unsupported MIME → 415; **missing Content-Type → 415**; oversized file → 413; **idempotency key scoped per user** (same key, two learners, no 500); same key + same user → replay; pronunciation never scored; not official; history + session list are **user-scoped**; level derived from the learner profile (not hard-coded); indicative skill estimate written with low confidence; **voice file never written into the public media tree**; task/attempt isolation (another learner's session → 404).

## Enum / data integrity
DB stores enum **names**, the API uses enum **values**: a row written with either spelling loads; unknown values are still rejected; column DDL is unchanged (no data migration required).

## Migrations
`alembic upgrade head` → `downgrade base` → `upgrade head` must all succeed on a fresh database; **nothing** may be left behind after a full downgrade (no tables, and on PostgreSQL no standalone ENUM types — they do not disappear with their tables); the speaking idempotency constraint must be scoped to `(user_id, idempotency_key)` at head and restored to the original global constraint on downgrade. Covered by `backend/tests/test_migrations.py` (SQLite) and by the CI job against a real PostgreSQL 16.

## Vocab/SRS
add; dedupe; source; pause; daily new-word separate; due; grades; FSRS-style math; ease floor; again reset; hard; good; easy; learned-not-after-one; review event; idempotent replay; modes; stats. 

## Daily/XP
meaningful-only; no app-open count; XP idempotent; streak consecutive; achievement idempotent.

## Reminders
enqueue idempotent; send once + ledger; disabled cancels; blocked; retry backoff; 429 retry_after; cancel-on-change; pause; reschedule no-dup; **tz**: local→UTC, Tashkent, **DST**, weekday, quiet wrap, shift; dynamic recheck; anti-spam.

## Admin
role 403; create/publish; audit; secure upload (not full security test); export.

## Bot
commands set; miniapp button; no token in URL; webhook secret; i18n fallback; `/speak` prompt; Telegram voice message → transcription → honest feedback (no score when no STT provider).

Run: `cd backend && python -m pytest -p no:warnings`.

Current status: **146 passed, 0 failed**; ruff clean; mypy clean (46 files); frontend `tsc -b && vite build` OK; Alembic head `c8d4e1a6b902` (verified on SQLite **and** PostgreSQL 16). Live HTTP probes: 40/40 (general) + 14/14 (speaking success path). Browser-level Playwright and real-Telegram-client runs: **Not run**.
