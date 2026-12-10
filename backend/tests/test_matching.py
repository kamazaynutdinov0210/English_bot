from __future__ import annotations

from app.models import QuizQuestion
from app.services.quiz import score_question


def _q(correct: object) -> QuizQuestion:
    return QuizQuestion(quiz_id=1, question_type="matching", prompt="Match", correct_answer=correct, content_json={"left": ["a", "b"], "right": ["1", "2"]})


def test_matching_full_match() -> None:
    q = _q({"a": "1", "b": "2"})
    r = score_question(q, {"a": "1", "b": "2"})
    assert r.correct is True


def test_matching_partial_wrong() -> None:
    q = _q({"a": "1", "b": "2"})
    assert score_question(q, {"a": "1", "b": "9"}).correct is False
    assert score_question(q, {"a": "1"}).correct is False
    assert score_question(q, {"a": "1", "b": "2", "c": "3"}).correct is False
    assert score_question(q, "nope").correct is False


def test_matching_list_pairs_and_normalization() -> None:
    q = _q([["Cat", "animal"], ["Car", "vehicle"]])
    assert score_question(q, {"cat": "ANIMAL", "car": "Vehicle"}).correct is True
    assert score_question(q, {"Cat": "animal"}).correct is False
