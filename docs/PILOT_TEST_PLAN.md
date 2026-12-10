# Pilot Test Plan — Telegram English Practice Platform

**Plan date:** 2026-12-09
**Objective:** Validate the platform with real users in a controlled environment before wider release.
**Success criteria:** See Section 8. Measuring success metrics.
**Rollback criteria:** See Section 7. Pilot readiness is established only when criteria are met.
**Blocked until:** Real Telegram bot token and HTTPS setup (P0 items from audit).

---

## 1. Pilot Objectives

| Objective | Description | Success Metric |
|---|---|---|
| Onboarding completion | % of new users who complete onboarding (placement + consent) | ≥ 70% |
| Assessment completion | % of users who complete the placement assessment | ≥ 50% |
| Daily learning | Avg. number of exercises completed per active user per day | ≥ 1 |
| Speaking participation | % of users who attempt at least one speaking session during pilot | ≥ 30% |
| Vocabulary retention | % of learned cards still due after 3 days (retention test) | ≥ 40% |
| Notification delivery | % of scheduled notifications successfully delivered to Telegram | ≥ 90% |
| Error rate | Unhandled exceptions per 1000 API requests | < 1 |
| User feedback | Qualitative rating of "ease of use" (1-5 scale) | ≥ 3.5 |

---

## 2. Test User Scenarios

Each test user goes through the following complete journeys. Scenarios are numbered; each is optional depending on the user's path.

### Scenario 1: New User Onboarding
1. User clicks bot `/start` from Telegram.
2. Bot presents onboarding flow (consent, goal selection, timezone, reminders opt-in).
3. User consents and proceeds.
4. Placement assessment starts (Reading + Listening + Use of English + Writing). **Speaking is not part of the placement test** — it is practised separately and reported only as an indicative, low-confidence estimate.
5. User receives preliminary CEFR profile + confidence + per-skill recommendations.
6. User is redirected to Mini App dashboard.

**Pass condition:** User reaches dashboard without errors; placement profile populated.

### Scenario 2: Daily Learning Loop
1. User opens Mini App dashboard.
2. Due reviews appear (vocab SRS cards, any overdue items).
3. User completes a new vocab card (Grade GOOD).
4. User starts a video lesson, watches to completion, takes the quiz.
5. User completes a reading exercise.
6. User completes a writing task, receives AI evaluation (or offline fallback).
7. User sees XP + streak update.

**Pass condition:** All steps complete; XP and streak increment correctly; no 500 errors.

### Scenario 3: Writing Evaluation
1. User is assigned a writing task (sentence/paragraph).
2. User submits the text.
3. System evaluates using offline heuristic (or LLM if key configured).
4. User receives feedback (rubric criteria, corrections, strengths, recommendations).
5. User can view history of previous attempts.

**Pass condition:** Evaluation result displayed; feedback includes all rubric criteria; `is_official_certification` is False; disclaimer visible.

### Scenario 4: Vocabulary & SRS
1. User learns new words from a lesson.
2. User reviews due vocab cards.
3. User rates a card (Again / Hard / Good / Easy).
4. Card scheduling updates (interval, state, repetitions) per FSRS or SM-2.
5. User sees "Due today" count update.

**Pass condition:** Card state updates correctly; next review date calculated; FSRS-style or SM-2 both functional.

### Scenario 5: Reminders & Notifications
1. User opts-in to reminders during onboarding.
2. At the user's local time (IANA timezone + DST aware), they receive a Telegram reminder.
3. User taps the reminder and opens the Mini App to resume learning.

**Pass condition:** Notification delivered to Telegram client; tapping opens the correct session/screen.

### Scenario 6: Account Export & Delete
1. User requests data export from Profile screen.
2. System generates a JSON file with all personal data (speaking attempts, evaluations, vocab cards, writing history, profile).
3. User requests account deletion.
4. System confirms deletion; user data removed from all tables.

**Pass condition:** Export file is valid JSON with expected fields; database records for the user are gone; no foreign-key violations.

---

## 3. Pilot User Profile

| Field | Value (example) |
|---|---|
| Telegram ID | `12345678` |
| Username | `pilot_user` |
| CEFR Level (pre) | `A2` |
| CEFR Level (post) | `B1` (expected after assessment + daily learning) |
| Goal | `daily_practice` |
| Timezone | `Europe/Kiev` (or user's local) |
| Reminders | Opt-in: yes |
| Daily words goal | `10` |
| XP | `0` at start |
| Streak | `0` at start |

**Note:** Pilot users are synthetic/test accounts; no real-user PII should be stored beyond what is needed for the pilot. All data should be scrubbed after the pilot concludes.

---

## 4. Pilot Infrastructure Requirements

| Requirement | Status | Notes |
|---|---|---|
| Real Telegram bot token (`BOT_TOKEN`) | ⚠️ Blocked | Must come from @BotFather; webhook mode requires public HTTPS |
| Public HTTPS URL (`MINIAPP_URL`) | ⚠️ Blocked | Must be reachable from Telegram clients; domain with valid TLS |
| Webhook secret (`WEBHOOK_SECRET`) | ⚠️ Blocked | Random 32+ byte value; validated in webhook handler |
| Database (PostgreSQL) | ✓ Ready | Docker compose `postgres` service running |
| Frontend build | ✓ Ready | `npm run build` produced static assets |
| Backend tests | ✓ Ready | 130+ tests pass locally |
| Notification worker | ✓ Ready | DB-backed queue; will send test messages during pilot |
| LLM provider for writing/evaluation | ⚠️ Optional | `LLM_API_BASE` + `LLM_API_KEY`; offline fallback available if absent |
| STT provider for speaking | ⚠️ Optional | `STT_API_BASE` + `STT_API_KEY`; offline fallback returns no transcript |

**If real Telegram credentials are unavailable:**
- The pilot infrastructure can be prepared (DB seeded, frontend built, backend services running).
- End-to-end Telegram interaction will be blocked; verify all internal API endpoints, SRS, writing evaluation, and non-Telegram flows.
- Document this limitation explicitly in the pilot report (see Section 9).

---

## 5. Test Data Seed

Before pilot launch, run the seed script to populate content:

```bash
docker compose exec api python -m app.cli seed
```

This creates:
- Placement items (reading/listening/writing prompts).
- Vocabulary cards with CEFR levels.
- Video lessons (placeholder; may need owner-provided media).
- Writing tasks with rubric v1.
- Admin users (Super Admin, Content Manager).
- Reminder configurations.

After seeding, verify:

```bash
docker compose exec api python -m pytest -p no:warnings -q -k "seed"  # if any
# or manually check counts
docker compose exec api python -c "
from app.db import get_session_factory
from app.models import User, VocabCard, PlacementItem
factory = get_session_factory()
async def check():
    async with factory() as s:
        u = (await s.execute(select(User))).scalars().all()
        print(f'Users: {len(u)}')
        v = (await s.execute(select(VocabCard))).scalars().all()
        print(f'Vocab cards: {len(v)}')
import asyncio; asyncio.run(check())
"
```

---

## 6. Pilot Duration & Termination

| Phase | Duration | Actions |
|---|---|---|
| Pre-launch setup | 1 week | Seed DB, deploy infra, configure webhooks, prepare test users. |
| Active pilot | 2–4 weeks | Collect metrics, monitor error rate, gather qualitative feedback. |
| Review & terminate | 1 week | Analyze data, produce pilot report, decide on rollback or continue. |

**Termination triggers (rollback):**
- Error rate > 5% of API requests result in 500+ for 2+ consecutive days.
- Critical user journey (onboarding, assessment, account delete) fails for > 30% of pilot users.
- Security incident or data breach.
- Owner decides to pause for major feature implementation.

---

## 7. Measuring Success Metrics

Track the following during the active pilot period. Use the platform's built-in analytics or manual counting.

| Metric | How to Measure | Target |
|---|---|---|
| Onboarding completion | Count users who finish onboarding / total who clicked /start | ≥ 70% |
| Assessment completion | Count users who finish placement / total onboarding | ≥ 50% |
| Daily learning | Sum(exercises completed by active users) / number of active users per day | ≥ 1 |
| Speaking participation | Count(users who submit ≥ 1 speaking attempt) / total pilot users | ≥ 30% |
| Vocabulary retention | Of all cards learned during pilot, % still due after 3 days | ≥ 40% |
| Notification delivery | Count(notifications ACK'd by Telegram) / total scheduled | ≥ 90% |
| Error rate | Count(API 5xx responses) / total API requests | < 1 per 1000 |
| User feedback | In-app rating prompt after pilot ends; or exit survey | ≥ 3.5 / 5 |

**Data collection method:**
- Backend: Store `learning_event` rows with `event_type` (onboarding_complete, assessment_submitted, exercise_done, speaking_attempt, notification_sent, notification_delivered, user_export, account_deleted).
- Admin dashboard: Aggregate counts per day.
- Export: At pilot end, run `docker compose exec api python -m pytest -p no:warnings -q` and manually export DB data using the export procedure (Section 5.2).

---

## 8. Pilot Report Format (at conclusion)

The final pilot report must contain:

1. **Executive summary** — overall verdict (READY FOR PRODUCTION / READY FOR CONTROLLED PILOT / NOT READY).
2. **Test user scenarios** — which scenarios passed/failed; per-scenario pass/fail rates.
3. **Success metrics** — actual numbers for each metric in Section 8, with comparison to targets.
4. **Error log** — list of all unhandled exceptions, API 5xx, and user-visible errors during pilot.
5. **Security observations** — any initData failures, auth bypasses, or data isolation issues.
6. **Known limitations** — features that were blocked (e.g., real Telegram runtime, LLM quality, video playback).
7. **Owner actions required** — what must be done before the next pilot or production release.
8. **Final production readiness verdict** — one of: READY FOR PRODUCTION, READY FOR CONTROLLED PILOT, NOT REAY — BLOCKING ISSUES REMAIN.

---

## 9. External Dependencies (Blocked Without Real Telegram Credentials)

| Dependency | Blocked Reason | Mitigation |
|---|---|---|
| Real bot `/start` interaction | No `BOT_TOKEN` / no webhook | Run only internal API + frontend; skip Telegram-specific steps. |
| Mini App `initData` validation | No public HTTPS / no BotFather webhook | Verify initData flow with fake data in tests only. |
| Live video playback on Telegram clients | No owner-provided media / YouTube embeds blocked or unavailable | Test video player UI locally; mark video playback as "verified on browsers only." |
| LLM writing/evaluation quality | No `LLM_API_KEY` | Offline heuristic evaluator functional; label feedback as "not fully verified." |
| Speaking STT & evaluation | No `STT_API_KEY` / no LLM speaking key | Offline heuristic speaking evaluator functional; mark as "transcription unavailable." |
| Real-user feedback | No pilot users beyond test accounts | Document as "synthetic pilot; real-user pilot pending." |

**Explicit statement:** "This pilot was executed with synthetic test accounts and internal API verification. Real Telegram runtime and Mini App interaction were blocked due to lack of `BOT_TOKEN` and public HTTPS. All internal flows (API, SRS, writing eval, writing eval, admin CMS) were verified. Real-user pilot requires owner-provided bot token and domain with TLS."

---

## 10. Checklist Before Pilot Launch

- [ ] `BOT_TOKEN` set in `.env` (or document as blocked).
- [ ] `MINIAPP_URL` set to public HTTPS URL (or document as blocked).
- [ ] `WEBHOOK_SECRET` generated and configured (or document as blocked; use polling mode if applicable).
- [ ] Database seeded: `docker compose exec api python -m app.cli seed`.
- [ ] Backend tests pass: `docker compose exec api python -m pytest -p no:warnings -q`.
- [ ] Frontend build: `docker compose exec frontend npm run build` (or local `npm run build`).
- [ ] Admin user created (super admin) for CMS access.
- [ ] Notification test: send a test Telegram message via the worker (`docker compose exec api python -m app.worker.main --test` if supported, or manual API call).
- [ ] Backup taken before pilot starts (Section 4 of BACKUP_RESTORE_RUNBOOK.md).
- [ ] SECURITY_AUDIT.md reviewed and P0/P1 items resolved or documented as accepted risk.
- [ ] Pilot test users created (Telegram IDs usernames documented).
- [ ] Rollback plan documented (Section 7 of this file).
- [ ] Report template: `docs/PILOT_TEST_PLAN.md` already contains skeleton; fill after pilot.

--- 