from __future__ import annotations

from datetime import datetime

from app.timeutil import (
    in_quiet_hours,
    local_datetime_to_utc,
    next_local_occurrence,
    shift_out_of_quiet_hours,
    to_local,
)


def test_next_local_occurrence_simple() -> None:
    # Monday 2026-01-05 10:00 UTC, target 19:00, all days
    start = datetime(2026, 1, 5, 10, 0, 0)
    nxt = next_local_occurrence("UTC", "19:00", [0, 1, 2, 3, 4, 5, 6], start)
    assert nxt == datetime(2026, 1, 5, 19, 0, 0)


def test_next_local_occurrence_skips_past() -> None:
    start = datetime(2026, 1, 5, 20, 0, 0)  # after 19:00
    nxt = next_local_occurrence("UTC", "19:00", [0, 1, 2, 3, 4, 5, 6], start)
    assert nxt == datetime(2026, 1, 6, 19, 0, 0)


def test_days_of_week_filter() -> None:
    start = datetime(2026, 1, 5, 10, 0, 0)  # Monday
    nxt = next_local_occurrence("UTC", "19:00", [2], start)  # Wednesday only
    assert nxt.weekday() == 2
    assert nxt == datetime(2026, 1, 7, 19, 0, 0)


def test_timezone_conversion() -> None:
    # 19:00 in Asia/Tashkent (UTC+5) == 14:00 UTC
    nxt = next_local_occurrence("Asia/Tashkent", "19:00", [0, 1, 2, 3, 4, 5, 6], datetime(2026, 1, 5, 0, 0, 0))
    assert nxt == datetime(2026, 1, 5, 14, 0, 0)


def test_dst_handling() -> None:
    # US Eastern: spring forward 2026-03-08. 09:00 local should map correctly per date.
    before = next_local_occurrence("America/New_York", "09:00", [0, 1, 2, 3, 4, 5, 6], datetime(2026, 3, 7, 0, 0, 0))
    # On 2026-03-07 EST UTC-5 → 14:00 UTC
    assert before == datetime(2026, 3, 7, 14, 0, 0)
    after = next_local_occurrence("America/New_York", "09:00", [0, 1, 2, 3, 4, 5, 6], datetime(2026, 3, 9, 0, 0, 0))
    # On 2026-03-09 EDT UTC-4 → 13:00 UTC
    assert after == datetime(2026, 3, 9, 13, 0, 0)


def test_local_datetime_to_utc() -> None:
    assert local_datetime_to_utc("Asia/Tashkent", datetime(2026, 1, 5, 19, 0, 0)) == datetime(2026, 1, 5, 14, 0, 0)


def test_to_local() -> None:
    local = to_local(datetime(2026, 1, 5, 14, 0, 0), "Asia/Tashkent")
    assert (local.hour, local.minute) == (19, 0)


def test_quiet_hours_wrap_midnight() -> None:
    tz = "UTC"
    assert in_quiet_hours(tz, datetime(2026, 1, 5, 23, 0), "22:00", "08:00")
    assert in_quiet_hours(tz, datetime(2026, 1, 5, 3, 0), "22:00", "08:00")
    assert not in_quiet_hours(tz, datetime(2026, 1, 5, 12, 0), "22:00", "08:00")
    assert not in_quiet_hours(tz, datetime(2026, 1, 5, 8, 0), "22:00", "08:00")


def test_quiet_hours_no_wrap() -> None:
    assert in_quiet_hours("UTC", datetime(2026, 1, 5, 13, 0), "12:00", "14:00")
    assert not in_quiet_hours("UTC", datetime(2026, 1, 5, 15, 0), "12:00", "14:00")


def test_shift_out_of_quiet_hours() -> None:
    sched = datetime(2026, 1, 5, 23, 30)  # inside quiet 22-08 UTC
    shifted = shift_out_of_quiet_hours("UTC", sched, "22:00", "08:00")
    assert shifted.hour == 8
    assert shifted.day == 6  # next morning
