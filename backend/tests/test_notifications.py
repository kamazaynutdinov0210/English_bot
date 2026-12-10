from __future__ import annotations

from datetime import timedelta

from app.models import NotificationStatus, NotificationType, ReminderPreference, User
from app.services.notifications import (
    TelegramSendError,
    cancel_user_jobs,
    enqueue_job,
    reschedule_user_reminders,
    run_due_jobs,
)
from app.timeutil import utcnow


class FakeSender:
    def __init__(self, *, fail_with: TelegramSendError | None = None) -> None:
        self.sent: list[tuple[int, str]] = []
        self.fail_with = fail_with

    async def send_message(self, chat_id: int, text: str):
        if self.fail_with:
            raise self.fail_with
        self.sent.append((chat_id, text))
        from app.services.notifications import SentMessage

        return SentMessage(message_id=len(self.sent))


async def _make_user(session, telegram_id=1) -> User:
    u = User(telegram_id=telegram_id, interface_language="en", created_at=utcnow(), account_status="active")
    session.add(u)
    await session.flush()
    from app.models import LearnerProfile, ReminderPreference, UserSettings

    session.add(UserSettings(user_id=u.id))
    session.add(LearnerProfile(user_id=u.id))
    session.add(ReminderPreference(user_id=u.id, enabled=True, timezone="UTC", max_per_day=10, reminder_time_local="19:00"))
    await session.flush()
    return u


async def test_enqueue_idempotent(db_session) -> None:
    u = await _make_user(db_session)
    key = "daily_reminder:1:2026-01-05"
    j1 = await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() - timedelta(minutes=1), idempotency_key=key)
    j2 = await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() - timedelta(minutes=1), idempotency_key=key)
    assert j1 is not None
    assert j2 is None  # duplicate key rejected


async def test_run_due_sends_once_and_ledgers(db_session) -> None:
    u = await _make_user(db_session)
    await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() - timedelta(minutes=1), idempotency_key="k1", telegram_chat_id=u.telegram_id, payload={"due": 3})
    sender = FakeSender()
    stats1 = await run_due_jobs(db_session, sender)
    stats2 = await run_due_jobs(db_session, sender)  # second run: nothing left
    assert stats1["sent"] == 1
    assert stats2["picked"] == 0
    assert len(sender.sent) == 1
    # ledger
    from sqlalchemy import select

    from app.models import NotificationLog

    logs = (await db_session.execute(select(NotificationLog))).scalars().all()
    assert len(logs) == 1 and logs[0].success


async def test_disabled_pref_cancels(db_session) -> None:
    u = await _make_user(db_session)
    await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() - timedelta(minutes=1), idempotency_key="k1", telegram_chat_id=u.telegram_id)
    from sqlalchemy import select

    pref = (await db_session.execute(select(ReminderPreference).where(ReminderPreference.user_id == u.id))).scalar_one()
    pref.enabled = False
    sender = FakeSender()
    stats = await run_due_jobs(db_session, sender)
    assert stats["cancelled"] == 1
    assert not sender.sent


async def test_blocked_bot_marks_user(db_session) -> None:
    u = await _make_user(db_session)
    await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() - timedelta(minutes=1), idempotency_key="k1", telegram_chat_id=u.telegram_id)
    sender = FakeSender(fail_with=TelegramSendError("blocked", kind="blocked"))
    await run_due_jobs(db_session, sender)
    assert u.blocked_by_user is True
    from sqlalchemy import select

    pref = (await db_session.execute(select(ReminderPreference).where(ReminderPreference.user_id == u.id))).scalar_one()
    assert pref.enabled is False


async def test_retry_with_backoff_then_failed(db_session) -> None:
    u = await _make_user(db_session)
    await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() - timedelta(minutes=1), idempotency_key="k1", telegram_chat_id=u.telegram_id, max_attempts=2)
    sender = FakeSender(fail_with=TelegramSendError("boom", kind="other"))
    s1 = await run_due_jobs(db_session, sender, now=utcnow())
    assert s1["retried"] == 1
    # second attempt at retry time
    from sqlalchemy import select

    from app.models import NotificationJob

    job = (await db_session.execute(select(NotificationJob))).scalar_one()
    future = job.next_retry_at_utc + timedelta(seconds=1)
    s2 = await run_due_jobs(db_session, sender, now=future)
    assert s2["failed"] == 1
    job = (await db_session.execute(select(NotificationJob))).scalar_one()
    assert job.status == NotificationStatus.FAILED
    assert job.attempts == 2


async def test_rate_limited_retry_after(db_session) -> None:
    u = await _make_user(db_session)
    await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() - timedelta(minutes=1), idempotency_key="k1", telegram_chat_id=u.telegram_id, max_attempts=5)
    sender = FakeSender(fail_with=TelegramSendError("429", kind="rate_limited", retry_after=30))
    stats = await run_due_jobs(db_session, sender)
    assert stats["retried"] == 1
    from sqlalchemy import select

    from app.models import NotificationJob

    job = (await db_session.execute(select(NotificationJob))).scalar_one()
    assert job.status == NotificationStatus.SCHEDULED
    assert job.next_retry_at_utc is not None


async def test_cancel_on_settings_change(db_session) -> None:
    u = await _make_user(db_session)
    await enqueue_job(db_session, user_id=u.id, ntype=NotificationType.DAILY_REMINDER, scheduled_at_utc=utcnow() + timedelta(hours=1), idempotency_key="k1", telegram_chat_id=u.telegram_id)
    n = await cancel_user_jobs(db_session, u.id, reason="settings_changed")
    assert n == 1
    sender = FakeSender()
    stats = await run_due_jobs(db_session, sender, now=utcnow() + timedelta(hours=2))
    assert stats["picked"] == 0


async def test_reschedule_generates_daily(db_session) -> None:
    u = await _make_user(db_session)
    from sqlalchemy import select

    pref = (await db_session.execute(select(ReminderPreference).where(ReminderPreference.user_id == u.id))).scalar_one()
    pref.enabled = True
    pref.daily_reminder = True
    pref.review_due = False
    pref.goal_reminder = False
    n = await reschedule_user_reminders(db_session, u, pref)
    assert n >= 1
    # idempotent reschedule: no duplicates
    n2 = await reschedule_user_reminders(db_session, u, pref)
    assert n2 >= 1  # regenerated after cancelling previous
