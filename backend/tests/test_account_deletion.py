"""Account deletion removes personal data; no orphans (SQLite FK + cascade)."""

from __future__ import annotations

from datetime import date

import sqlalchemy
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.models import (
    Base,
    LearningActivity,
    LearningEventType,
    ReminderPreference,
    User,
    UserSettings,
    UserVocabularyCard,
    VocabularyItem,
)
from app.timeutil import utcnow


async def test_delete_user_cascades() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _fk(c, _):  # type: ignore[no-untyped-def]
        cur = c.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with factory() as s:
        u = User(telegram_id=1, created_at=utcnow(), account_status="active", interface_language="en")
        s.add(u)
        await s.flush()
        uid = u.id
        s.add(UserSettings(user_id=uid))
        s.add(ReminderPreference(user_id=uid, enabled=True))
        item = VocabularyItem(key="hello", english="hello")
        s.add(item)
        await s.flush()
        s.add(UserVocabularyCard(user_id=uid, vocabulary_item_id=item.id, added_at=utcnow(), due_at=utcnow()))
        s.add(LearningActivity(user_id=uid, event_type=LearningEventType.WORD_REVIEWED, event_key="x", occurred_at=utcnow(), local_date=date.today()))
        await s.flush()
        await s.delete(u)
        await s.commit()

    async with factory() as s:
        for model in (UserSettings, ReminderPreference, UserVocabularyCard, LearningActivity):
            r = await s.execute(sqlalchemy.select(sqlalchemy.func.count()).select_from(model).where(model.user_id == uid))
            assert r.scalar_one() == 0, f"orphan in {model.__name__}"
    await engine.dispose()
