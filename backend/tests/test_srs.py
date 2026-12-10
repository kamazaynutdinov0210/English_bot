from __future__ import annotations

from datetime import datetime

from app.models import CardState, Grade
from app.services.vocab_srs import EASE_MIN, normalize_word, schedule, schedule_card

NOW = datetime(2026, 1, 1, 12, 0, 0)


def test_new_good_first_interval() -> None:
    r = schedule(repetitions=0, ease_factor=2.5, interval_days=0, grade=Grade.GOOD, now=NOW)
    assert r.success
    assert r.snapshot.interval_days == 1.0
    assert r.snapshot.repetitions == 1
    assert r.snapshot.state == CardState.REVIEW


def test_good_second_interval_six() -> None:
    r = schedule(repetitions=1, ease_factor=2.5, interval_days=1, grade=Grade.GOOD, now=NOW)
    assert r.snapshot.interval_days == 6.0


def test_good_growth_by_ease() -> None:
    r = schedule(repetitions=2, ease_factor=2.5, interval_days=6, grade=Grade.GOOD, now=NOW)
    assert r.snapshot.interval_days == 15.0  # round(6*2.5)


def test_again_resets_and_penalizes() -> None:
    r = schedule(repetitions=3, ease_factor=2.5, interval_days=10, grade=Grade.AGAIN, now=NOW)
    assert not r.success
    assert r.snapshot.repetitions == 0
    assert r.snapshot.interval_days == 0.0
    assert r.snapshot.ease_factor == 2.3
    assert r.snapshot.state == CardState.LEARNING
    assert r.snapshot.lapses == 1
    assert r.snapshot.due_at > NOW


def test_hard_reduces_interval_and_ease() -> None:
    r = schedule(repetitions=2, ease_factor=2.5, interval_days=10, grade=Grade.HARD, now=NOW)
    assert r.snapshot.ease_factor == 2.35
    assert r.snapshot.interval_days == 12.0  # round(10*1.2)
    assert r.snapshot.repetitions == 3


def test_easy_increases_interval_and_ease() -> None:
    r = schedule(repetitions=2, ease_factor=2.5, interval_days=10, grade=Grade.EASY, now=NOW)
    assert r.snapshot.ease_factor == 2.65
    assert r.snapshot.interval_days == round(10 * 2.65 * 1.3)  # 34
    assert r.snapshot.repetitions == 3


def test_ease_floor() -> None:
    ef = 1.3
    for _ in range(10):
        r = schedule(repetitions=0, ease_factor=ef, interval_days=1, grade=Grade.AGAIN, now=NOW)
        ef = r.snapshot.ease_factor
    assert ef == EASE_MIN


# --- FSRS-style scheduler (Phase 3) ---


def test_fsrs_first_success_good_interval() -> None:
    r = schedule_card(algorithm="fsrs", repetitions=0, ease_factor=0.6, interval_days=0, grade=Grade.GOOD, now=NOW)
    assert r.success
    assert r.snapshot.state == CardState.REVIEW
    assert r.snapshot.interval_days == 1.5  # initial stability 1.0 * multiplier(good=1.5)
    assert r.snapshot.repetitions == 1


def test_fsrs_first_success_easy_interval() -> None:
    r = schedule_card(algorithm="fsrs", repetitions=0, ease_factor=0.6, interval_days=0, grade=Grade.EASY, now=NOW)
    assert r.snapshot.interval_days == 2.5  # initial stability 1.0 * multiplier(easy=2.5)


def test_fsrs_success_grows_by_stability_times_multiplier() -> None:
    r = schedule_card(algorithm="fsrs", repetitions=2, ease_factor=0.6, interval_days=30, grade=Grade.GOOD, now=NOW)
    assert r.success
    assert r.snapshot.interval_days == 45.0  # stability 30 * multiplier(good=1.5)
    assert r.snapshot.repetitions == 3
    # 3 reps + interval >= 21 -> learned state
    assert r.snapshot.state == CardState.LEARNED


def test_fsrs_again_lapses_to_learning() -> None:
    r = schedule_card(algorithm="fsrs", repetitions=2, ease_factor=0.6, interval_days=10, grade=Grade.AGAIN, now=NOW, lapses=1)
    assert not r.success
    assert r.snapshot.state == CardState.LEARNING
    assert r.snapshot.interval_days == 0.0
    assert r.snapshot.repetitions == 0
    assert r.snapshot.lapses == 2
    assert r.snapshot.due_at > NOW


def test_schedule_card_sm2_dispatch_default_behavior() -> None:
    r = schedule_card(algorithm="sm2", repetitions=0, ease_factor=2.5, interval_days=0, grade=Grade.GOOD, now=NOW)
    assert r.snapshot.interval_days == 1.0  # unchanged SM-2 behavior


def test_learned_not_after_one_success() -> None:
    r = schedule(repetitions=0, ease_factor=2.5, interval_days=0, grade=Grade.EASY, now=NOW)
    assert r.snapshot.state != CardState.LEARNED


def test_learned_requires_reps_and_interval() -> None:
    r = schedule(repetitions=2, ease_factor=2.5, interval_days=15, grade=Grade.GOOD, now=NOW)
    # reps->3, interval=round(15*2.5)=38 >=21 and reps>=3
    assert r.snapshot.state == CardState.LEARNED
    assert r.snapshot.repetitions >= 3


def test_totals_and_review_counts() -> None:
    r = schedule(repetitions=0, ease_factor=2.5, interval_days=0, grade=Grade.GOOD, now=NOW, total_reviews=5, total_correct=3, lapses=1)
    assert r.snapshot.total_reviews == 6
    assert r.snapshot.total_correct == 4
    assert r.snapshot.lapses == 1


def test_due_at_moves_forward() -> None:
    r = schedule(repetitions=0, ease_factor=2.5, interval_days=0, grade=Grade.GOOD, now=NOW)
    assert r.snapshot.due_at > NOW


def test_normalize_word() -> None:
    assert normalize_word("  Hello   World ") == "hello world"
    assert normalize_word("GO") == "go"
