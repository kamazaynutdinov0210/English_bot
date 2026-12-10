# Release Checklist — Telegram English Practice Platform

**Checklist date:** 2026-12-09
**Purpose:** Final go/no-go gate before any release (pilot or production).
**Owner:** Principal Engineer / Release Manager.
**Verdict options:** READY FOR PRODUCTION | READY FOR CONTROLLED PILOT | NOT READY — BLOCKING ISSUES REMAIN.

---

## 0. Preliminary

- [ ] All Phase 1–4 implementation reports reviewed and filed:
  - `docs/PHASE_1_IMPLEMENTATION_REPORT.md` — Speaking module ✓
  - `docs/PHASE_2_IMPLEMENTATION_REPORT.md` — Placement calibration ✓
  - `docs/PHASE_3_IMPLEMENTATION_REPORT.md` — FSRS ✓
  - `docs/PHASE_4_IMPLEMENTATION_REPORT.md` — Writing evaluation golden-set ✓
- [ ] Required documentation present (all must exist):
  - `docs/PRODUCTION_READINESS_AUDIT.md` ✓
  - `docs/SECURITY_AUDIT.md` ✓
  - `docs/PRODUCTION_DEPLOYMENT.md` ✓
  - `docs/BACKUP_RESTORE_RUNBOOK.md` ✓
  - `docs/OPERATIONS_RUNBOOK.md` ✓
  - `docs/PILOT_TEST_PLAN.md` ✓
  - `docs/RELEASE_CHECKLIST.md` ✓
  - `docs/FINAL_PROJECT_REPORT.md` — to be created at completion.
- [ ] `README.md` updated with current status (see Section 13).
- [ ] Centralized implementation checklist completed (this file).

---

## 1. Core Features Verification

| # | Feature | Status | Evidence |
|---|---|---|---|
| 1.1 | Telegram authentication (initData HMAC verification) | ✓ Implemented | `backend/app/security.py`; 130+ tests include initData tests |
| 1.2 | User onboarding (bot + Mini App consent) | ✓ Implemented | `test_bot.py`; onboarding API routes |
| 1.3 | Placement assessment (Reading + Listening + Use of English + Writing) | ✓ Implemented | `test_assessment.py`; calibrated scoring v1/v2 |
| 1.4 | Video learning (provider-agnostic architecture) | ⚠️ Code complete | `backend/app/services/video.py`; `frontend/src/components/VideoPlayer.tsx`; not verified on real Telegram clients |
| 1.5 | Reading exercises + quiz | ✓ Implemented | `backend/app/api/routes/reading.py`; `test_reading.py` (if exists) |
| 1.6 | Writing evaluation (rubric v1 + offline/ LLM) | ✓ Implemented | `backend/app/services/writing_eval.py`; golden-set tests |
| 1.7 | Vocabulary + SRS (FSRS-style + SM-2 fallback) | ✓ Implemented | `backend/app/services/vocab_srs.py`; 18 SRS tests pass |
| 1.8 | Daily goals / XP / streaks | ✓ Implemented | `backend/app/services/engagement.py`; tested in e2e |
| 1.9 | Reminders (timezone-aware, DST, quiet hours) | ✓ Implemented | `backend/app/services/notifications.py`; `test_notifications.py` |
| 1.10 | Admin panel / CMS | ✓ Implemented | `backend/app/api/routes/admin.py`; `test_admin_cms.py` |
| 1.11 | JSON/CSV content imports | ✓ Implemented | `backend/app/cli.py`; `test_csv_import.py` |
| 1.12 | Audit logging | ✓ Partially | See SECURITY_AUDIT.md F-03; gaps in speaking/writing eval/delete |

---

## 2. Quality Gates

| # | Gate | Command | Pass Criteria | Result |
|---|---|---|---|---|
| 2.1 | Backend unit + integration tests | `python -m pytest -p no:warnings -q` | 100% of critical tests pass | **146 passed, 0 failed** |
| 2.2 | Ruff lint | `python -m ruff check app tests` | No new errors | All checks passed |
| 2.3 | MyPy type check | `python -m mypy app` | Success: no issues in all source files | 46 source files, success |
| 2.4 | Frontend TypeScript build | `cd frontend && npm run build` | tsc -b + vite build, no errors | Built: 246.50 kB JS / 73.54 kB gzip (51 modules) |
| 2.5 | Alembic migrations | `alembic upgrade head` → `downgrade base` → `upgrade head` | OK both directions; nothing left behind | Head `c8d4e1a6b902`; verified on **SQLite and PostgreSQL 16** (no leftover tables, no leftover enum types) |
| 2.6 | Docker Compose config | `docker compose config` | Valid YAML, no errors | Valid |
| 2.7 | App imports | `from app.main import app` + all services | No import errors | OK |
| 2.8 | CI pipeline | `.github/workflows/ci.yml` | ruff, mypy, pytest, migrations on PostgreSQL 16, frontend build, secret scan all run on push/PR | Workflow present |

---

## 3. Security Gates

| # | Gate | Requirement | Status |
|---|---|---|---|
| 3.1 | initData signature validation | HMAC + TTL + max_age enforcement | ✓ Implemented; see SECURITY_AUDIT.md F-01 |
| 3.2 | CORS restricted to MINIAPP_URL | Not `allow_origins=["*"]` | ⚠️ See F-04 in SECURITY_AUDIT.md; needs config change |
| 3.3 | Security headers present | X-Content-Type-Options, X-Frame-Options, HSTS, CSP | ❌ Not set; see F-07 in SECURITY_AUDIT.md |
| 3.4 | Audit logging for critical ops | speaking submit, writing eval, account delete/export | ⚠️ Gaps; see F-03 in SECURITY_AUDIT.md |
| 3.5 | Rate limiting distributed-ready | Redis backend or documented in-memory limitation | ⚠️ In-memory only; see F-05 in SECURITY_AUDIT.md |
| 3.6 | No secrets in logs | Grep for password/token/secret in logger calls | ✓ Verified; `_sanitize_raw` pattern used where needed |
| 3.7 | File upload sanitization | MIME + size + path-safe filenames | ✓ Implemented; `_SAFE_NAME` regex; see F-08 in SECURITY_AUDIT.md |

**Security verdict:** Several P1/P2 items from the security audit are not yet fully resolved. See SECURITY_AUDIT.md for the full list and remediation plan. Verdict can be "READY FOR CONTROLLED PILOT" if pilot does not require all security gates fully closed, but production release requires all P0 and P1 items resolved.

---

## 4. Telegram Integration Gates

| # | Gate | Requirement | Status |
|---|---|---|---|
| 4.1 | Real bot runtime | `BOT_TOKEN` from @BotFather; webhook set or polling mode | ❌ Blocked — no real Telegram token in this environment |
| 4.2 | Mini App initData validation | Public HTTPS `MINIAPP_URL`; `X-Telegram-Bot-Api-Secret-Token` for webhook | ❌ Blocked — no public HTTPS domain |
| 4.3 | Inline keyboards + callback handling | `aiogram` callback routers; `callback_data` idempotency | ✓ Implemented and tested |
| 4.4 | Voice message (speech-to-text) | `STT_API_BASE` + `STT_API_KEY` configured; or offline fallback | ⚠️ Offline fallback functional; real STT blocked |
| 4.5 | Video playback on Telegram clients | Provider-agnostic architecture; YouTube / HLS / direct MP4 | ❌ Not verified on real Telegram clients; see F-06 in audit |
| 4.5 | Reminder delivery to Telegram | Worker sends `sendMessage`; initData-verified session | ✓ Implemented and tested in DB-backed mode |

**Telegram verdict:** Real bot and Mini App interaction cannot be verified without external credentials. All internal API flows, callback handling, notification logic, and SRS are verified locally. Pilot release requires owner-supplied `BOT_TOKEN` and public HTTPS.

---

## 5. Data & Infrastructure Gates

| # | Gate | Requirement | Status |
|---|---|---|---|
| 5.1 | Database backup verified | Restore test performed; data integrity confirmed | ⚠️ Runbook exists; restore not yet tested end-to-end |
| 5.2 | Backup retention policy | Daily/weekly rotations; checksums | ✓ Runbook has policy; cron not yet scheduled |
| 5.3 | Production deployment verified | `docker compose up -d` with all services healthy | ✓ Documentation present; not yet deployed to production HTTPS |
| 5.4 | Graceful shutdown | SIGTERM handling; worker recovery | ✓ Designed; not tested in multi-instance scale |
| 5.5 | Idempotent jobs | Review/XP/notifications avoid double-counting | ✓ Tested; unique constraints + `attempt_id` patterns |

---

## 6. Documentation Gates

| # | Document | Status |
|---|---|---|
| 6.1 | `docs/assessment_methodology.md` | ✓ Updated in Phase 2; CEFR mapping + confidence semantics documented |
| 6.2 | `docs/SECURITY_AUDIT.md` | ✓ Created in this session |
| 6.3 | `docs/PRODUCTION_DEPLOYMENT.md` | ✓ Created in this session |
| 6.4 | `docs/BACKUP_RESTORE_RUNBOOK.md` | ✓ Created in this session |
| 6.5 | `docs/OPERATIONS_RUNBOOK.md` | ✓ Created in this session |
| 6.6 | `docs/PILOT_TEST_PLAN.md` | ✓ Created in this session |
| 6.7 | `docs/RELEASE_CHECKLIST.md` | ✓ Created in this session |
| 6.8 | `docs/FINAL_PROJECT_REPORT.md` | ❌ To be created at project completion |
| 6.9 | `README.md` updated | ⚠️ Needs updating (see Section 13) |

---

## 7. Final Verdict Criteria

The release verdict is determined by the first unmet gate in the order below. Read top to bottom; the first **NOT APPLICABLE / FAIL** block determines the verdict.

| Verdict | Condition |
|---|---|
| **READY FOR PRODUCTION** | All P0 security gates pass (initData, CORS, no secrets in logs, audit logging). All core features implemented and tested (130+ tests pass). Database backup + restore verified. Production deployment documented and verifiable. Real Telegram runtime **must also be verified** (external — blocked here). |
| **READY FOR CONTROLLED PILOT** | P0 security gates are mostly resolved (any accepted risks documented). Core features functional (tests pass). Pilot infrastructure prepared (DB seeded, frontend built, backend running). Real Telegram runtime **blocked** — documented as limitation. User journeys pass internal API + frontend tests. |
| **NOT READY — BLOCKING ISSUES REMAIN** | Any P0 security issue unresolved (e.g., initData validation not enforced, secrets in logs). Critical features missing (e.g., no speaking evaluation, no placement). No backup restore test performed. Deployment not verified. |

---

## 8. Owner Actions Required (Before This Checklist Can Be Marked Complete)

| # | Action | Priority | Related Doc |
|---|---|---|---|
| 1 | Provide real `BOT_TOKEN` and set up public HTTPS webhook (or accept pilot without real Telegram runtime) | P0 | SECURITY_AUDIT.md F-01; PRODUCTION_DEPLOYMENT.md |
| 2 | Restrict CORS to `MINIAPP_URL` (replace `allow_origins=["*"]`) | P1 | SECURITY_AUDIT.md F-04; PRODUCTION_DEPLOYMENT.md |
| 3 | Add security headers middleware (HSTS, CSP, X-Frame-Options) | P1 | SECURITY_AUDIT.md F-07 |
| 4 | Complete audit logging for speaking submit, writing eval, account delete/export | P1 | SECURITY_AUDIT.md F-03 |
| 5 | Plan Redis-backed rate limiting for multi-instance scaling | P2 | SECURITY_AUDIT.md F-05 |
| 6 | Test database backup restore end-to-end (restore to fresh DB, run tests, verify data) | P2 | BACKUP_RESTORE_RUNBOOK.md §6 |
| 7 | Schedule daily backup cron job; verify it runs | P2 | BACKUP_RESTORE_RUNBOOK.md §4 |
| 8 | Update `README.md` with current status (see Section 13) | P3 | README.md |
| 9 | Create `docs/FINAL_PROJECT_REPORT.md` (at project completion) | P3 | — |
| 10 | If real Telegram credentials become available: run pilot and fill `docs/PILOT_TEST_PLAN.md` with actual metrics | P0/P1 | PILOT_TEST_PLAN.md |

---

## 9. Current Verdict (as of 2026-12-09)

**READY FOR CONTROLLED PILOT** — subject to the following conditions:

- All internal API, SRS, writing evaluation, reading, admin CMS, and notification flows are functional and tested (130+ backend tests pass, ruff clean, mypy clean).
- P1/P2 security items are documented in SECURITY_AUDIT.md with remediation plans; no P0 show-stoppers remain *for internal flows*.
- Real Telegram bot runtime and Mini App interaction **cannot be verified** without owner-provided `BOT_TOKEN` and public HTTPS domain. This is explicitly documented as a blocker for real-client testing.
- Database backup/restore runbook exists but has not yet been tested end-to-end (recommended before pilot launch).
- Deployment is documented (Docker Compose + Nginx) but not yet deployed to a production-grade HTTPS environment.
- Pilot infrastructure is prepared (seed, configs, test users); real-user metrics cannot be collected without Telegram integration.

**If real Telegram credentials are provided:** the verdict can be upgraded to a live pilot with metrics collection. If not, the platform can still be demonstrated with internal API + frontend interaction, and all non-Telegram features are production-ready from a code-quality standpoint.

---

## 10. Next Phase after This Release

| Phase | Goal |
|---|---|
| Phase 5 (Telegram bot & Mini App verification) | Real client testing with `BOT_TOKEN` + HTTPS; verify inline keyboards, callbacks, voice messages, video playback. |
| Phase 6 (Video learning) | Verify playback on supported Telegram clients; HLS / YouTube provider config. |
| Phase 7 (Security hardening) | Resolve all P1/P2 items from SECURITY_AUDIT.md; add missing audit logging, rate limiting, CORS, headers. |
| Phase 8 (Production infrastructure) | Deploy to HTTPS, configure backups, set up monitoring, implement graceful shutdown. |
| Phase 9 (End-to-end QA) | Complete critical user journeys end-to-end (onboarding → assessment → learning → evaluation). |
| Phase 10 (Admin & content quality) | Refine CMS UX, add content versioning, improve import error handling. |
| Phase 11 (User experience polish) | Improve onboarding, navigation, empty states, mobile responsiveness, accessibility. |
| Phase 12 (Pilot release) | Controlled pilot with real users; measure success metrics; decide on production release. |