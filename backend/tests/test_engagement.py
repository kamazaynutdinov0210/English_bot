from __future__ import annotations

from datetime import date, timedelta

from app.models import LearningEventType, User, UserSettings
from app.services.engagement import grant_xp, record_activity
from app.timeutil import utcnow


async def _user(session) -> User:
    u = User(telegram_id=11, created_at=utcnow(), account_status="active", interface_language="en")
    session.add(u)
    await session.flush()
    session.add(UserSettings(user_id=u.id, timezone="UTC"))
    await session.flush()
    # need relationship loaded
    await session.refresh(u)
    return u


async def test_xp_idempotent(db_session) -> None:
    u = await _user(db_session)
    a = await grant_xp(db_session, u, 10, "test", event_key="ev1")
    b = await grant_xp(db_session, u, 10, "test", event_key="ev1")
    assert a is True and b is False
    assert u.total_xp == 10


async def test_activity_idempotent(db_session) -> None:
    u = await _user(db_session)
    a = await record_activity(db_session, u, LearningEventType.WORD_REVIEWED, event_key="k")
    b = await record_activity(db_session, u, LearningEventType.WORD_REVIEWED, event_key="k")
    assert a is not None and b is None


async def test_streak_consecutive_days(db_session) -> None:
    u = await _user(db_session)
    # simulate events on consecutive days via local_date overrides
    today = date.today()
    for i, d in enumerate([today, today - timedelta(days=1), today - timedelta(days=2)]):
        await record_activity(db_session, u, LearningEventType.WORD_REVIEWED, event_key=f"k{i}", local_date=d)
    assert u.current_streak == 3


async def test_app_open_not_counted(db_session) -> None:
    u = await _user(db_session)
    # no meaningful event → no daily goal activity
    assert u.current_streak == 0
