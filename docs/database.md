# Database

PostgreSQL target (SQLite for dev/tests). Naive **UTC** timestamps; user-local dates via IANA tz. JSON for provider payloads. **Unique constraints** for idempotency.

## ER diagram

```mermaid
erDiagram
  USERS ||--o{ USER_SETTINGS : has
  USERS ||--o{ LEARNER_PROFILES : has
  USERS ||--o{ SKILL_LEVEL_ESTIMATES : has
  USERS ||--o{ ASSESSMENT_ATTEMPTS : has
  ASSESSMENTS ||--o{ ASSESSMENT_ITEMS : has
  ASSESSMENT_ATTEMPTS ||--o{ ASSESSMENT_ANSWERS : has
  COURSES ||--o{ LESSONS : has
  LESSONS ||--o{ VIDEO_ASSETS : has
  LESSONS ||--o{ VIDEO_PROGRESS : has
  LESSONS ||--o{ LESSON_PROGRESS : has
  QUIZZES ||--o{ QUIZ_QUESTIONS : has
  QUIZZES ||--o{ QUIZ_ATTEMPTS : has
  READING_MATERIALS ||--o{ READING_ATTEMPTS : has
  WRITING_TASKS ||--o{ WRITING_SUBMISSIONS : has
  WRITING_SUBMISSIONS ||--o{ WRITING_EVALUATIONS : has
  WRITING_EVALUATIONS ||--o{ WRITING_APPEALS : has
  USERS ||--o{ SPEAKING_SESSIONS : has
  SPEAKING_SESSIONS ||--o{ SPEAKING_ATTEMPTS : has
  SPEAKING_ATTEMPTS ||--o{ SPEAKING_EVALUATIONS : has
  VOCABULARY_ITEMS ||--o{ USER_VOCABULARY_CARDS : has
  USER_VOCABULARY_CARDS ||--o{ REVIEW_EVENTS : has
  USERS ||--o{ DAILY_GOALS : has
  USERS ||--o{ LEARNING_ACTIVITIES : has
  USERS ||--o{ XP_EVENTS : has
  ACHIEVEMENTS ||--o{ USER_ACHIEVEMENTS : has
  USERS ||--o{ REMINDER_PREFERENCES : has
  USERS ||--o{ NOTIFICATION_JOBS : has
  NOTIFICATION_JOBS ||--o{ NOTIFICATION_LOGS : has
  USERS ||--o{ AUDIT_LOGS : logs
```

## Core entities

User, UserSettings, LearnerProfile, SkillLevelEstimate, Assessment(+Item/Attempt/Answer), Course, Lesson, VideoAsset, VideoProgress, LessonProgress, Quiz, QuizQuestion, QuizAttempt, ReadingMaterial, ReadingAttempt, WritingTask, WritingSubmission, WritingEvaluation, WritingAppeal, **SpeakingSession, SpeakingAttempt, SpeakingEvaluation**, VocabularyItem, UserVocabularyCard, ReviewEvent, DailyGoal, LearningActivity, XpEvent, Achievement, UserAchievement, ReminderPreference, NotificationJob, NotificationLog, AuthReplay, AuditLog, MediaAsset.

(See `backend/app/models.py`. The prompt's reference list is covered; names adapted.)

## Idempotency keys (UNIQUE)

`users.telegram_id`, `xp_events.event_key`, `learning_activities.event_key`, `user_achievements.(user_id,achievement_id)` + `event_key`, `notification_jobs.idempotency_key`, `review_events.idempotency_key`, `quiz_attempts.idempotency_key`, `assessment_attempts.idempotency_key`, `writing_submissions.idempotency_key`, `speaking_attempts.(user_id,idempotency_key)` — **scoped per user**, so two learners may use the same key, `assessment_answers.(attempt_id,item_id)`, `user_vocabulary_cards.(user_id,vocabulary_item_id)`, `daily_goals.(user_id,local_date)`, `video_progress.(user_id,lesson_id)`, `lesson_progress.(user_id,lesson_id)`, `assessment_items.(assessment_id,external_id)`, `vocabulary_items.key`.

## Enum columns

Enum columns are stored as their **enum NAME** in the database but the API speaks the enum **VALUE**. Columns use a `TolerantEnum` SQLAlchemy type that accepts either spelling on read (identical DDL — no migration required) while still rejecting unknown values. See `backend/app/models.py` and `backend/tests/test_enum_columns.py`.

## Migration chain

`81ac853c98c5` (initial schema) → `b3f2a9c1d4e7` (speaking module) → `c8d4e1a6b902` (speaking idempotency scoped per user). Linear, no branches.

On PostgreSQL the downgrades also drop the standalone **ENUM types** (they are not removed with their tables), so `downgrade base` → `upgrade head` is clean. CI asserts that no table and no enum type is left behind.

## Transactions

Services use one session; `begin_nested()` savepoints for best-effort idempotent inserts; `IntegrityError` → treat as already-done.

## Backup & restore

PostgreSQL `pg_dump`/`pg_basebackup`; test restore on a scratch DB; keep `MEDIA_DIR`/object storage backups; secrets in a secret manager, not DB. Non-destructive migrations; downgrades provided; never destructive without backup (master-prompt rule 12).

## Retention / deletion

See [security.md](security.md) + [privacy.md](privacy.md). `DELETE /api/me` cascades personal data.
