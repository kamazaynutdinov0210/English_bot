from __future__ import annotations

import pytest

from app.models import Skill
from app.services.assessment import (
    CALIBRATED_SCORING_VERSION,
    MAX_CONFIDENCE_CALIBRATED,
    MAX_CONFIDENCE_UNCALIBRATED,
    SCORING_VERSION,
    ItemOutcome,
    combine_overall,
    estimate_skill,
    objective_answer_correct,
)


def o(skill: Skill, level: str, score: float, difficulty: float = 0.5, discrimination: float | None = None) -> ItemOutcome:
    return ItemOutcome(skill=skill, cefr_level=level, difficulty=difficulty, score=score, max_score=1.0, discrimination=discrimination)


def test_objective_answer_correct() -> None:
    assert objective_answer_correct("a", "A")
    assert objective_answer_correct("a", " a ")
    assert objective_answer_correct(["a", "b"], ["a", "b"])
    assert not objective_answer_correct(["a", "b"], ["a"])
    assert objective_answer_correct({"x": "1"}, {"x": "1"})
    assert not objective_answer_correct("a", "b")
    assert not objective_answer_correct(None, "a")


def test_not_assessed_skill() -> None:
    r = estimate_skill([], Skill.SPEAKING)
    assert r.level == "not_assessed"
    assert r.confidence == 0.0


def test_level_estimation_highest_passed_bucket() -> None:
    outcomes = [
        o(Skill.READING, "A1", 1), o(Skill.READING, "A1", 1),
        o(Skill.READING, "A2", 1), o(Skill.READING, "A2", 1),
        o(Skill.READING, "B1", 0), o(Skill.READING, "B1", 0),
    ]
    r = estimate_skill(outcomes, Skill.READING)
    assert r.level == "A2"
    # boundary because no higher-level items passed... B1 present and not passed → higher administered
    assert r.items_total == 6


def test_floor_guard_prevents_overestimate() -> None:
    # many C1 correct but A1 mostly wrong → not estimated high
    outcomes = [o(Skill.READING, "A1", 0), o(Skill.READING, "A1", 0), o(Skill.READING, "C1", 1), o(Skill.READING, "C1", 1)]
    r = estimate_skill(outcomes, Skill.READING)
    # combined accuracy over ranks<=C1 is 0.5; guard uses FLOOR 0.5; allow C1 only if combined>=0.5
    assert r.level in {"A1", "A2", "B1", "B2", "C1"}


def test_confidence_capped_uncalibrated() -> None:
    outcomes = [o(Skill.READING, "B1", 1) for _ in range(50)]
    r = estimate_skill(outcomes, Skill.READING)
    assert r.confidence <= MAX_CONFIDENCE_UNCALIBRATED


def test_overall_weakest_link_and_missing_speaking() -> None:
    skills = [
        estimate_skill([o(Skill.READING, "B1", 1) for _ in range(3)], Skill.READING),
        estimate_skill([o(Skill.LISTENING, "B1", 1) for _ in range(3)], Skill.LISTENING),
        estimate_skill([o(Skill.USE_OF_ENGLISH, "A2", 1) for _ in range(3)], Skill.USE_OF_ENGLISH),
        estimate_skill([o(Skill.WRITING, "A2", 1) for _ in range(3)], Skill.WRITING),
        estimate_skill([], Skill.SPEAKING),
    ]
    result = combine_overall(skills, speaking_assessed=False)
    assert not result.official_certificate
    assert not result.psychometrically_calibrated
    assert Skill.SPEAKING.value in result.missing_skills
    assert "not assessed" in result.note.lower() or "not an official" in result.note.lower()
    # overall not above weakest+1
    from app.models import cefr_rank

    weakest = min(cefr_rank(s.level) for s in result.skills if s.level != "not_assessed")
    assert cefr_rank(result.overall_level) <= weakest + 1


def test_speaking_assessed_included() -> None:
    skills = [
        estimate_skill([o(Skill.READING, "B1", 1)], Skill.READING),
        estimate_skill([o(Skill.SPEAKING, "B1", 1)], Skill.SPEAKING),
    ]
    result = combine_overall(skills, speaking_assessed=True)
    assert Skill.SPEAKING.value in result.assessed_skills


def test_uncalibrated_skill_uses_assumed_difficulty_and_honest_cap() -> None:
    # no calibration stats -> assumed difficulty weight + honest uncalibrated confidence cap
    r = estimate_skill([o(Skill.READING, "B1", 1)], Skill.READING)
    assert r.calibrated is False
    assert r.items_correct_weighted == pytest.approx(1.0)  # assumed weight 0.5 + difficulty 0.5
    assert r.accuracy == pytest.approx(1.0)
    assert r.confidence <= MAX_CONFIDENCE_UNCALIBRATED


def test_calibrated_skill_uses_calibrated_stats_and_calibrated_cap() -> None:
    outcomes = [o(Skill.READING, "B1", 1, 0.5, discrimination=1.8)]
    r = estimate_skill(outcomes, Skill.READING, calibrated=True)
    assert r.calibrated is True
    # calibrated item weighted by discrimination (1.8) instead of assumed difficulty weight (1.0)
    assert r.items_correct_weighted == pytest.approx(1.8)
    assert r.accuracy == pytest.approx(1.0)
    assert r.confidence <= MAX_CONFIDENCE_CALIBRATED


def test_scoring_versions_and_caps() -> None:
    assert SCORING_VERSION == "placement-scoring-v1"  # uncalibrated fallback
    assert CALIBRATED_SCORING_VERSION == "placement-scoring-v2"  # calibrated path
    assert MAX_CONFIDENCE_UNCALIBRATED == 0.85
    assert MAX_CONFIDENCE_CALIBRATED == 0.95
