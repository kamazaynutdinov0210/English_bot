# Implementation Report — Speaking Module (Phase 1 of continuation plan)

**Report date:** 2026-12-09
**Owner of the plan:** Telegram English Practice Platform master prompt
**Phase executed:** Phase 1 — Speaking module

## 1. Objective

Build a complete English-speaking practice experience:

- start a speaking session;
- receive speaking questions;
- record and submit Telegram voice messages;
- receive structured feedback;
- review previous attempts;
- track speaking progress;
- practice according to level;
- provider-agnostic STT architecture;
- offline/fallback handling;
- idempotent submissions;
- strict rubric-based evaluation.

## 2. What was implemented in this phase

### Backend

- **Models** (`backend/app/models.py`):
  - `SpeakingStatus` enum (in_progress / completed / failed);
  - `SpeakingSession` (user, context_type, source_id, question, status, timestamps);
  - `SpeakingAttempt` (session, user, voice file metadata, transcript, evaluation_status, idempotency_key);
  - `SpeakingEvaluation` (attempt, provider, model, rubric version, scores, strengths/errors/recommendations/follow-ups, honesty flags).
- **Migration** (`backend/alembic/versions/b3f2a9c1d4e7_add_speaking.py`): `81ac853c98c5 -> b3f2a9c1d4e7` (add speaking module).
- **STT** (`backend/app/services/speech.py`):
  - `SpeechToTextProvider` protocol;
  - `WhisperSTTProvider` (OpenAI-compatible `/audio/transcriptions`);
  - `UnavailableSTTProvider` (honest fallback, no fabricated text);
  - `get_stt_provider()` factory; settings `STT_*`.
- **Evaluation** (`backend/app/services/speaking_eval.py`):
  - rubric `speaking-rubric-v1`, prompt version `speaking-eval-prompt-v1`;
  - dims: task_completion, fluency, coherence, grammar, vocabulary, pronunciation;
  - `OfflineHeuristicSpeakingEvaluator` (honest heuristics, pronunciation unmeasured on text-only transcript);
  - `LLMSpeakingEvaluator` (OpenAI-compatible structured JSON, strict validation, repair retry);
  - `validate_speaking_output()` strict server-side validation.
- **Orchestration** (`backend/app/services/speaking.py`): start session, submit attempt (save -> STT -> evaluate -> persist -> feedback), idempotency via `idempotency_key`.
- **API** (`backend/app/api/routes/speaking.py`): `POST /api/speaking/sessions`, `GET /api/speaking/sessions/{session_id}`, `POST /api/speaking/sessions/{session_id}/attempts` (multipart `audio`).

### Configuration

- New settings: `SPEAKING_RUBRIC_VERSION`, `SPEAKING_PROMPT_VERSION`, `SPEAKING_EVAL_PROVIDER`, `STT_PROVIDER`, `STT_API_BASE`, `STT_API_KEY`, `STT_MODEL`, `STT_TIMEOUT_SECONDS`, `STT_MAX_BYTES`. Documented in `.env.example`.

### Tests

- `backend/tests/test_speaking.py` (new, 6 tests):
  - unavailable STT -> attempt failed, no evaluation, honest message;
  - fake STT + heuristic eval -> succeeded; scores incl. pronunciation=None; idempotent replay;
  - session isolation (404 for unknown session);
  - unavailable provider unit;
  - heuristic honesty;
  - strict validation (ok / missing keys / clamping).

## 3. Verification results (Phase 1, re-run)

> Historical snapshot as of the end of Phase 1. The **current** gate results are in §3.1 below.

| Check | Result |
|---|---|
| Backend tests (full suite) | **115 passed** (includes 6 new speaking tests) |
| Ruff | **All checks passed** |
| Mypy | **Success: no issues in 45 source files** |
| FastAPI app import / routes | **OK** |
| Alembic migration `b3f2a9c1d4e7` | **Applied** (`81ac853c98c5 -> b3f2a9c1d4e7`) |
| Frontend build | not affected (no frontend changes in this phase) |

## 3.1 Follow-up hardening pass (later, same day)

An independent review of this phase found real defects. All of them are now closed — see `docs/PRODUCTION_READINESS_AUDIT.md` §4.4.1 (F-10 … F-18).

| Was | Now |
|---|---|
| STT provider exceptions escaped → **HTTP 500**, attempt lost | Provider errors degrade to an honest `failed` attempt (HTTP 200, `evaluation: null`) |
| LLM evaluator exceptions escaped → **HTTP 500** | Same degradation path |
| CEFR level hard-coded to `"A2"` for every learner | The learner's actual diagnosed level is used |
| `SPEAKING_EVAL_PROVIDER` was an unconstrained `str` | `Literal["offline", "llm"]` |
| Evaluator used `stt_timeout_seconds` / a hard-coded `4000` | Uses `llm_timeout_seconds` / `llm_max_input_chars` |
| `raw_response_json` was always `{}` | The provider payload is stored, sanitized of anything key/token/secret-like |
| Missing `Content-Type` bypassed the audio MIME allow-list | → **415** |
| `idempotency_key` was globally unique while the lookup was per-user → cross-user **500** | Uniqueness scoped to `(user_id, idempotency_key)` — migration `c8d4e1a6b902` |
| Voice files were written under the publicly served `/media` mount and survived account deletion | Not stored by default; stored outside `/media` when retention is enabled; deleted on account deletion |
| No frontend, no route, no i18n — the module was unreachable | `frontend/src/screens/Speaking.tsx`, route `speaking`, entry point on Today, en+ru strings, multipart-capable API client (`apiUpload`) |
| No task catalog — the prompt was the literal `"Speak freely."` | `backend/app/services/speaking_tasks.py` (9 curated, level-aware prompts) + `GET /speaking/tasks` |
| No capability probe | `GET /speaking/capabilities` — the UI states up-front what is and is not possible |
| No history endpoints | `GET /speaking/history`, `GET /speaking/sessions`, `GET /speaking/attempts/{id}` |
| Speaking never fed the learner profile → "not assessed" forever | An **indicative** `SkillLevelEstimate` (`source="learning"`, confidence ≤ 0.4) is written |
| No Telegram voice ingestion | Bot command `/speak` + a `F.voice` handler that runs the same STT → evaluation pipeline |

Current gates after the hardening pass: **146 backend tests passed** (18 of them speaking), ruff clean, mypy clean (46 files), frontend `tsc -b && vite build` OK, Alembic head `c8d4e1a6b902` (verified on SQLite **and** PostgreSQL 16).

## 4. Honest limitations after Phase 1

- LLM speaking evaluation requires `SPEAKING_EVAL_PROVIDER=llm` + `STT_PROVIDER=whisper` + LLM/STT keys; offline default.
- Pronunciation is honestly unmeasured with text-only transcription.
- Speaking-level assessment not yet calibrated (linked to Phase 2 methodology work). The speaking estimate is explicitly *indicative*, not a placement result.
- The speaking task catalog is code-curated; a CMS-managed catalog is future work.

## 5. Conclusion

Speaking module (backend + Mini App + Telegram voice) implemented, tested, migrated, documented, and linted. No fake evaluations; honest fallbacks; idempotent attempts; strict rubric.

**Next:** Phase 2 — Placement assessment calibration.
