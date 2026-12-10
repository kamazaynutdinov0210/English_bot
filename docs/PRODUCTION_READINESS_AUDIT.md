# Production Readiness Audit — Telegram English Practice Platform

**Audit date:** 2026-12-09
**Audited repository state:** `telegram_English_practise_bot` (backend + frontend + infra + docs)
**Audit type:** Independent repository audit (Phase 0 of the continuation plan)
**Auditor role:** Principal Software Architect / Senior Full-Stack / QA / DevSecOps review

> **Note on finding IDs.** This document uses `F-xx` for *readiness* findings. `docs/SECURITY_AUDIT.md` uses its own `F-xx` namespace for *security* findings (its F-09, for example, is about brute-force protection on auth — unrelated to this document's F-09, the Speaking module). Always cite the document name with the ID.

---

## 1. Audit scope

The audit covered:

- Backend modules (`backend/app/**`): API routes, bot handlers, services, models, security, worker, seed, CLI, config, i18n, time utils.
- Frontend (`frontend/src/**`): screens, components, API client, i18n, Telegram WebApp bridge, styles.
- Telegram bot layer (`backend/app/bot/**`): polling/webhook, handlers, keyboards, error handling.
- API layer (`backend/app/api/**`): routers, dependencies, error handling, rate limiting, health.
- Database (`backend/app/models.py`, `backend/alembic/versions/**`): models, constraints, relationships.
- Background worker (`backend/app/worker/**`): notification scheduler, queue states.
- Infrastructure: `docker-compose.yml`, `backend/Dockerfile`, `backend/docker-entrypoint.sh`, `frontend/Dockerfile`, `nginx.conf`.
- CI: `.github/**` (only agent-modernize runtime hooks detected; **no CI workflows**).
- Docs: all files under `docs/` plus `README.md`, `.env.example`.

## 2. Method and evidence

All findings below were derived from:

1. Fresh execution of the verification suite during this audit session (results in §3).
2. Static inspection of source, migrations, docs, configuration.
3. Repository searches for unfinished markers, fakes, mocks in production paths, secrets, TODOs.

## 3. Verification evidence

### 3.1 Phase 0 baseline (unchanged, kept for reference)

| Check | Command | Result |
|---|---|---|
| Backend tests | `python -m pytest -p no:warnings -q` | **89 passed** (11.29s) |
| Lint | `ruff check app tests` | **All checks passed** |
| Type check | `mypy app` | **Success: no issues in 41 source files** |
| Frontend build | `npm run build` (tsc -b && vite build) | **✓ built** (202.49 kB JS / 63.52 kB gzip) |
| DB migrations | `alembic upgrade head` | **OK** (head `81ac853c98c5`) |
| Docker compose | `docker compose config` | **valid** |
| App imports | `from app.main import app` + all services | **OK** |
| Unfinished markers | repo-wide search (TODO/FIXME/XXX/HACK/NotImplemented) | **none** in backend; only `pass` in trivial conditions |
| Fake/mock/stub scan (backend+frontend src) | repo-wide search | only `FakeSender` in tests + UI input placeholders (legit) |
| Security secret scan (hardcoded high-entropy secrets) | search for `KEY=...` patterns | no production secrets found; `.env.example` clean |

### 3.2 Current state (after the speaking hardening + CMS/profile/vocab work)

| Check | Command | Result |
|---|---|---|
| Backend tests | `python -m pytest -p no:warnings -q` | **146 passed** |
| Lint | `ruff check app tests` | **All checks passed** |
| Type check | `mypy app` | **Success: no issues found in 46 source files** |
| Frontend build | `npm run build` (tsc -b && vite build) | **✓ built** (51 modules transformed) |
| DB migrations (SQLite) | `alembic upgrade head` → `downgrade base` → `upgrade head` | **OK** (head `c8d4e1a6b902`) |
| DB migrations (PostgreSQL 16) | same cycle against a real Postgres 16 container | **OK** (head `c8d4e1a6b902`, no leftover tables or enum types) |

## 4. Findings

### 4.1 Severity P0 — Release blockers

| ID | Title | Severity | Status | Affected | Impact | Recommended action | Verification requirement |
|---|---|---|---|---|---|---|---|
| F-01 | Real Telegram runtime not verified (bot + Mini App + webhook + live video) | P0 (readiness) | **Open — external credential blocked** | `backend/app/bot/*`, `backend/app/main.py`, `frontend/src/components/VideoPlayer.tsx`, `docs/deployment.md`, `docs/video_setup.md` | Product cannot be demonstrated operational outside tests. Cannot claim production readiness. | Implement/run with real `BOT_TOKEN`, public HTTPS, `BOT_MODE=webhook`, `WEBHOOK_SECRET`; device-test Android/iOS/Desktop; verify video playback. | Owner provides bot token / tunnel; live run performed. |

### 4.2 Severity P1 — High functional / methodological risk

| ID | Title | Severity | Status | Affected | Impact | Recommended action | Verification requirement |
|---|---|---|---|---|---|---|---|
| F-02 | Writing evaluation quality not production-validated (offline fallback = basic check; LLM path unvalidated) | P1 | **Partially addressed in Phase 4** (LLM golden-set harness + fake-LLM pipeline tests added; real LLM provider quality validation pending expert review) | `backend/app/services/writing_eval.py`, `backend/.env.example`, `docs/` | Core feature degrades gracefully, but automated writing feedback quality unverified (rubric versioned, but no expert golden-set eval). | Configure LLM provider + run golden-set comparison; keep offline fallback clearly labeled; consider human review queue. | Expert-reviewed reference answers executed via LLM provider. |
| F-03 | Placement assessment lacks empirical calibration; confidence heuristic; Speaking not assessed | P1 (claims) | **Partially addressed in Phase 2** (calibrated scoring path `placement-scoring-v2` + honest confidence caps implemented; empirical pilot pending) | `backend/app/services/assessment.py`, `backend/app/seed/content/placement.json`, `docs/assessment_methodology.md` | Honest labeling exists (preliminary estimate, not official). Risk: over-claiming precision before pilot data. | Continue with pilot data collection + expert review; keep `placement-scoring-v2` gated on real stats. | Pilot data collection + expert review. |

### 4.3 Severity P2 — Medium hardening / operations gaps

| ID | Title | Severity | Status | Affected | Impact | Recommended action | Verification requirement |
|---|---|---|---|---|---|---|---|
| F-04 | No CI/CD pipeline present in repository | P2 | **Closed** (`.github/workflows/ci.yml`: ruff, mypy, pytest, Alembic up/down/up on PostgreSQL 16, frontend `tsc -b && vite build`, secret scan) | `.github/workflows/ci.yml` | No automated regression checks on push. | Added. | CI run on PR. |
| F-05 | Rate limiting is in-memory per process (not distributed) | P2 | **Open** (documented) | `backend/app/main.py`, `backend/app/security.py`, `docs/security.md` | Single-instance assumption; multi-instance deployments need Redis/shared store. | Document; move to shared store when scaling. | Multi-instance test (later phase). |
| F-06 | Video playback on real Telegram clients not verified; provider gaps | P2 | **Open** | `frontend/src/components/VideoPlayer.tsx`, `backend/app/services/video.py`, `docs/video_setup.md` | Feature implemented but not live-verified. | Verify on Android/iOS/Desktop; HLS via capable provider; YouTube owner settings. | Real device/browser tests. |

### 4.4 Severity P3 — Low / planned

| ID | Title | Severity | Status | Affected | Impact | Recommended action | Verification requirement |
|---|---|---|---|---|---|---|---|
| F-07 | Uzbek UI partial (fallback to en) | P3 | **Open** | `backend/app/i18n.py`, `frontend/src/i18n/*` | UX gap only. | Complete uz strings in Phase 2+. | i18n key coverage tests. |
| F-08 | FSRS not implemented (simplified SM-2 in use) | P3 | **Addressed in Phase 3** (FSRS-style scheduler shipped, SM-2 fallback; history preserved via ReviewEvent) | `backend/app/services/vocab_srs.py`, `backend/app/models.py` | Functional but simplified SRS. | Phase 3 of continuation plan (migration preserving history). | SRS regression tests. |
| F-09 | Speaking module absent | P3 | **Closed** (backend + Mini App screen + Telegram `/speak` voice ingestion shipped) | `backend/app/services/speaking*.py`, `backend/app/api/routes/speaking.py`, `backend/app/bot/main.py`, `frontend/src/screens/Speaking.tsx` | Next major feature. | — | 18 speaking tests (`test_speaking.py`, `test_speaking_hardening.py`). |

### 4.4.1 Speaking-specific findings (found and closed during the hardening pass)

| ID | Title | Severity | Status | Impact |
|---|---|---|---|---|
| F-10 | STT provider exceptions were unguarded → HTTP 500 and a lost attempt | P1 | **Closed** (provider errors degrade to an honest `failed` attempt; HTTP 200) | A provider outage could break the whole speaking flow. |
| F-11 | LLM evaluator exceptions were unguarded → HTTP 500 | P1 | **Closed** (same degradation path) | Same. |
| F-12 | Speaking was hard-coded to CEFR "A2" for every learner | P2 | **Closed** (the learner's diagnosed level is used) | Feedback was mis-targeted. |
| F-13 | `idempotency_key` was globally unique while the lookup was per-user → cross-user 500 | P1 | **Closed** (constraint scoped to `(user_id, idempotency_key)`, migration `c8d4e1a6b902`) | Two learners using the same key caused a 500. |
| F-14 | Missing `Content-Type` bypassed the audio MIME allow-list | P2 | **Closed** (415) | Arbitrary uploads could reach the STT provider. |
| F-15 | Voice recordings were written under the publicly served `/media` mount and survived account deletion | P1 | **Closed** (not stored by default; stored outside `/media` when retention is enabled; deleted on account deletion) | Personal data was publicly reachable. |
| F-16 | Speaking never fed the learner profile → "Speaking not assessed" forever | P2 | **Closed** (indicative `SkillLevelEstimate`, `source="learning"`, confidence ≤ 0.4) | The profile stayed incomplete after real practice. |
| F-17 | Enum columns were unreadable when written with the API's value instead of the DB's name → 500 | P1 | **Closed** (`TolerantEnum`: reads either spelling, identical DDL, unknown values still rejected) | A row written by psql/data-migration broke that user's login. |
| F-18 | The writing golden-set fixture had an arithmetic error (criteria mean 2.3 vs stored 2.2) | P2 | **Closed** (fixture corrected) | The consistency test failed. |
| F-19 | Alembic downgrades dropped tables but **not** the PostgreSQL ENUM types → `downgrade base` → `upgrade head` failed with `type "contentstatus" already exists` | P1 | **Closed** (both downgrades now `DROP TYPE IF EXISTS`; CI asserts no table and no enum type is left behind) | A rollback/restore or a CI migration cycle on PostgreSQL was broken. |

### 4.5 Positive security observations

- Server-side Telegram `initData` verification implemented (HMAC + TTL + replay knobs), session tokens, no bot token in frontend.
- User data isolation design (per-user lookups) and tests present (`test_account_deletion`, isolation tests).
- Secure media upload (MIME/size validation, no SSRF), private storage, audit logging.
- Secrets handled via `.env` / pydantic-settings; `.env.example` clean; no hardcoded prod credentials found.
- Graceful degradation paths for AI/provider failures; submission preserved before evaluation.

## 5. Conclusion

- The repository contains a substantial, coherent implementation of the MVP scope, with clean architecture boundaries (thin handlers → services; provider-agnostic video/SRS/eval abstractions).
- All locally runnable verification gates are green: tests, lint, types, build, migrations.
- No unfinished markers or fake production paths were found.
- Remaining P0 items are primarily **external-credential/runtime** dependent; P1 items are methodological/quality-validation gaps (LLM quality evaluation, placement calibration).

**Current readiness verdict:** Code-complete MVP with green local gates. **Not yet production-ready** from a release standpoint; requires the external verification items (F-01, F-02, F-06) plus a pilot.

---

## 6. Still open (honest list)

| ID | What is still missing | Why it cannot be closed here |
|---|---|---|
| F-01 | A real Telegram runtime check: real `BOT_TOKEN`, public HTTPS, webhook secret, Android/iOS/Desktop device pass, live video playback. | Requires the owner's real bot + a public domain + physical devices. |
| F-02 | Real-LLM golden-set evaluation for Writing (and for Speaking) against expert reference answers. | Requires a paid LLM endpoint + expert reviewers. |
| F-03 | Empirical placement calibration from pilot data. | Requires real learners and time. |
| F-05 | Distributed rate limiting for multi-instance deployments. | Not needed for the single-instance MVP; documented. |
| F-06 | Video playback verified on real Telegram clients. | Requires real devices. |
| F-07 | Complete Uzbek UI strings. | Translation work; falls back to English meanwhile. |
| — | A CMS-managed speaking-task catalog (the catalog is code-curated today). | Deliberate scope decision; the curated catalog is honest and documented. |
| — | Pronunciation scoring. | Requires a provider that emits phonetic features; the UI says "not measured" rather than guessing. |
