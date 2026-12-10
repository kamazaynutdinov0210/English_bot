"""Achievements awarding + transactional content import."""

from __future__ import annotations

from sqlalchemy import select

from app.models import Achievement, User, UserAchievement, UserSettings
from app.services.engagement import LearningEventType, check_and_award_achievements, record_activity
from app.timeutil import utcnow


async def _user(session) -> User:
    u = User(telegram_id=555, created_at=utcnow(), account_status="active", interface_language="en")
    session.add(u)
    await session.flush()
    session.add(UserSettings(user_id=u.id))
    await session.flush()
    await session.refresh(u)
    return u


async def test_achievement_awarded_idempotently(db_session) -> None:
    session = db_session
    session.add(Achievement(slug="first_word", title="First word", criteria_json={"words_learned": 1}))
    await session.flush()
    u = await _user(session)
    await record_activity(session, u, LearningEventType.WORD_LEARNED, event_key="wl1")
    n1 = len((await session.execute(select(UserAchievement))).scalars().all())
    await record_activity(session, u, LearningEventType.WORD_LEARNED, event_key="wl1")
    n2 = len((await session.execute(select(UserAchievement))).scalars().all())
    assert n1 == 1 and n2 == 1
    await check_and_award_achievements(session, u)
    n3 = len((await session.execute(select(UserAchievement))).scalars().all())
    assert n3 == 1
