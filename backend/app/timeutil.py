"""Timezone helpers. User-local dates are computed with IANA zoneinfo.

Stored timestamps are naive UTC. We convert explicitly at boundaries.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def get_tz(name: str | None) -> tzinfo:
    if not name:
        return UTC
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def aware_utc(dt_naive: datetime) -> datetime:
    """Treat naive stored timestamp as UTC."""
    return dt_naive.replace(tzinfo=UTC)


def to_local(dt_naive_utc: datetime, tz_name: str | None) -> datetime:
    return aware_utc(dt_naive_utc).astimezone(get_tz(tz_name))


# re-exported for typing
__all__ = ["UTC", "get_tz", "utcnow", "aware_utc", "to_local", "local_date_of", "local_today", "local_datetime_to_utc", "parse_hhmm", "next_local_occurrence", "in_quiet_hours", "shift_out_of_quiet_hours", "timezone", "tzinfo"]


def local_date_of(dt_naive_utc: datetime, tz_name: str | None) -> date:
    return to_local(dt_naive_utc, tz_name).date()


def local_today(tz_name: str | None, now_utc: datetime | None = None) -> date:
    now = now_utc or utcnow()
    return local_date_of(now, tz_name)


def local_datetime_to_utc(tz_name: str | None, local_dt: datetime) -> datetime:
    """Convert a user-local naive datetime to naive UTC (handles DST folds sanely)."""
    tz = get_tz(tz_name)
    aware = local_dt.replace(tzinfo=tz)
    return aware.astimezone(UTC).replace(tzinfo=None)


def parse_hhmm(value: str, default: time = time(19, 0)) -> time:
    try:
        hh, mm = value.strip().split(":")
        h, m = int(hh), int(mm)
        if 0 <= h <= 23 and 0 <= m <= 59:
            return time(h, m)
    except (ValueError, AttributeError):
        pass
    return default


def next_local_occurrence(
    tz_name: str | None,
    time_local: str,
    days_of_week: list[int],
    from_utc: datetime,
    *,
    max_days_ahead: int = 370,
) -> datetime | None:
    """Next UTC (naive) moment >= from_utc matching local time + weekday (Mon=0).

    Recomputes local->UTC conversion per candidate date, which handles DST.
    Returns None if days_of_week empty.
    """
    if not days_of_week:
        return None
    tz = get_tz(tz_name)
    target = parse_hhmm(time_local)
    local_now = from_utc.replace(tzinfo=UTC).astimezone(tz)
    for add_days in range(0, max_days_ahead):
        day = (local_now.date() + timedelta(days=add_days))
        if day.weekday() not in days_of_week:
            continue
        candidate_local = datetime.combine(day, target)
        candidate_utc = candidate_local.replace(tzinfo=tz).astimezone(UTC).replace(tzinfo=None)
        if candidate_utc >= from_utc:
            return candidate_utc
    return None


def in_quiet_hours(
    tz_name: str | None,
    local_dt: datetime,
    quiet_start: str | None,
    quiet_end: str | None,
) -> bool:
    if not quiet_start or not quiet_end:
        return False
    start = parse_hhmm(quiet_start, time(22, 0))
    end = parse_hhmm(quiet_end, time(8, 0))
    now_t = local_dt.time()
    if start <= end:
        return start <= now_t < end
    # wraps midnight e.g. 22:00 -> 08:00
    return now_t >= start or now_t < end


def shift_out_of_quiet_hours(
    tz_name: str | None,
    scheduled_utc: datetime,
    quiet_start: str | None,
    quiet_end: str | None,
) -> datetime:
    """If scheduled local time is inside quiet hours, move to quiet_end local."""
    if not quiet_start or not quiet_end:
        return scheduled_utc
    tz = get_tz(tz_name)
    local = scheduled_utc.replace(tzinfo=UTC).astimezone(tz)
    if not in_quiet_hours(tz_name, local, quiet_start, quiet_end):
        return scheduled_utc
    end = parse_hhmm(quiet_end, time(8, 0))
    start = parse_hhmm(quiet_start, time(22, 0))
    end_date = local.date()
    if start > end and local.time() >= start:
        end_date = local.date() + timedelta(days=1)
    shifted_local = datetime.combine(end_date, end)
    return shifted_local.replace(tzinfo=tz).astimezone(UTC).replace(tzinfo=None)
