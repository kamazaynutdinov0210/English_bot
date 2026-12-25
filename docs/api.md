# API (FastAPI, `/api`, OpenAPI at `/docs`)

Auth: `POST /api/auth/telegram`. Bearer session. 422 validation, 401, 403, 404, 409, 413, 415, 429. Admin `/api/admin/*` role-checked.

## auth/me
- `POST /auth/telegram`, `POST /auth/consent`
- `GET/PATCH/DELETE /me`, `GET /me/export`
- `GET/PUT /me/reminders`, `POST /me/reminders/pause?hours=`, `POST /me/reminders/resume`, `GET /me/reminders/upcoming`
- `PATCH /me {interface_language,learning_goal,target_level,timezone,daily_new_words_goal,daily_goal_target,pause_new_words,onboarding_completed}`
- `GET /me` also returns `created_at`, `last_active_at`, `account_status`, `longest_streak` (profile screen).

## assessment
`GET /assessment/current`, `POST /assessment/attempts`, `POST /assessment/attempts/{id}/answers`, `POST /assessment/attempts/{id}/finish`, `GET /assessment/attempts/{id}`, `GET /assessment/history`. Correct answers withheld pre-finish; result honest flags.

## lessons
`GET /courses`, `GET /courses/{id}/lessons`, `GET /lessons/{id}`, `POST /lessons/{id}/start`, `POST /lessons/{id}/progress`, `POST /lessons/{id}/quiz`. Quiz answers withheld pre-submit; idempotency_key.

## reading
`GET /reading` (filters cefr/topic/type/status/length), `GET /reading/{id}`, `POST /reading/{id}/submit`, `GET /reading/history/me`.

## writing
`GET /writing/tasks`, `GET /writing/tasks/{id}`, `POST /writing/submissions`, `GET /writing/submissions/{id}`, `GET /writing/history`, `POST /writing/submissions/{id}/appeal`. Submission saved before eval; `evaluation_status`; original preserved; idempotency_key.

## vocab
`GET /vocab/catalog`, `GET /vocab/cards`, `POST /vocab/cards`, `GET /vocab/due`, `POST /vocab/cards/{id}/review`, `GET /vocab/daily-goal`, `GET /vocab/stats`. idempotency_key on review. grades again/hard/good/easy; modes.

## progress
`GET /progress/today`, `GET /progress/summary`, `GET /progress/daily-history`, `GET /progress/xp-history?days=` (XP per local day), `GET /progress/achievements`, `GET /progress/next-week`.

## assistant
- `GET /assistant/capabilities` — `{available}`; false unless `ASSISTANT_PROVIDER=llm` and `LLM_*` are set.
- `POST /assistant/chat {messages:[{role,content}], context?:{kind,title,text}}` → `{reply}`. Nothing is stored server-side; only the level estimate and interface language describe the learner to the provider. 503 not configured, 429 hourly limit, 502 provider failure.

## admin (`/admin`)
courses/lessons/video/questions/reading/writing-tasks/vocabulary/assessment-items CRUD; publish/unpublish; order; `PUT lessons/{id}/video`; media upload `POST /admin/media/upload` + list; problem-question; `GET assessment-items/problem-report`; writing-appeals list/resolve; users + roles (super); `GET stats/overview`; `GET audit`; `GET export/vocabulary`.

### List endpoints used by the CMS UI
- `GET /admin/courses`, `GET /admin/lessons[?course_id=]`
- `GET /admin/lessons/{id}` — lesson detail for the editor: `video` block + `questions[]`
- `GET /admin/reading` — list with `questions_count`; `GET /admin/reading/{id}` — detail with `text` + `questions[]`
- `GET /admin/writing-tasks` — list with task type and length guidance
- `GET /admin/vocabulary?limit=&offset=` — `{items, total, limit, offset}` (paged)
- `GET /admin/media/list[?kind=]`

### Write endpoints used by the CMS UI
- `POST /admin/courses`, `PATCH /admin/courses/{id}`, `POST /admin/courses/{id}/publish?publish=`
- `POST /admin/lessons`, `PATCH /admin/lessons/{id}`, `POST /admin/lessons/{id}/publish?publish=`
- `PUT /admin/lessons/{id}/video`, `POST /admin/lessons/{id}/questions`
- `POST /admin/reading`, `POST /admin/reading/{id}/questions`, `POST /admin/reading/{id}/publish?publish=`
- `POST /admin/writing-tasks`, `POST /admin/writing-tasks/{id}/publish?publish=`
- `POST /admin/vocabulary`, `POST /admin/import/vocabulary` (JSON), `POST /admin/import/vocabulary.csv` (multipart)
- `GET /admin/export/vocabulary`, `GET /admin/export/vocabulary.csv`
- `POST /admin/writing-appeals/{id}/resolve`, `POST /admin/users/{id}/role`, `GET /admin/audit`

Role boundaries: `CONTENT_MANAGER`/`TEACHER_REVIEWER` = content; `TEACHER_REVIEWER` = appeals; `SUPER_ADMIN` = users/roles + audit. Every mutating call is audit-logged.

## media
`GET /media/*`, `GET /seed-assets/*`. Admin upload only; no SSRF.

## speaking
Provider-agnostic STT + evaluation (speaking-rubric-v1). **Honesty contract:** a voice attempt can always be recorded and saved; feedback requires a configured speech-to-text provider. Without one the attempt is `failed` and **no score is returned** — never a fabricated one. Pronunciation is always *not measured* (a text transcript carries no phonetic signals). `is_official_certification` is always `false`.

- `GET /speaking/capabilities` — honest server probe: `stt_available`, `stt_provider`, `eval_provider`, `pronunciation_measurable` (always `false`), `audio_max_bytes`, `allowed_mimes`, `audio_retained`, `is_official_certification`.
- `GET /speaking/tasks[?level=]` — curated, level-aware practice prompts (A1–B2). Without `level`, the learner's diagnosed level is used.
- `POST /speaking/sessions` — start session `{context_type, source_id, question, task_id}`. `task_id` fills in the prompt from the catalog; an unknown `task_id` → 404.
- `GET /speaking/sessions` — own sessions (newest first).
- `GET /speaking/sessions/{session_id}` — session + attempts (user-scoped).
- `POST /speaking/sessions/{session_id}/attempts` — submit voice (multipart `audio`) + optional `idempotency_key`. Flow: save -> STT -> evaluate -> persist -> feedback. Missing/unsupported `Content-Type` → **415**; oversized file → **413**. Without transcript: attempt `failed`, honest message, retry allowed. The idempotency key is scoped **per user** (two learners may use the same key).
- `GET /speaking/history[?limit=]` — own attempts with the evaluation (or an honest "no feedback" marker).
- `GET /speaking/attempts/{attempt_id}` — one own attempt with its evaluation.

Assessment dims: task_completion, fluency, coherence, grammar, vocabulary, pronunciation (text-only -> unmeasured). A successful attempt also writes an **indicative** `SkillLevelEstimate` (`source="learning"`, confidence ≤ 0.4) so speaking stops reading `not_assessed`; it never changes the placement result and is not a certification.

Voice recordings are personal data: by default they are **not written to disk** (transcribed in memory, then discarded). With `SPEAKING_STORE_AUDIO=true` they are stored outside the publicly served `/media` tree and removed on account deletion.

## health
`GET /health`, `GET /health/ready`. 






