"""Notifications & scheduler.

Reliability requirements (see docs/notifications.md):
- durable queue (notification_jobs table) — not in-memory only
- scheduling in USER-LOCAL time; conversion to UTC per candidate date (DST)
- quiet hours honored at scheduling AND re-checked at send time
- opt-in only; per-type toggles; pause; cancellation on settings change
- idempotency: UNIQUE idempotency_key; jobs inserted with ON-CONFLICT-style
  guard; stale states recovered
- retries with exponential backoff, bounded attempts
- Telegram 429 retry_after honored; 403 blocked-bot handled; user can unblock
- delivery ledger (notification_logs); anti-spam per-day cap
- recheck conditions at send time (not just at schedule time)

Sender is a Protocol; tests use FakeSender; production uses Telegram HTTP API.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.i18n import t
from app.models import (
    NotificationJob,
    NotificationLog,
    NotificationStatus,
    NotificationType,
    ReminderPreference,
    User,
    UserVocabularyCard,
)
from app.timeutil import (
    in_quiet_hours,
    next_local_occurrence,
    shift_out_of_quiet_hours,
    to_local,
    utcnow,
)

LEARNING_STREAK_HOURS = 36  # inactivity threshold

TYPE_TOGGLE: dict[NotificationType, str] = {
    NotificationType.DAILY_REMINDER: "daily_reminder",
    NotificationType.REVIEW_DUE: "review_due",
    NotificationType.GOAL_REMINDER: "goal_reminder",
    NotificationType.INACTIVITY: "inactivity",
    NotificationType.LESSON_INCOMPLETE: "lesson_incomplete",
    NotificationType.NEW_CONTENT: "new_content",
    NotificationType.MILESTONE: "milestone",
}


# --------------------------------------------------------------------------
# Sender protocol
# --------------------------------------------------------------------------


class TelegramSendError(Exception):
    def __init__(self, message: str, *, kind: str = "other", retry_after: float | None = None) -> None:
        super().__init__(message)
        self.kind = kind  # blocked|rate_limited|network|other
        self.retry_after = retry_after


@dataclass
class SentMessage:
    message_id: int | None


class NotificationSender(Protocol):
    async def send_message(self, chat_id: int, text: str) -> SentMessage: ...


class TelegramHttpSender:
    """Raw Telegram Bot API sender (no dispatcher needed in the worker)."""

    def __init__(self, bot_token: str, api_base: str = "https://api.telegram.org") -> None:
        self.bot_token = bot_token
        self.api_base = api_base.rstrip("/")

    async def send_message(self, chat_id: int, text: str) -> SentMessage:
        import httpx

        url = f"{self.api_base}/bot{self.bot_token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True})
        except httpx.HTTPError as exc:
            raise TelegramSendError(str(exc), kind="network") from exc
        if resp.status_code == 429:
            retry_after = None
            with contextlib.suppress(Exception):
                retry_after = float(resp.json().get("parameters", {}).get("retry_after", 0))
            raise TelegramSendError("rate limited", kind="rate_limited", retry_after=retry_after)
        if resp.status_code == 403:
            raise TelegramSendError("bot blocked by user", kind="blocked")
        if resp.status_code >= 400:
            raise TelegramSendError(f"telegram {resp.status_code}: {resp.text[:200]}", kind="other")
        data = resp.json()
        msg = data.get("result", {})
        return SentMessage(message_id=msg.get("message_id"))


# --------------------------------------------------------------------------
# Scheduling
# --------------------------------------------------------------------------


def is_type_enabled(pref: ReminderPreference, ntype: NotificationType) -> bool:
    if not pref.enabled:
        return False
    toggle = TYPE_TOGGLE.get(ntype)
    return bool(getattr(pref, toggle, True)) if toggle else True


def _not_paused(pref: ReminderPreference, at_utc: datetime) -> bool:
    return not (pref.pause_until and pref.pause_until > at_utc)


async def enqueue_job(
    session: AsyncSession,
    *,
    user_id: int,
    ntype: NotificationType,
    scheduled_at_utc: datetime,
    idempotency_key: str,
    payload: dict | None = None,
    telegram_chat_id: int | None = None,
    max_attempts: int | None = None,
) -> NotificationJob | None:
    job = NotificationJob(
        user_id=user_id,
        type=ntype,
        scheduled_at_utc=scheduled_at_utc,
        status=NotificationStatus.SCHEDULED,
        attempts=0,
        max_attempts=max_attempts if max_attempts is not None else get_settings().notification_max_attempts,
        payload_json=payload or {},
        idempotency_key=idempotency_key,
        telegram_chat_id=telegram_chat_id,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    try:
        async with session.begin_nested():
            session.add(job)
            await session.flush()
    except IntegrityError:
        return None
    return job


async def cancel_user_jobs(
    session: AsyncSession,
    user_id: int,
    *,
    ntype: NotificationType | None = None,
    reason: str = "settings_changed",
    only_future: bool = True,
) -> int:
    """Cancel scheduled jobs (e.g., on preference change). Returns count."""
    now = utcnow()
    stmt = select(NotificationJob).where(NotificationJob.user_id == user_id, NotificationJob.status == NotificationStatus.SCHEDULED)
    if ntype is not None:
        stmt = stmt.where(NotificationJob.type == ntype)
    if only_future:
        stmt = stmt.where(NotificationJob.scheduled_at_utc >= now)
    res = await session.execute(stmt)
    jobs = res.scalars().all()
    for job in jobs:
        job.status = NotificationStatus.CANCELLED
        job.cancelled_reason = reason
        job.updated_at = utcnow()
        # release idempotency key so a corrected reschedule can re-insert
        if not job.idempotency_key.endswith(f":cancelled:{job.id}"):
            job.idempotency_key = f"{job.idempotency_key}:cancelled:{job.id}"
    await session.flush()
    return len(jobs)


async def reschedule_user_reminders(session: AsyncSession, user: User, pref: ReminderPreference, *, days_ahead: int = 2) -> int:
    """Cancel stale jobs and regenerate upcoming reminders per current prefs."""
    await cancel_user_jobs(session, user.id, reason="reschedule")
    if not pref.enabled or user.account_status != "active" or user.blocked_by_user:
        return 0
    created = 0
    now = utcnow()
    tz = pref.timezone or "UTC"
    days = list(pref.days_of_week or [])

    # daily reminder + review + goal + lesson... generate per matching day
    for type_key, flag in (
        (NotificationType.DAILY_REMINDER, pref.daily_reminder),
        (NotificationType.REVIEW_DUE, pref.review_due),
        (NotificationType.GOAL_REMINDER, pref.goal_reminder),
    ):
        if not flag:
            continue
        cursor = now
        for _ in range(days_ahead * 8):  # bound iterations
            nxt = next_local_occurrence(tz, pref.reminder_time_local, days, cursor)
            if nxt is None:
                break
            # horizon
            if nxt > now + timedelta(days=days_ahead):
                break
            local_date = to_local(nxt, tz).date().isoformat()
            shifted = shift_out_of_quiet_hours(tz, nxt, pref.quiet_start_local, pref.quiet_end_local)
            key = f"{type_key.value}:{user.id}:{local_date}"
            due_count = None
            if type_key == NotificationType.REVIEW_DUE:
                due_count = await count_due_reviews(session, user.id, shifted)
                if due_count <= 0:
                    cursor = nxt + timedelta(minutes=1)
                    continue
            if _not_paused(pref, shifted) and await enqueue_job(
                session, user_id=user.id, ntype=type_key, scheduled_at_utc=shifted,
                idempotency_key=key, payload={"local_date": local_date}, telegram_chat_id=user.telegram_id,
            ):
                created += 1
            cursor = nxt + timedelta(minutes=1)
    return created


async def schedule_inactivity(session: AsyncSession, user: User, pref: ReminderPreference) -> NotificationJob | None:
    if not is_type_enabled(pref, NotificationType.INACTIVITY):
        return None
    last = user.last_active_at or user.created_at
    send_at = last + timedelta(hours=LEARNING_STREAK_HOURS)
    now = utcnow()
    if send_at < now:
        send_at = now + timedelta(hours=1)
    tz = pref.timezone or "UTC"
    send_at = shift_out_of_quiet_hours(tz, send_at, pref.quiet_start_local, pref.quiet_end_local)
    local_date = to_local(send_at, tz).date().isoformat()
    key = f"inactivity:{user.id}:{local_date}"
    return await enqueue_job(session, user_id=user.id, ntype=NotificationType.INACTIVITY, scheduled_at_utc=send_at, idempotency_key=key, telegram_chat_id=user.telegram_id)


async def count_due_reviews(session: AsyncSession, user_id: int, at_utc: datetime) -> int:
    res = await session.execute(select(func.count()).select_from(UserVocabularyCard).where(UserVocabularyCard.user_id == user_id, UserVocabularyCard.due_at <= at_utc))
    return int(res.scalar_one())


async def count_sent_today(session: AsyncSession, user_id: int, tz_name: str) -> int:
    now_local = to_local(utcnow(), tz_name)
    day_start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    from app.timeutil import local_datetime_to_utc

    start_utc = local_datetime_to_utc(tz_name, day_start_local)
    res = await session.execute(
        select(func.count()).select_from(NotificationLog).where(NotificationLog.user_id == user_id, NotificationLog.success.is_(True), NotificationLog.created_at >= start_utc)
    )
    return int(res.scalar_one())


# --------------------------------------------------------------------------
# Message rendering
# --------------------------------------------------------------------------


def render_message(ntype: NotificationType, lang: str, payload: dict) -> str:
    key = {
        NotificationType.DAILY_REMINDER: "notif_daily",
        NotificationType.REVIEW_DUE: "notif_review",
        NotificationType.GOAL_REMINDER: "notif_goal",
        NotificationType.INACTIVITY: "notif_inactivity",
        NotificationType.LESSON_INCOMPLETE: "notif_lesson",
        NotificationType.NEW_CONTENT: "notif_new_content",
        NotificationType.MILESTONE: "notif_milestone",
    }[ntype]
    return t(lang, key, **payload)


# --------------------------------------------------------------------------
# Scheduler run
# --------------------------------------------------------------------------


async def recover_stuck_jobs(session: AsyncSession, *, lease_seconds: int = 300) -> int:
    """Reset SENDING jobs whose lease expired (worker crash recovery)."""
    cutoff = utcnow() - timedelta(seconds=lease_seconds)
    res = await session.execute(select(NotificationJob).where(NotificationJob.status == NotificationStatus.SENDING, NotificationJob.updated_at < cutoff))
    jobs = res.scalars().all()
    for job in jobs:
        job.status = NotificationStatus.SCHEDULED
        job.updated_at = utcnow()
    await session.flush()
    return len(jobs)


async def run_due_jobs(session: AsyncSession, sender: NotificationSender, *, batch_size: int | None = None, now: datetime | None = None) -> dict:
    """Send due jobs. Returns counters. Safe to run repeatedly (idempotent)."""
    settings = get_settings()
    now = now or utcnow()
    limit = batch_size or settings.notification_batch_size

    await recover_stuck_jobs(session)

    # due = scheduled time passed AND (no retry scheduled or retry time passed)
    res = await session.execute(
        select(NotificationJob)
        .where(
            NotificationJob.status == NotificationStatus.SCHEDULED,
            NotificationJob.scheduled_at_utc <= now,
            (NotificationJob.next_retry_at_utc.is_(None)) | (NotificationJob.next_retry_at_utc <= now),
        )
        .order_by(NotificationJob.scheduled_at_utc)
        .limit(limit)
    )
    jobs = res.scalars().all()

    stats = {"picked": len(jobs), "sent": 0, "failed": 0, "cancelled": 0, "retried": 0}

    for job in jobs:
        # recheck user + preference at send time
        ures = await session.execute(select(User).where(User.id == job.user_id))
        user = ures.scalar_one_or_none()
        if user is None or user.account_status != "active" or user.blocked_by_user:
            job.status = NotificationStatus.CANCELLED
            job.cancelled_reason = "user_inactive_or_blocked"
            job.updated_at = utcnow()
            stats["cancelled"] += 1
            continue

        pref_res = await session.execute(select(ReminderPreference).where(ReminderPreference.user_id == user.id))
        pref = pref_res.scalar_one_or_none()
        tz = (pref.timezone if pref else None) or (user.settings.timezone if user.settings else "UTC") or "UTC"

        # recheck enabled + type toggle + pause
        if pref is not None and not is_type_enabled(pref, job.type):
            job.status = NotificationStatus.CANCELLED
            job.cancelled_reason = "type_disabled"
            job.updated_at = utcnow()
            stats["cancelled"] += 1
            continue
        if pref is not None and not _not_paused(pref, now):
            # keep scheduled but don't send now; try later
            job.next_retry_at_utc = pref.pause_until
            job.updated_at = utcnow()
            stats["retried"] += 1
            continue

        # quiet hours re-check at send time
        local = to_local(now, tz)
        if pref is not None and in_quiet_hours(tz, local, pref.quiet_start_local, pref.quiet_end_local):
            shifted = shift_out_of_quiet_hours(tz, now, pref.quiet_start_local, pref.quiet_end_local)
            job.next_retry_at_utc = max(shifted, now + timedelta(minutes=1))
            job.updated_at = utcnow()
            stats["retried"] += 1
            continue

        # anti-spam per-day cap
        max_per_day = pref.max_per_day if pref else 2
        if await count_sent_today(session, user.id, tz) >= max_per_day:
            job.next_retry_at_utc = _next_day_quiet_safe(tz, now, pref)
            job.updated_at = utcnow()
            stats["retried"] += 1
            continue

        # recheck dynamic condition for review reminder
        payload = dict(job.payload_json or {})
        if job.type == NotificationType.REVIEW_DUE:
            due = await count_due_reviews(session, user.id, now)
            if due <= 0:
                job.status = NotificationStatus.CANCELLED
                job.cancelled_reason = "no_due_reviews"
                job.updated_at = utcnow()
                stats["cancelled"] += 1
                continue
            payload["due"] = due
        elif job.type == NotificationType.GOAL_REMINDER:
            payload.setdefault("done", 0)
            payload.setdefault("target", 10)

        chat_id = job.telegram_chat_id or user.telegram_id
        text = render_message(job.type, user.interface_language, payload)

        job.status = NotificationStatus.SENDING
        job.attempts += 1
        job.updated_at = utcnow()
        await session.flush()

        try:
            sent = await sender.send_message(chat_id, text)
        except TelegramSendError as exc:
            job.last_error = str(exc)[:500]
            job.updated_at = utcnow()
            if exc.kind == "blocked":
                user.blocked_by_user = True
                pref_enabled_clear = True
                if pref is not None and pref_enabled_clear:
                    pref.enabled = False
                job.status = NotificationStatus.CANCELLED
                job.cancelled_reason = "bot_blocked"
                await cancel_user_jobs(session, user.id, reason="bot_blocked")
                _log(session, job, user.id, success=False, error=str(exc))
                stats["cancelled"] += 1
            elif exc.kind == "rate_limited":
                wait = exc.retry_after or settings.notification_retry_base_seconds
                _schedule_retry(job, settings, extra_wait=wait)
                _log(session, job, user.id, success=False, error=str(exc))
                stats["retried"] += 1
            else:
                if job.attempts >= job.max_attempts:
                    job.status = NotificationStatus.FAILED
                    _log(session, job, user.id, success=False, error=str(exc))
                    stats["failed"] += 1
                else:
                    _schedule_retry(job, settings)
                    _log(session, job, user.id, success=False, error=str(exc))
                    stats["retried"] += 1
            continue
        except Exception as exc:  # noqa: BLE001
            job.last_error = str(exc)[:500]
            job.updated_at = utcnow()
            if job.attempts >= job.max_attempts:
                job.status = NotificationStatus.FAILED
                _log(session, job, user.id, success=False, error=str(exc))
                stats["failed"] += 1
            else:
                _schedule_retry(job, settings)
                _log(session, job, user.id, success=False, error=str(exc))
                stats["retried"] += 1
            continue

        job.status = NotificationStatus.SENT
        job.sent_at = utcnow()
        job.updated_at = utcnow()
        _log(session, job, user.id, success=True, message_id=sent.message_id)
        stats["sent"] += 1

    await session.flush()
    return stats


def _schedule_retry(job: NotificationJob, settings, *, extra_wait: float = 0.0) -> None:
    backoff = settings.notification_retry_base_seconds * (2 ** max(0, job.attempts - 1))
    wait = max(backoff, extra_wait)
    job.status = NotificationStatus.SCHEDULED
    job.next_retry_at_utc = utcnow() + timedelta(seconds=wait)
    job.updated_at = utcnow()


def _next_day_quiet_safe(tz_name: str, now: datetime, pref: ReminderPreference | None) -> datetime:
    local = to_local(now, tz_name)
    tomorrow = (local + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    from app.timeutil import local_datetime_to_utc

    return local_datetime_to_utc(tz_name, tomorrow.replace(tzinfo=None))


def _log(session: AsyncSession, job: NotificationJob, user_id: int, *, success: bool, error: str | None = None, message_id: int | None = None) -> None:
    session.add(NotificationLog(job_id=job.id, user_id=user_id, type=job.type, success=success, error=error, telegram_message_id=message_id, created_at=utcnow()))

