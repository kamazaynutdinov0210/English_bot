"""Daily goals, XP, streaks, achievements, learning events.

- Meaningful actions only count (not app opens).
- Idempotency: XP/LearningActivity use UNIQUE event_key; duplicates are no-ops
  (never double-count a finished result).
- Streak: consecutive local dates (user tz) with >=1 meaningful activity.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Achievement,
    DailyGoal,
    LearningActivity,
    LearningEventType,
    User,
    UserAchievement,
    XpEvent,
)
from app.timeutil import utcnow

# XP table (documented; tuned for real learning, not meaningless clicks)
XP_AMOUNTS: dict[str, int] = {
    "word_learned": 2,
    "word_reviewed": 1,
    "quiz_completed": 5,
    "reading_completed": 8,
    "writing_submitted": 10,
    "lesson_completed": 15,
    "daily_goal_met": 10,
    "assessment_completed": 20,
    "achievement": 0,
}

# actions that count toward the daily goal
MEANINGFUL_EVENTS: set[LearningEventType] = {
    LearningEventType.QUIZ_ANSWERED,
    LearningEventType.QUIZ_COMPLETED,
    LearningEventType.READING_COMPLETED,
    LearningEventType.WRITING_SUBMITTED,
    LearningEventType.WORD_REVIEWED,
    LearningEventType.WORD_LEARNED,
    LearningEventType.LESSON_COMPLETED,
}


async def _today(session: AsyncSession, user: User) -> date:
    from app.models import UserSettings
    from app.timeutil import local_today

    tz = "UTC"
    cached = user.__dict__.get("settings")
    if cached is not None:
        tz = cached.timezone or "UTC"
    else:
        res = await session.execute(select(UserSettings).where(UserSettings.user_id == user.id))
        s = res.scalar_one_or_none()
        if s is not None:
            tz = s.timezone or "UTC"
    return local_today(tz)


async def grant_xp(session: AsyncSession, user: User, amount: int, reason: str, event_key: str, local_date: date | None = None) -> bool:
    """Idempotent XP grant. Returns True if applied."""
    if amount <= 0:
        return False
    ev = XpEvent(user_id=user.id, amount=amount, reason=reason, event_key=event_key, local_date=local_date or (await _today(session, user)), created_at=utcnow())
    try:
        async with session.begin_nested():
            session.add(ev)
            await session.flush()
    except IntegrityError:
        return False
    user.total_xp = (user.total_xp or 0) + amount
    await session.flush()
    return True


async def record_activity(
    session: AsyncSession,
    user: User,
    event_type: LearningEventType,
    *,
    event_key: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    payload: dict | None = None,
    local_date: date | None = None,
) -> LearningActivity | None:
    """Append learning event (idempotent). Updates daily goal + streak."""
    today = local_date or (await _today(session, user))
    act = LearningActivity(
        user_id=user.id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        payload_json=payload or {},
        occurred_at=utcnow(),
        local_date=today,
        event_key=event_key,
    )
    try:
        async with session.begin_nested():
            session.add(act)
            await session.flush()
    except IntegrityError:
        return None

    user.last_active_at = utcnow()
    user.last_activity_local_date = today

    if event_type in MEANINGFUL_EVENTS:
        goal = await get_or_create_daily_goal(session, user, today)
        goal.activities_done += 1
        _update_goal_met(goal)
        await _update_streak(session, user, today)
        await session.flush()
        await check_and_award_achievements(session, user)
    return act


def _update_goal_met(goal: DailyGoal) -> None:
    goal.goal_met = goal.activities_done >= goal.goal_target


async def get_or_create_daily_goal(session: AsyncSession, user: User, local_date: date) -> DailyGoal:
    res = await session.execute(select(DailyGoal).where(DailyGoal.user_id == user.id, DailyGoal.local_date == local_date))
    goal = res.scalar_one_or_none()
    if goal:
        return goal
    new_words_target = 5
    goal_target = 10
    from app.models import UserSettings

    sres = await session.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    s = sres.scalar_one_or_none()
    if s is not None:
        new_words_target = s.daily_new_words_goal
        goal_target = s.daily_goal_target
    goal = DailyGoal(
        user_id=user.id,
        local_date=local_date,
        new_words_target=new_words_target,
        goal_target=goal_target,
    )
    try:
        async with session.begin_nested():
            session.add(goal)
    except IntegrityError:
        # a concurrent request created today's row first
        res = await session.execute(select(DailyGoal).where(DailyGoal.user_id == user.id, DailyGoal.local_date == local_date))
        return res.scalar_one()
    return goal


async def bump_daily(
    session: AsyncSession,
    user: User,
    field_name: str,
    local_date: date | None = None,
    amount: int = 1,
) -> DailyGoal:
    today = local_date or (await _today(session, user))
    goal = await get_or_create_daily_goal(session, user, today)
    if field_name in {"new_words_done", "reviews_done", "lessons_done", "reading_done", "writing_done", "reviews_target"}:
        setattr(goal, field_name, getattr(goal, field_name) + amount)
    _update_goal_met(goal)
    await session.flush()
    return goal


async def _update_streak(session: AsyncSession, user: User, today: date) -> None:
    # compute consecutive days from LearningActivity to be safe
    res = await session.execute(
        select(LearningActivity.local_date)
        .where(LearningActivity.user_id == user.id, LearningActivity.event_type.in_(list(MEANINGFUL_EVENTS)))
        .group_by(LearningActivity.local_date)
        .order_by(LearningActivity.local_date.desc())
        .limit(400)
    )
    days = sorted({r[0] for r in res.all()}, reverse=True)
    streak = 0
    if days:
        # days sorted desc; check consecutive from today backwards
        expected = days[0]
        for d in days:
            if d == expected:
                streak += 1
                expected = expected - timedelta(days=1)
            elif d < expected:
                break
    user.current_streak = streak
    user.longest_streak = max(user.longest_streak or 0, streak)
    await session.flush()


# --------------------------------------------------------------------------
# Achievements (idempotent)
# --------------------------------------------------------------------------

SEED_ACHIEVEMENTS: list[dict] = [
    {"slug": "first_steps", "title": "First steps", "description": "Complete your first lesson", "icon": "🎬", "criteria_json": {"lessons_completed": 1}},
    {"slug": "first_word", "title": "First word", "description": "Learn your first word", "icon": "📝", "criteria_json": {"words_learned": 1}},
    {"slug": "streak_3", "title": "3-day streak", "description": "Practice 3 days in a row", "icon": "🔥", "criteria_json": {"streak": 3}},
    {"slug": "streak_7", "title": "7-day streak", "description": "Practice 7 days in a row", "icon": "🔥", "criteria_json": {"streak": 7}},
    {"slug": "streak_30", "title": "30-day streak", "description": "Practice 30 days in a row", "icon": "🌟", "criteria_json": {"streak": 30}},
    {"slug": "words_10", "title": "10 words", "description": "Learn 10 words", "icon": "📚", "criteria_json": {"words_learned": 10}},
    {"slug": "words_100", "title": "100 words", "description": "Learn 100 words", "icon": "📚", "criteria_json": {"words_learned": 100}},
    {"slug": "writer", "title": "First essay", "description": "Submit a writing task", "icon": "✍️", "criteria_json": {"writing_submitted": 1}},
    {"slug": "reader", "title": "First read", "description": "Complete a reading", "icon": "📖", "criteria_json": {"reading_completed": 1}},
]


async def check_and_award_achievements(session: AsyncSession, user: User) -> list[str]:
    """Award idempotently based on simple criteria. Returns newly awarded slugs."""
    awarded: list[str] = []
    res = await session.execute(select(Achievement))
    achievements = res.scalars().all()
    if not achievements:
        return awarded

    # gather metrics
    async def count_events(et: LearningEventType) -> int:
        r = await session.execute(select(func.count()).select_from(LearningActivity).where(LearningActivity.user_id == user.id, LearningActivity.event_type == et))
        return int(r.scalar_one())

    metrics = {
        "lessons_completed": await count_events(LearningEventType.LESSON_COMPLETED),
        "words_learned": await count_events(LearningEventType.WORD_LEARNED),
        "writing_submitted": await count_events(LearningEventType.WRITING_SUBMITTED),
        "reading_completed": await count_events(LearningEventType.READING_COMPLETED),
        "streak": user.current_streak or 0,
    }

    for ach in achievements:
        crit = ach.criteria_json or {}
        ok = all(metrics.get(k, 0) >= v for k, v in crit.items())
        if not ok:
            continue
        event_key = f"achievement:{user.id}:{ach.slug}"
        ua = UserAchievement(user_id=user.id, achievement_id=ach.id, awarded_at=utcnow(), event_key=event_key)
        try:
            async with session.begin_nested():
                session.add(ua)
                await session.flush()
        except IntegrityError:
            continue
        awarded.append(ach.slug)
    return awarded

