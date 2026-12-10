"""Quiz scoring shared by lessons, reading, standalone quizzes.

Objective items only here; open answers are handled by writing evaluation.
Correct answers are revealed ONLY after the attempt is submitted.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.models import QuizQuestion
from app.services.assessment import objective_answer_correct

OPEN_TYPES = {"short_answer", "short_answer_text"}


@dataclass
class QuestionResult:
    question_id: int
    correct: bool | None
    correct_answer: object
    given: object
    explanation: str | None
    subskill: str | None
    video_timestamp_sec: float | None


def score_question(question: QuizQuestion, given: object) -> QuestionResult:
    if question.question_type == "matching":
        correct = _matching_correct(question.correct_answer, given)
        return QuestionResult(question.id, correct, question.correct_answer, given, question.explanation, question.subskill, question.video_timestamp_sec)
    if question.question_type in OPEN_TYPES:
        # short answer: normalized exact match against correct string or list of accepted
        correct = objective_answer_correct(question.correct_answer, given)
        return QuestionResult(question.id, correct, question.correct_answer, given, question.explanation, question.subskill, question.video_timestamp_sec)
    correct = objective_answer_correct(question.correct_answer, given)
    return QuestionResult(question.id, correct, question.correct_answer, given, question.explanation, question.subskill, question.video_timestamp_sec)


def score_quiz(questions: Sequence[QuizQuestion], answers: dict[str, object]) -> tuple[float, float, list[QuestionResult]]:
    total = 0.0
    score = 0.0
    results: list[QuestionResult] = []
    for q in questions:
        total += 1.0
        given = answers.get(str(q.id), answers.get(q.external_id or ""))
        r = score_question(q, given)
        if r.correct:
            score += 1.0
        results.append(r)
    return score, total, results



def _norm(s: str) -> str:
    return " ".join(s.strip().lower().split())


def _matching_correct(expected: object, given: object) -> bool:
    """Matching: expected dict {left: right} (or list of [left,right]); given dict. Full match required."""
    if not isinstance(given, dict):
        return False
    exp_pairs: dict[str, str] = {}
    if isinstance(expected, dict):
        exp_pairs = {_norm(str(k)): _norm(str(v)) for k, v in expected.items()}
    elif isinstance(expected, list):
        for pair in expected:
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                exp_pairs[_norm(str(pair[0]))] = _norm(str(pair[1]))
    if not exp_pairs:
        return False
    got = {_norm(str(k)): _norm(str(v)) for k, v in given.items()}
    return got == exp_pairs
