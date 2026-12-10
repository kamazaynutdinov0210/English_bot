"""Spaced Repetition System — *simplified SM-2*, implemented from scratch, plus *FSRS-style* scheduler.

Honesty notes:
- SM-2 variant is documented, testable, and honest about being a simplified SM-2.
- FSRS-style scheduler is a simplified FSRS-family implementation (stability/difficulty-based);
  it is NOT the trained FSRS-6 model. It is selectable via `srs_algorithm` (config) / `schedule_card`.

Honesty note: this is *not* FSRS. It is a documented, testable variant of the
classic SM-2 scheduling idea. Starting values: ease=2.5, interval=0, reps=0.

Grades (user self-rating after seeing the answer):
    again → not recalled          (failure; schedule short retry)
    hard  → recalled with effort  (success, smaller interval, ease down)
    good  → recalled              (classic SM-2 interval growth)
    easy  → recalled effortlessly (success, bigger interval, ease up)

Rules (all tested in tests/test_srs.py):
- EASE_FACTOR bounds: [1.3, +inf), start 2.5.
- again: repetitions=0, interval=0, due=now+retry_minutes,
         ease-=0.20, state=learning, lapses+=1.
- hard : repetitions+=1, ease-=0.15,
         interval: reps==0→1d, reps==1→3d, else round(interval*1.2, min 1).
- good : repetitions+=1, ease unchanged,
         classic SM-2: reps==0→1d, reps==1→6d, else round(interval*ease, min 1).
- easy : repetitions+=1, ease+=0.15,
         reps==0→2d, reps==1→6d, else round(interval*ease*1.3, min 1).
- due_at = now + interval_days.
- state: LEARNING if interval==0; LEARNED if repetitions>=3 and interval_days>=21;
         else REVIEW. ('learned' is a transparent label, never claimed after one success.)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.models import CardState, Grade

EASE_MIN = 1.3
EASE_START = 2.5
LEARNED_MIN_REPETITIONS = 3
LEARNED_MIN_INTERVAL_DAYS = 21.0

# --- FSRS-style scheduler (Phase 3) ---
FSRS_SUCCESS_MULTIPLIERS: dict[Grade, float] = {Grade.EASY: 2.5, Grade.GOOD: 1.5, Grade.HARD: 1.0}
FSRS_INITIAL_STABILITY_DAYS = 1.0
FSRS_MAX_INTERVAL_DAYS = 365.0


@dataclass
class SrsSnapshot:
    state: CardState
    ease_factor: float
    interval_days: float
    repetitions: int
    due_at: datetime
    last_reviewed_at: datetime
    last_grade: Grade
    total_reviews: int
    total_correct: int
    lapses: int
    learned_at: datetime | None


@dataclass
class SchedulingResult:
    success: bool
    snapshot: SrsSnapshot
    # what happened, for ReviewEvent rows
    prev_interval_days: float
    next_interval_days: float
    ease_before: float
    ease_after: float


def _clamp_ease(ef: float) -> float:
    return max(EASE_MIN, round(ef, 4))


def schedule(
    *,
    repetitions: int,
    ease_factor: float,
    interval_days: float,
    grade: Grade,
    now: datetime,
    total_reviews: int = 0,
    total_correct: int = 0,
    lapses: int = 0,
    learned_at: datetime | None = None,
    prev_state: CardState = CardState.NEW,
    retry_minutes_again: int = 10,
) -> SchedulingResult:
    prev_interval = interval_days
    ease_before = ease_factor

    if grade == Grade.AGAIN:
        new_ease = _clamp_ease(ease_factor - 0.20)
        new_interval = 0.0
        new_reps = 0
        due_at = now + timedelta(minutes=retry_minutes_again)
        state = CardState.LEARNING
        success = False
        new_lapses = lapses + 1
        new_learned_at = None  # a lapse clears learned status
    else:
        success = True
        if grade == Grade.HARD:
            new_ease = _clamp_ease(ease_factor - 0.15)
            if repetitions == 0:
                new_interval = 1.0
            elif repetitions == 1:
                new_interval = 3.0
            else:
                new_interval = max(1.0, round(interval_days * 1.2))
        elif grade == Grade.GOOD:
            new_ease = _clamp_ease(ease_factor)
            if repetitions == 0:
                new_interval = 1.0
            elif repetitions == 1:
                new_interval = 6.0
            else:
                new_interval = max(1.0, round(interval_days * new_ease))
        else:  # EASY
            new_ease = _clamp_ease(ease_factor + 0.15)
            if repetitions == 0:
                new_interval = 2.0
            elif repetitions == 1:
                new_interval = 6.0
            else:
                new_interval = max(1.0, round(interval_days * new_ease * 1.3))
        new_reps = repetitions + 1
        due_at = now + timedelta(days=new_interval)
        new_lapses = lapses
        if new_reps >= LEARNED_MIN_REPETITIONS and new_interval >= LEARNED_MIN_INTERVAL_DAYS:
            state = CardState.LEARNED
            new_learned_at = learned_at or now
        else:
            state = CardState.REVIEW
            new_learned_at = None

    snapshot = SrsSnapshot(
        state=state,
        ease_factor=new_ease,
        interval_days=new_interval,
        repetitions=new_reps,
        due_at=due_at,
        last_reviewed_at=now,
        last_grade=grade,
        total_reviews=total_reviews + 1,
        total_correct=total_correct + (1 if success else 0),
        lapses=new_lapses,
        learned_at=new_learned_at,
    )
    return SchedulingResult(
        success=success,
        snapshot=snapshot,
        prev_interval_days=prev_interval,
        next_interval_days=new_interval,
        ease_before=ease_before,
        ease_after=new_ease,
    )


def schedule_fsrs(
    *,
    stability: float,
    difficulty: float,
    grade: Grade,
    now: datetime,
    repetitions: int,
    lapses: int,
    learned_at: datetime | None,
    total_reviews: int = 0,
    total_correct: int = 0,
    retry_minutes_again: int = 10,
) -> SchedulingResult:
    """Simplified FSRS-style scheduler (Phase 3).

    - `stability`: memory stability in days (0 = new/learning).
    - `difficulty`: per-card difficulty (learning-rate-like; clamped).
    - success (hard/good/easy): stability = max(1.0, stability) * multiplier(grade); interval = stability;
      difficulty nudged by grade (easy harder, hard easier).
    - failure (again): -> LEARNING, stability 0, interval 0, due = now + retry, lapses + 1.
    - LEARNED when repetitions >= LEARNED_MIN_REPETITIONS and interval >= LEARNED_MIN_INTERVAL_DAYS.
    """
    prev_interval = stability
    ease_before = difficulty
    if grade == Grade.AGAIN:
        new_difficulty = _clamp_ease(difficulty - 0.20)
        new_interval = 0.0
        new_reps = 0
        new_state = CardState.LEARNING
        success = False
        new_lapses = lapses + 1
        new_learned_at = None
    else:
        success = True
        base = stability if stability > 0 else FSRS_INITIAL_STABILITY_DAYS
        new_interval = min(FSRS_MAX_INTERVAL_DAYS, round(base * FSRS_SUCCESS_MULTIPLIERS[grade], 2))
        new_reps = repetitions + 1
        new_difficulty = _clamp_ease(difficulty + (0.15 if grade == Grade.EASY else (-0.10 if grade == Grade.HARD else 0.0)))
        new_state = CardState.LEARNED if (new_reps >= LEARNED_MIN_REPETITIONS and new_interval >= LEARNED_MIN_INTERVAL_DAYS) else CardState.REVIEW
        new_lapses = lapses
        new_learned_at = learned_at or now if new_state == CardState.LEARNED else None
    snapshot = SrsSnapshot(
        state=new_state,
        ease_factor=new_difficulty,
        interval_days=new_interval,
        repetitions=new_reps,
        due_at=now + (timedelta(minutes=retry_minutes_again) if not success else timedelta(days=new_interval)),
        last_reviewed_at=now,
        last_grade=grade,
        total_reviews=total_reviews + 1,
        total_correct=total_correct + (1 if success else 0),
        lapses=new_lapses,
        learned_at=new_learned_at,
    )
    return SchedulingResult(
        success=success,
        snapshot=snapshot,
        prev_interval_days=prev_interval,
        next_interval_days=new_interval,
        ease_before=ease_before,
        ease_after=new_difficulty,
    )


def schedule_card(
    *,
    algorithm: str,
    repetitions: int,
    ease_factor: float,
    interval_days: float,
    grade: Grade,
    now: datetime,
    total_reviews: int = 0,
    total_correct: int = 0,
    lapses: int = 0,
    learned_at: datetime | None = None,
    prev_state: CardState = CardState.NEW,
    retry_minutes_again: int = 10,
) -> SchedulingResult:
    """Dispatch to the selected SRS algorithm: `sm2` (default behavior) or `fsrs` (FSRS-style)."""
    if algorithm == "fsrs":
        return schedule_fsrs(
            stability=interval_days,
            difficulty=ease_factor,
            grade=grade,
            now=now,
            repetitions=repetitions,
            lapses=lapses,
            learned_at=learned_at,
            total_reviews=total_reviews,
            total_correct=total_correct,
            retry_minutes_again=retry_minutes_again,
        )
    return schedule(
        repetitions=repetitions,
        ease_factor=ease_factor,
        interval_days=interval_days,
        grade=grade,
        now=now,
        total_reviews=total_reviews,
        total_correct=total_correct,
        lapses=lapses,
        learned_at=learned_at,
        prev_state=prev_state,
        retry_minutes_again=retry_minutes_again,
    )


def normalize_word(english: str) -> str:
    """Canonical key for deduplication."""
    return " ".join(english.strip().lower().split())
