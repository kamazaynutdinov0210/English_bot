"""Current user profile, settings, reminders, data deletion/export."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.api.deps import CurrentUser, DbDep, client_ip
from app.config import get_settings
from app.i18n import normalize_lang
from app.models import (
    AssessmentAnswer,
    AssessmentAttempt,
    DailyGoal,
    LearningActivity,
    LessonProgress,
    NotificationJob,
    NotificationStatus,
    ReadingAttempt,
    ReminderPreference,
    ReviewEvent,
    SkillLevelEstimate,
    SpeakingAttempt,
    SpeakingEvaluation,
    SpeakingSession,
    User,
    UserAchievement,
    UserSettings,
    UserVocabularyCard,
    VideoProgress,
    WritingEvaluation,
    WritingSubmission,
    XpEvent,
)
from app.services.notifications import cancel_user_jobs, reschedule_user_reminders
from app.timeutil import utcnow

router = APIRouter(prefix="/me", tags=["me"])


# ---------- profile ----------


class ProfileResponse(BaseModel):
    id: int
    telegram_id: int
    username: str | None
    first_name: str | None
    interface_language: str
    learning_goal: str | None
    target_level: str | None
    diagnosed_level: str | None
    level_confidence: float | None
    onboarding_completed: bool
    timezone: str
    daily_new_words_goal: int
    daily_goal_target: int
    pause_new_words: bool
    streak: int
    longest_streak: int
    total_xp: int
    consent_given: bool
    admin_role: str | None
    created_at: datetime
    last_active_at: datetime | None
    account_status: str


class ProfileUpdate(BaseModel):
    interface_language: str | None = None
    learning_goal: str | None = None
    target_level: str | None = None
    timezone: str | None = None
    daily_new_words_goal: int | None = Field(default=None, ge=0, le=100)
    daily_goal_target: int | None = Field(default=None, ge=1, le=1000)
    pause_new_words: bool | None = None
    onboarding_completed: bool | None = None


def _profile(user: User) -> ProfileResponse:
    prof = user.profile
    s = user.settings
    return ProfileResponse(
        id=user.id,
        telegram_id=user.telegram_id,
        username=user.username,
        first_name=user.first_name,
        interface_language=user.interface_language,
        learning_goal=prof.learning_goal if prof else None,
        target_level=prof.target_level if prof else None,
        diagnosed_level=prof.diagnosed_level if prof else None,
        level_confidence=prof.level_confidence if prof else None,
        onboarding_completed=prof.onboarding_completed if prof else False,
        timezone=s.timezone if s else "UTC",
        daily_new_words_goal=s.daily_new_words_goal if s else 5,
        daily_goal_target=s.daily_goal_target if s else 10,
        pause_new_words=s.pause_new_words if s else False,
        streak=user.current_streak,
        longest_streak=user.longest_streak,
        total_xp=user.total_xp,
        consent_given=bool(user.consent_terms_at and user.consent_privacy_at),
        admin_role=user.admin_role.value if user.admin_role else None,
        created_at=user.created_at,
        last_active_at=user.last_active_at,
        account_status=user.account_status,
    )


@router.get("", response_model=ProfileResponse)
async def get_me(user: CurrentUser) -> ProfileResponse:
    return _profile(user)


@router.patch("", response_model=ProfileResponse)
async def update_me(payload: ProfileUpdate, user: CurrentUser, session: DbDep) -> ProfileResponse:
    settings = get_settings()
    if payload.interface_language is not None:
        user.interface_language = normalize_lang(payload.interface_language, settings.default_interface_language)
    prof = user.profile
    s = user.settings
    if payload.learning_goal is not None and prof:
        prof.learning_goal = payload.learning_goal
    if payload.target_level is not None and prof:
        prof.target_level = payload.target_level
    if payload.onboarding_completed is not None and prof:
        prof.onboarding_completed = payload.onboarding_completed
    if s:
        if payload.timezone is not None:
            s.timezone = payload.timezone
            # timezone affects scheduling
            pref_res = await session.execute(select(ReminderPreference).where(ReminderPreference.user_id == user.id))
            pref = pref_res.scalar_one_or_none()
            if pref:
                pref.timezone = payload.timezone
                await reschedule_user_reminders(session, user, pref)
        if payload.daily_new_words_goal is not None:
            s.daily_new_words_goal = max(settings.daily_new_words_min, min(settings.daily_new_words_max, payload.daily_new_words_goal))
        if payload.daily_goal_target is not None:
            s.daily_goal_target = payload.daily_goal_target
        if payload.pause_new_words is not None:
            s.pause_new_words = payload.pause_new_words
    await session.commit()
    await session.refresh(user)
    return _profile(user)


# ---------- reminders ----------


class ReminderResponse(BaseModel):
    enabled: bool
    timezone: str
    reminder_time_local: str
    days_of_week: list[int]
    quiet_start_local: str | None
    quiet_end_local: str | None
    pause_until: str | None
    daily_reminder: bool
    review_due: bool
    goal_reminder: bool
    inactivity: bool
    lesson_incomplete: bool
    new_content: bool
    milestone: bool
    max_per_day: int


class ReminderUpdate(BaseModel):
    enabled: bool | None = None
    timezone: str | None = None
    reminder_time_local: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    days_of_week: list[int] | None = None
    quiet_start_local: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    quiet_end_local: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    pause_until: str | None = None
    daily_reminder: bool | None = None
    review_due: bool | None = None
    goal_reminder: bool | None = None
    inactivity: bool | None = None
    lesson_incomplete: bool | None = None
    new_content: bool | None = None
    milestone: bool | None = None
    max_per_day: int | None = Field(default=None, ge=0, le=10)


def _pref_out(p: ReminderPreference) -> ReminderResponse:
    return ReminderResponse(
        enabled=p.enabled,
        timezone=p.timezone,
        reminder_time_local=p.reminder_time_local,
        days_of_week=list(p.days_of_week or []),
        quiet_start_local=p.quiet_start_local,
        quiet_end_local=p.quiet_end_local,
        pause_until=p.pause_until.isoformat() if p.pause_until else None,
        daily_reminder=p.daily_reminder,
        review_due=p.review_due,
        goal_reminder=p.goal_reminder,
        inactivity=p.inactivity,
        lesson_incomplete=p.lesson_incomplete,
        new_content=p.new_content,
        milestone=p.milestone,
        max_per_day=p.max_per_day,
    )


async def _get_pref(session: DbDep, user_id: int) -> ReminderPreference:
    res = await session.execute(select(ReminderPreference).where(ReminderPreference.user_id == user_id))
    pref = res.scalar_one_or_none()
    if pref is None:
        pref = ReminderPreference(user_id=user_id)
        session.add(pref)
        await session.flush()
    return pref


@router.get("/reminders", response_model=ReminderResponse)
async def get_reminders(user: CurrentUser, session: DbDep) -> ReminderResponse:
    pref = await _get_pref(session, user.id)
    return _pref_out(pref)


@router.put("/reminders", response_model=ReminderResponse)
async def update_reminders(payload: ReminderUpdate, user: CurrentUser, session: DbDep) -> ReminderResponse:
    pref = await _get_pref(session, user.id)
    data = payload.model_dump(exclude_unset=True)
    # validate weekdays
    if "days_of_week" in data and data["days_of_week"] is not None:
        days = sorted({int(d) for d in data["days_of_week"] if 0 <= int(d) <= 6})
        data["days_of_week"] = days
    if "pause_until" in data:
        val = data.pop("pause_until")
        if val is None:
            pref.pause_until = None
        else:
            from datetime import datetime

            try:
                pref.pause_until = datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError as exc:
                from fastapi import HTTPException

                raise HTTPException(status_code=400, detail="invalid pause_until") from exc
    for k, v in data.items():
        setattr(pref, k, v)
    pref.updated_at = utcnow()
    # cancel stale + regenerate per current prefs
    await reschedule_user_reminders(session, user, pref)
    await session.commit()
    return _pref_out(pref)


@router.post("/reminders/pause")
async def pause_reminders(hours: int, user: CurrentUser, session: DbDep) -> ReminderResponse:
    pref = await _get_pref(session, user.id)
    from datetime import timedelta

    pref.pause_until = utcnow() + timedelta(hours=max(1, hours))
    await cancel_user_jobs(session, user.id, reason="paused")
    await session.commit()
    return _pref_out(pref)


@router.post("/reminders/resume")
async def resume_reminders(user: CurrentUser, session: DbDep) -> ReminderResponse:
    pref = await _get_pref(session, user.id)
    pref.pause_until = None
    await reschedule_user_reminders(session, user, pref)
    await session.commit()
    return _pref_out(pref)


@router.get("/reminders/upcoming")
async def upcoming_reminders(user: CurrentUser, session: DbDep, limit: int = 20) -> list[dict]:
    res = await session.execute(
        select(NotificationJob)
        .where(NotificationJob.user_id == user.id, NotificationJob.status == NotificationStatus.SCHEDULED)
        .order_by(NotificationJob.scheduled_at_utc)
        .limit(limit)
    )
    return [
        {"id": j.id, "type": j.type.value, "scheduled_at_utc": j.scheduled_at_utc.isoformat(), "payload": j.payload_json}
        for j in res.scalars().all()
    ]


# ---------- data rights ----------


@router.get("/export")
async def export_my_data(user: CurrentUser, session: DbDep) -> dict:
    """Data export (portability). Only this user's data."""
    uid = user.id

    async def rows(model, col="user_id"):
        res = await session.execute(select(model).where(getattr(model, col) == uid))
        return [ {c.name: _ser(getattr(r, c.name)) for c in model.__table__.columns} for r in res.scalars().all() ]

    return {
        "exported_at": utcnow().isoformat(),
        "user": {c.name: _ser(getattr(user, c.name)) for c in user.__table__.columns},
        "settings": await rows(UserSettings, "user_id"),
        "profile_fields": ({c.name: _ser(getattr(user.profile, c.name)) for c in user.profile.__table__.columns} if user.profile else None),
        "skill_estimates": await rows(SkillLevelEstimate),
        "assessment_attempts": await rows(AssessmentAttempt),
        "assessment_answers": await rows(AssessmentAnswer),
        "lesson_progress": await rows(LessonProgress),
        "video_progress": await rows(VideoProgress),
        "reading_attempts": await rows(ReadingAttempt),
        "writing_submissions": await rows(WritingSubmission),
        "writing_evaluations": await rows(WritingEvaluation),
        "speaking_sessions": await rows(SpeakingSession),
        "speaking_attempts": await rows(SpeakingAttempt),
        "speaking_evaluations": await rows(SpeakingEvaluation),
        "vocabulary_cards": await rows(UserVocabularyCard),
        "review_events": await rows(ReviewEvent),
        "daily_goals": await rows(DailyGoal),
        "learning_activities": await rows(LearningActivity),
        "xp_events": await rows(XpEvent),
        "achievements": await rows(UserAchievement),
        "notifications": await rows(NotificationJob),
    }


def _ser(v):
    import enum
    from datetime import date, datetime

    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, enum.Enum):
        return v.value
    return v


@router.delete("", status_code=204)
async def delete_my_account(user: CurrentUser, session: DbDep, request: Request) -> None:
    """Account deletion + cascade removal of personal data. See docs/security.md."""
    # cancel notifications first
    await cancel_user_jobs(session, user.id, reason="account_deleted")
    await session.execute(delete(NotificationJob).where(NotificationJob.user_id == user.id))
    user_id = user.id
    await session.delete(user)
    await session.commit()
    # Voice recordings live on disk (only when retention is enabled) and are NOT
    # removed by the DB cascade - delete them explicitly.
    _purge_speaking_audio(user_id)
    # note: profile/settings cascade via FK; append-only logs keyed by user are removed by FK cascade
    _ = client_ip(request)


def _purge_speaking_audio(user_id: int) -> None:
    """Delete any retained voice files belonging to a user."""
    from pathlib import Path

    settings = get_settings()
    root = Path(settings.speaking_audio_dir)
    if not root.exists():
        return
    for p in root.glob(f"{user_id}_*"):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            continue

