"""SQLAlchemy 2.0 models.

Design notes (see docs/architecture.md + docs/ER diagram):
- All user data rows carry user_id; every query filters by it.
- Timestamps stored naive UTC. Local-date fields are `date` computed in the
  user's IANA timezone.
- Idempotency keys are UNIQUE where duplicates are unsafe (XP, notifications,
  review events, achievements, quiz submissions where applicable).
- JSON columns hold provider-specific payloads; core fields stay relational.
"""

from __future__ import annotations

import enum
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.utcnow()


class TolerantEnum(Enum):
    """Enum column that accepts the enum NAME *or* its VALUE when reading.

    SQLAlchemy's default `Enum` stores enum NAMES in the database
    ('CONTENT_MANAGER') while the public API uses enum VALUES
    ('content_manager'). A row written by raw SQL / psql / a data migration
    using the documented API value would otherwise raise LookupError and
    surface as a 500 for that user.

    This subclass keeps the exact same DDL and stored representation (so no
    data migration is required) but resolves a value by name or by value.
    Unknown values are still rejected.
    """

    def _object_value_for_elem(self, elem):  # noqa: ANN001, ANN201
        try:
            return super()._object_value_for_elem(elem)
        except LookupError:
            enum_class = self.enum_class
            if enum_class is None:
                raise
            for member in enum_class:
                if member.value == elem or member.name.lower() == str(elem).lower():
                    return member
            raise


class Base(DeclarativeBase):
    pass


# --------------------------------------------------------------------------
# Enums
# --------------------------------------------------------------------------


class CEFR(str, enum.Enum):
    PRE_A1 = "Pre-A1"
    A1 = "A1"
    A2 = "A2"
    B1 = "B1"
    B2 = "B2"
    C1 = "C1"
    C2 = "C2"

    @property
    def rank(self) -> int:
        return _CEFR_ORDER[self.value]


_CEFR_ORDER = {"Pre-A1": 0, "A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6}


def cefr_rank(level: str) -> int:
    return _CEFR_ORDER.get(level, 0)


class Skill(str, enum.Enum):
    READING = "reading"
    LISTENING = "listening"
    USE_OF_ENGLISH = "use_of_english"
    WRITING = "writing"
    SPEAKING = "speaking"


class AdminRole(str, enum.Enum):
    SUPER_ADMIN = "super_admin"
    CONTENT_MANAGER = "content_manager"
    TEACHER_REVIEWER = "teacher_reviewer"
    SUPPORT = "support"


class ContentStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    UNPUBLISHED = "unpublished"
    ARCHIVED = "archived"


class VideoProviderKind(str, enum.Enum):
    NONE = "none"  # transcript-only lesson
    YOUTUBE = "youtube"
    DIRECT = "direct"  # mp4/webm (+optional HLS) on your own CDN / local media
    HLS = "hls"


class CardState(str, enum.Enum):
    NEW = "new"
    LEARNING = "learning"
    REVIEW = "review"
    LEARNED = "learned"  # transparent status, see services.vocab_srs


class Grade(str, enum.Enum):
    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


class ReviewMode(str, enum.Enum):
    LEARN = "learn"
    RECALL = "recall"
    RECOGNITION = "recognition"
    AUDIO = "audio"
    CONTEXT = "context"


class NotificationType(str, enum.Enum):
    DAILY_REMINDER = "daily_reminder"
    REVIEW_DUE = "review_due"
    GOAL_REMINDER = "goal_reminder"
    INACTIVITY = "inactivity"
    LESSON_INCOMPLETE = "lesson_incomplete"
    NEW_CONTENT = "new_content"
    MILESTONE = "milestone"


class NotificationStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EvaluationStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class SpeakingStatus(str, enum.Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class LearningEventType(str, enum.Enum):
    LESSON_STARTED = "lesson_started"
    LESSON_COMPLETED = "lesson_completed"
    QUIZ_ANSWERED = "quiz_answered"
    QUIZ_COMPLETED = "quiz_completed"
    READING_COMPLETED = "reading_completed"
    WRITING_SUBMITTED = "writing_submitted"
    WORD_LEARNED = "word_learned"
    WORD_REVIEWED = "word_reviewed"
    DAILY_GOAL_MET = "daily_goal_met"
    ASSESSMENT_COMPLETED = "assessment_completed"


# --------------------------------------------------------------------------
# User
# --------------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(128))
    last_name: Mapped[str | None] = mapped_column(String(128))
    language_code_tg: Mapped[str | None] = mapped_column(String(16))  # Telegram-provided hint
    interface_language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_activity_local_date: Mapped[date | None] = mapped_column(Date)
    current_streak: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    longest_streak: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_xp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    account_status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # active|blocked|deleted
    blocked_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # bot blocked in Telegram
    admin_role: Mapped[AdminRole | None] = mapped_column(TolerantEnum(AdminRole))
    # consents (see docs/security.md)
    consent_terms_at: Mapped[datetime | None] = mapped_column(DateTime)
    consent_privacy_at: Mapped[datetime | None] = mapped_column(DateTime)
    consent_version: Mapped[str | None] = mapped_column(String(32))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)

    settings: Mapped[UserSettings] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    profile: Mapped[LearnerProfile] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)  # IANA name
    daily_new_words_goal: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    daily_goal_type: Mapped[str] = mapped_column(String(32), default="balanced", nullable=False)
    daily_goal_target: Mapped[int] = mapped_column(Integer, default=10, nullable=False)  # meaningful actions/day
    pause_new_words: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    user: Mapped[User] = relationship(back_populates="settings")


class LearnerProfile(Base):
    __tablename__ = "learner_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    learning_goal: Mapped[str | None] = mapped_column(String(64))  # daily|work|study|travel|general
    target_level: Mapped[str | None] = mapped_column(String(16))
    diagnosed_level: Mapped[str | None] = mapped_column(String(16))  # preliminary CEFR estimate
    level_confidence: Mapped[float | None] = mapped_column(Float)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_assessment_id: Mapped[int | None] = mapped_column(Integer)
    # latest per-skill snapshot for quick display; source of truth = SkillLevelEstimate
    skill_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    user: Mapped[User] = relationship(back_populates="profile")


class SkillLevelEstimate(Base):
    __tablename__ = "skill_level_estimates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    skill: Mapped[Skill] = mapped_column(TolerantEnum(Skill), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)  # CEFR or "not_assessed"
    level_high: Mapped[str | None] = mapped_column(String(16))  # range upper bound, e.g. A2/B1 boundary
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="placement", nullable=False)  # placement|learning|reassessment
    assessment_id: Mapped[int | None] = mapped_column(Integer)
    evidence_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Assessment (placement)
# --------------------------------------------------------------------------


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    status: Mapped[ContentStatus] = mapped_column(TolerantEnum(ContentStatus), default=ContentStatus.PUBLISHED, nullable=False)
    # methodology note shown to users
    methodology_note: Mapped[str | None] = mapped_column(Text)
    # scoring configuration (documented in docs/assessment_methodology.md)
    scoring_config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)


class AssessmentItem(Base):
    __tablename__ = "assessment_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True, nullable=False)
    external_id: Mapped[str] = mapped_column(String(64), nullable=False)  # stable item id
    skill: Mapped[Skill] = mapped_column(TolerantEnum(Skill), nullable=False)
    cefr_level: Mapped[str] = mapped_column(String(16), nullable=False)
    subskill: Mapped[str | None] = mapped_column(String(64))
    item_type: Mapped[str] = mapped_column(String(32), nullable=False)  # multiple_choice|true_false|gap_fill|short_answer|writing
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    content_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # text, audio_url, options, ...
    correct_answer: Mapped[dict | list | str | None] = mapped_column(JSON)
    explanation: Mapped[str | None] = mapped_column(Text)
    rubric_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # for open items
    difficulty: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)  # assumed difficulty 0..1
    # psychometric stats filled after pilot; NULL = not yet calibrated
    pvalue: Mapped[float | None] = mapped_column(Float)
    discrimination: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)
    __table_args__ = (UniqueConstraint("assessment_id", "external_id", name="uq_assessment_item_ext"),)


class AssessmentAttempt(Base):
    __tablename__ = "assessment_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(32), default="in_progress", nullable=False)  # in_progress|completed|abandoned
    # raw scores
    total_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_correct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skill_scores_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    overall_level: Mapped[str | None] = mapped_column(String(16))
    overall_level_high: Mapped[str | None] = mapped_column(String(16))
    overall_confidence: Mapped[float | None] = mapped_column(Float)
    profile_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # full result incl. recommendations
    scoring_version: Mapped[str] = mapped_column(String(32), default="placement-scoring-v1", nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True)
    __table_args__ = (Index("ix_attempt_user_status", "user_id", "status"),)


class AssessmentAnswer(Base):
    __tablename__ = "assessment_answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("assessment_attempts.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    item_id: Mapped[int] = mapped_column(ForeignKey("assessment_items.id", ondelete="CASCADE"), nullable=False)
    answer_json: Mapped[dict | list | str | None] = mapped_column(JSON)
    is_correct: Mapped[bool | None] = mapped_column(Boolean)  # None for open/not-applicable
    score: Mapped[float | None] = mapped_column(Float)
    evaluation_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("attempt_id", "item_id", name="uq_attempt_item"),)


# --------------------------------------------------------------------------
# Courses / lessons / video
# --------------------------------------------------------------------------


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    cefr_level: Mapped[str] = mapped_column(String(16), default="A1", nullable=False)
    topic: Mapped[str | None] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[ContentStatus] = mapped_column(TolerantEnum(ContentStatus), default=ContentStatus.DRAFT, nullable=False)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class Lesson(Base):
    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    learning_objective: Mapped[str | None] = mapped_column(Text)
    cefr_level: Mapped[str] = mapped_column(String(16), default="A1", nullable=False)
    topic: Mapped[str | None] = mapped_column(String(64))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[ContentStatus] = mapped_column(TolerantEnum(ContentStatus), default=ContentStatus.DRAFT, nullable=False)
    # completion rule
    min_watch_ratio: Mapped[float] = mapped_column(Float, default=0.8, nullable=False)  # 0..1 technical watch coverage
    require_quiz_pass: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quiz_pass_ratio: Mapped[float] = mapped_column(Float, default=0.6, nullable=False)
    # transcript / subtitles (original or licensed)
    transcript: Mapped[str | None] = mapped_column(Text)
    subtitles_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # {"tracks":[{"lang","label","vtt_url","content"}]}
    # words taught
    vocabulary_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # list of english keys
    # pre/post tasks
    pre_activities_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)
    __table_args__ = (UniqueConstraint("course_id", "slug", name="uq_lesson_course_slug"),)


class VideoAsset(Base):
    __tablename__ = "video_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), index=True)
    provider: Mapped[VideoProviderKind] = mapped_column(TolerantEnum(VideoProviderKind), default=VideoProviderKind.NONE, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255))  # YouTube video id
    url: Mapped[str | None] = mapped_column(String(1024))  # direct mp4/webm
    hls_url: Mapped[str | None] = mapped_column(String(1024))
    poster_url: Mapped[str | None] = mapped_column(String(1024))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    embed_allowed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)  # e.g. YouTube noembed check
    captions_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    provider_config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # licensing
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)
    license_note: Mapped[str | None] = mapped_column(Text)
    storage_backend: Mapped[str | None] = mapped_column(String(32))  # local|s3|managed


class VideoProgress(Base):
    __tablename__ = "video_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False)
    last_position_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_position_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    watched_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    # number of distinct playback events; technical progress, NOT proof of attention
    playback_events: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    watch_condition_met: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "lesson_id", name="uq_video_progress"),)


class LessonProgress(Base):
    __tablename__ = "lesson_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    quiz_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    best_quiz_ratio: Mapped[float | None] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "lesson_id", name="uq_lesson_progress"),)


# --------------------------------------------------------------------------
# Quiz (shared by lessons & reading & placement-lite)
# --------------------------------------------------------------------------


class Quiz(Base):
    __tablename__ = "quizzes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(32), nullable=False)  # lesson|reading|standalone
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    title: Mapped[str | None] = mapped_column(String(255))
    pass_ratio: Mapped[float] = mapped_column(Float, default=0.6, nullable=False)
    shuffle: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id", ondelete="CASCADE"), index=True, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(64))
    question_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # multiple_choice|true_false|true_false_not_given|matching|gap_fill|word_in_context|main_idea|detail|short_answer
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    content_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    correct_answer: Mapped[dict | list | str | None] = mapped_column(JSON)
    explanation: Mapped[str | None] = mapped_column(Text)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    video_timestamp_sec: Mapped[float | None] = mapped_column(Float)  # jump back to fragment
    subskill: Mapped[str | None] = mapped_column(String(64))
    cefr_level: Mapped[str | None] = mapped_column(String(16))
    # runtime stats (admin problem-question reports)
    times_answered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    times_correct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False)
    answers_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    results_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # per-question detail
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


class ReadingMaterial(Base):
    __tablename__ = "reading_materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    cefr_level: Mapped[str] = mapped_column(String(16), default="A1", nullable=False)
    topic: Mapped[str | None] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # difficulty factors recorded explicitly (not only subjective level)
    difficulty_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    material_type: Mapped[str] = mapped_column(String(32), default="article", nullable=False)
    status: Mapped[ContentStatus] = mapped_column(TolerantEnum(ContentStatus), default=ContentStatus.DRAFT, nullable=False)
    quiz_id: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class ReadingAttempt(Base):
    __tablename__ = "reading_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("reading_materials.id", ondelete="CASCADE"), index=True, nullable=False)
    quiz_attempt_id: Mapped[int | None] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    results_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    suggested_vocab_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Writing
# --------------------------------------------------------------------------


class WritingTask(Base):
    __tablename__ = "writing_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    task_type: Mapped[str] = mapped_column(String(32), default="paragraph", nullable=False)
    # sentences|short_message|describe_image|paragraph|opinion|email|retell|topic
    cefr_level: Mapped[str] = mapped_column(String(16), default="A2", nullable=False)
    target_text_type: Mapped[str | None] = mapped_column(String(32))
    recommended_word_count_min: Mapped[int | None] = mapped_column(Integer)
    recommended_word_count_max: Mapped[int | None] = mapped_column(Integer)
    time_guidance_minutes: Mapped[int | None] = mapped_column(Integer)
    extra_constraints_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(32), default="writing-rubric-v1", nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(1024))
    source_material: Mapped[str | None] = mapped_column(Text)  # e.g. text to retell
    status: Mapped[ContentStatus] = mapped_column(TolerantEnum(ContentStatus), default=ContentStatus.DRAFT, nullable=False)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)


class WritingSubmission(Base):
    __tablename__ = "writing_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("writing_tasks.id", ondelete="SET NULL"))
    task_snapshot_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)  # preserved; never lost on eval failure
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    parent_submission_id: Mapped[int | None] = mapped_column(ForeignKey("writing_submissions.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    # idempotency: same key returns existing submission
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True)
    evaluation_status: Mapped[EvaluationStatus] = mapped_column(TolerantEnum(EvaluationStatus), default=EvaluationStatus.PENDING, nullable=False)


class WritingEvaluation(Base):
    __tablename__ = "writing_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("writing_submissions.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # offline-basic|llm
    model: Mapped[str | None] = mapped_column(String(128))
    model_version: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)  # 0..4 teaching scale
    scale_max: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    criteria_json: Mapped[dict] = mapped_column(JSON, nullable=False)  # per-criterion score + comment
    strengths_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    errors_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # {quote, issue, suggestion, span}
    corrected_text: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)
    recommendations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    stronger_example: Mapped[str | None] = mapped_column(Text)
    is_official_certification: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # always False
    disclaimer: Mapped[str | None] = mapped_column(Text)
    raw_response_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # provider raw (secrets stripped)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class WritingAppeal(Base):
    __tablename__ = "writing_appeals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("writing_evaluations.id", ondelete="CASCADE"), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)  # open|reviewed
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Speaking (voice sessions + attempts + evaluation)
# --------------------------------------------------------------------------


class SpeakingSession(Base):
    __tablename__ = "speaking_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    context_type: Mapped[str] = mapped_column(String(32), default="free", nullable=False)  # free|lesson_quiz|...
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    question: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[SpeakingStatus] = mapped_column(TolerantEnum(SpeakingStatus), default=SpeakingStatus.IN_PROGRESS, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class SpeakingAttempt(Base):
    __tablename__ = "speaking_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    session_id: Mapped[int] = mapped_column(ForeignKey("speaking_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    voice_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    transcript_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    evaluation_status: Mapped[EvaluationStatus] = mapped_column(TolerantEnum(EvaluationStatus), default=EvaluationStatus.PENDING, nullable=False)
    # Scoped per user: the same idempotency key may be reused by a different learner.
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_speaking_attempt_user_idempotency"),)


class SpeakingEvaluation(Base):
    __tablename__ = "speaking_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("speaking_attempts.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # offline-heuristic|llm
    model: Mapped[str | None] = mapped_column(String(128))
    model_version: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    rubric_version: Mapped[str] = mapped_column(String(32), default="speaking-rubric-v1", nullable=False)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)  # 0..4 teaching scale
    scale_max: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    criteria_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # {scores: {...}, comments: {...}}
    strengths_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    errors_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # {quote, issue, suggestion, dim}
    recommendations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    follow_ups_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    disclaimer: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    is_official_certification: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # always False
    raw_response_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Vocabulary + SRS
# --------------------------------------------------------------------------


class VocabularyItem(Base):
    __tablename__ = "vocabulary_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)  # normalized english
    english: Mapped[str] = mapped_column(String(255), nullable=False)
    ipa: Mapped[str | None] = mapped_column(String(128))
    ipa_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    part_of_speech: Mapped[str | None] = mapped_column(String(32))
    audio_url: Mapped[str | None] = mapped_column(String(1024))
    image_url: Mapped[str | None] = mapped_column(String(1024))  # original/licensed; nullable
    image_alt: Mapped[str | None] = mapped_column(String(255))
    emoji: Mapped[str | None] = mapped_column(String(16))
    definition_en: Mapped[str | None] = mapped_column(Text)
    translations_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # {"ru":..,"uz":..}
    example_en: Mapped[str | None] = mapped_column(Text)
    example_translations_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    collocations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    cefr_level: Mapped[str] = mapped_column(String(16), default="A1", nullable=False)
    topics_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)
    asset_status: Mapped[str] = mapped_column(String(32), default="text_only", nullable=False)
    # text_only|audio_generated|image_original|full


class UserVocabularyCard(Base):
    __tablename__ = "user_vocabulary_cards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    vocabulary_item_id: Mapped[int] = mapped_column(ForeignKey("vocabulary_items.id", ondelete="CASCADE"), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)  # lesson|reading|writing|test|manual
    source_ref: Mapped[str | None] = mapped_column(String(128))
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    # --- SRS (simplified SM-2, see services.vocab_srs) ---
    state: Mapped[CardState] = mapped_column(TolerantEnum(CardState), default=CardState.NEW, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    interval_days: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    repetitions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_grade: Mapped[str | None] = mapped_column(String(16))
    total_reviews: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_correct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lapses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    learned_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = (
        UniqueConstraint("user_id", "vocabulary_item_id", name="uq_user_vocab"),
        Index("ix_card_due", "user_id", "due_at"),
    )


class ReviewEvent(Base):
    __tablename__ = "review_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    card_id: Mapped[int] = mapped_column(ForeignKey("user_vocabulary_cards.id", ondelete="CASCADE"), index=True, nullable=False)
    vocabulary_item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    grade: Mapped[Grade] = mapped_column(TolerantEnum(Grade), nullable=False)
    mode: Mapped[ReviewMode] = mapped_column(TolerantEnum(ReviewMode), default=ReviewMode.RECALL, nullable=False)
    correct: Mapped[bool | None] = mapped_column(Boolean)
    prev_interval_days: Mapped[float] = mapped_column(Float, nullable=False)
    next_interval_days: Mapped[float] = mapped_column(Float, nullable=False)
    prev_due_at: Mapped[datetime | None] = mapped_column(DateTime)
    next_due_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ease_before: Mapped[float] = mapped_column(Float, nullable=False)
    ease_after: Mapped[float] = mapped_column(Float, nullable=False)
    repetitions_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True)


# --------------------------------------------------------------------------
# Daily goals, XP, streaks, achievements, learning events
# --------------------------------------------------------------------------


class DailyGoal(Base):
    __tablename__ = "daily_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    new_words_target: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    new_words_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reviews_target: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # informational
    reviews_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lessons_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reading_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    writing_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    activities_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # meaningful actions
    goal_target: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    goal_met: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "local_date", name="uq_daily_goal"),)


class LearningActivity(Base):
    __tablename__ = "learning_activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    event_type: Mapped[LearningEventType] = mapped_column(TolerantEnum(LearningEventType), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # analytics only what is necessary; no hidden tracking
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
    local_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # privacy-safe unique event id to dedupe
    event_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)


class XpEvent(Base):
    __tablename__ = "xp_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    event_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)  # prevents duplicate granting
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)


class Achievement(Base):
    __tablename__ = "achievements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    icon: Mapped[str | None] = mapped_column(String(32))
    criteria_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class UserAchievement(Base):
    __tablename__ = "user_achievements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    achievement_id: Mapped[int] = mapped_column(ForeignKey("achievements.id", ondelete="CASCADE"), nullable=False)
    awarded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    event_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)  # user+achievement
    __table_args__ = (UniqueConstraint("user_id", "achievement_id", name="uq_user_achievement"),)


# --------------------------------------------------------------------------
# Notifications
# --------------------------------------------------------------------------


class ReminderPreference(Base):
    __tablename__ = "reminder_preferences"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # opt-in
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    reminder_time_local: Mapped[str] = mapped_column(String(5), default="19:00", nullable=False)  # HH:MM
    days_of_week: Mapped[list] = mapped_column(JSON, default=lambda: [0, 1, 2, 3, 4, 5, 6], nullable=False)  # Mon=0
    quiet_start_local: Mapped[str | None] = mapped_column(String(5))  # e.g. "22:00"
    quiet_end_local: Mapped[str | None] = mapped_column(String(5))  # e.g. "08:00"
    pause_until: Mapped[datetime | None] = mapped_column(DateTime)
    # per-type toggles
    daily_reminder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    review_due: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    goal_reminder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    inactivity: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    lesson_incomplete: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    new_content: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    milestone: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_per_day: Mapped[int] = mapped_column(Integer, default=2, nullable=False)  # anti-spam cap
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class NotificationJob(Base):
    __tablename__ = "notification_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    type: Mapped[NotificationType] = mapped_column(TolerantEnum(NotificationType), nullable=False)
    scheduled_at_utc: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    status: Mapped[NotificationStatus] = mapped_column(TolerantEnum(NotificationStatus), default=NotificationStatus.SCHEDULED, nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    next_retry_at_utc: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    last_error: Mapped[str | None] = mapped_column(Text)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    telegram_chat_id: Mapped[int | None] = mapped_column(Integer)  # filled at send time
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_reason: Mapped[str | None] = mapped_column(String(128))
    __table_args__ = (Index("ix_notif_due", "status", "scheduled_at_utc"),)


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("notification_jobs.id", ondelete="SET NULL"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    type: Mapped[NotificationType] = mapped_column(TolerantEnum(NotificationType), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    telegram_message_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Auth replay + admin audit
# --------------------------------------------------------------------------


class AuthReplay(Base):
    __tablename__ = "auth_replays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # init_data
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    actor_role: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Content import/export + media
# --------------------------------------------------------------------------


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # video|image|audio|subtitle
    storage_backend: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    path_or_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(128))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(128), default="original", nullable=False)
    license: Mapped[str] = mapped_column(String(128), default="original-for-project", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
