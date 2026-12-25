"""Reading module."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbDep
from app.models import (
    ContentStatus,
    LearningEventType,
    QuizAttempt,
    QuizQuestion,
    ReadingAttempt,
    ReadingMaterial,
)
from app.security import scoped_idempotency_key
from app.services.engagement import bump_daily, grant_xp, record_activity
from app.services.quiz import score_quiz
from app.timeutil import utcnow

router = APIRouter(prefix="/reading", tags=["reading"])


@router.get("")
async def list_reading(
    user: CurrentUser,
    session: DbDep,
    cefr_level: str | None = None,
    topic: str | None = None,
    material_type: str | None = None,
    status: str = Query(default="all"),  # all|not_started|completed
    min_words: int | None = None,
    max_words: int | None = None,
) -> list[dict]:
    stmt = select(ReadingMaterial).where(ReadingMaterial.status == ContentStatus.PUBLISHED)
    if cefr_level:
        stmt = stmt.where(ReadingMaterial.cefr_level == cefr_level)
    if topic:
        stmt = stmt.where(ReadingMaterial.topic == topic)
    if material_type:
        stmt = stmt.where(ReadingMaterial.material_type == material_type)
    if min_words is not None:
        stmt = stmt.where(ReadingMaterial.word_count >= min_words)
    if max_words is not None:
        stmt = stmt.where(ReadingMaterial.word_count <= max_words)
    stmt = stmt.order_by(ReadingMaterial.cefr_level, ReadingMaterial.id)
    res = await session.execute(stmt)
    materials = res.scalars().all()

    # completed ids for this user
    done_res = await session.execute(select(ReadingAttempt.material_id).where(ReadingAttempt.user_id == user.id).distinct())
    done_ids = {r[0] for r in done_res.all()}

    out = []
    for m in materials:
        completed = m.id in done_ids
        if status == "not_started" and completed:
            continue
        if status == "completed" and not completed:
            continue
        out.append(_brief(m, completed))
    return out


def _brief(m: ReadingMaterial, completed: bool) -> dict:
    return {
        "id": m.id, "slug": m.slug, "title": m.title, "cefr_level": m.cefr_level, "topic": m.topic,
        "word_count": m.word_count, "material_type": m.material_type, "completed": completed,
    }


@router.get("/{material_id}")
async def reading_detail(material_id: int, user: CurrentUser, session: DbDep) -> dict:
    res = await session.execute(select(ReadingMaterial).where(ReadingMaterial.id == material_id, ReadingMaterial.status == ContentStatus.PUBLISHED))
    m = res.scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=404, detail="material not found")
    questions: list[dict] = []
    if m.quiz_id:
        q_res = await session.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == m.quiz_id).order_by(QuizQuestion.order_index))
        questions = [
            {"id": q.id, "question_type": q.question_type, "prompt": q.prompt, "content": q.content_json, "subskill": q.subskill}
            for q in q_res.scalars().all()
        ]
    return {
        **_brief(m, False), "text": m.text, "difficulty": m.difficulty_json, "quiz_id": m.quiz_id, "questions": questions,
        "source": m.source, "license": m.license,
    }


class ReadingSubmit(BaseModel):
    answers: dict[str, object] = Field(default_factory=dict)
    duration_seconds: int | None = None
    idempotency_key: str | None = None


@router.post("/{material_id}/submit")
async def submit_reading(material_id: int, payload: ReadingSubmit, user: CurrentUser, session: DbDep) -> dict:
    res = await session.execute(select(ReadingMaterial).where(ReadingMaterial.id == material_id, ReadingMaterial.status == ContentStatus.PUBLISHED))
    m = res.scalar_one_or_none()
    if m is None or not m.quiz_id:
        raise HTTPException(status_code=404, detail="material or quiz not found")

    key = scoped_idempotency_key(user.id, material_id, payload.idempotency_key)
    if key:
        # idempotency on ReadingAttempt isn't a unique col; we dedupe by checking quiz attempt key
        replay = await _replay(session, key)
        if replay is not None:
            return replay

    q_res = await session.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == m.quiz_id).order_by(QuizQuestion.order_index))
    questions = q_res.scalars().all()
    score, total, results = score_quiz(questions, payload.answers)
    percent = round(score / total * 100, 1) if total else 0.0
    for q in questions:
        r = next((r for r in results if r.question_id == q.id), None)
        q.times_answered += 1
        if r and r.correct:
            q.times_correct += 1

    results_json = [
        {"question_id": r.question_id, "correct": r.correct, "correct_answer": r.correct_answer, "given": r.given, "explanation": r.explanation, "subskill": r.subskill}
        for r in results
    ]

    qa = QuizAttempt(user_id=user.id, quiz_id=m.quiz_id, answers_json=payload.answers, score=score, max_score=total, passed=percent >= 60, results_json=results_json, idempotency_key=key, created_at=utcnow())
    session.add(qa)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        return (await _replay(session, key)) or {"idempotent_replay": True}

    # suggested vocab: content words of the text not in a stoplist (basic)
    suggested = _suggest_vocab(m.text)

    attempt = ReadingAttempt(
        user_id=user.id, material_id=material_id, quiz_attempt_id=qa.id, score=score, max_score=total, percent=percent,
        results_json=results_json, suggested_vocab_json=suggested, duration_seconds=payload.duration_seconds, created_at=utcnow(),
    )
    session.add(attempt)

    await record_activity(session, user, LearningEventType.READING_COMPLETED, event_key=f"reading:{user.id}:{material_id}:{qa.id}", entity_type="reading", entity_id=material_id, payload={"percent": percent})
    await grant_xp(session, user, 8, "reading_completed", event_key=f"xp:reading:{user.id}:{material_id}:{qa.id}")
    await bump_daily(session, user, "reading_done")

    await session.commit()
    return _result_view(score, total, percent, results_json, suggested)


def _result_view(score: float, total: float, percent: float, results: list, suggested: list) -> dict:
    # recommended skills to improve
    weak_subskills = sorted({r["subskill"] for r in results if r["correct"] is False and r["subskill"]})
    return {
        "score": score, "max_score": total, "percent": percent, "results": results,
        "skills_to_improve": weak_subskills, "suggested_vocab": suggested,
    }


async def _replay(session: DbDep, key: str | None) -> dict | None:
    """The stored result for an already-submitted key, or None."""
    res = await session.execute(
        select(ReadingAttempt).join(QuizAttempt, ReadingAttempt.quiz_attempt_id == QuizAttempt.id).where(QuizAttempt.idempotency_key == key)
    )
    a = res.scalar_one_or_none()
    if a is None:
        return None
    return _result_view(a.score, a.max_score, a.percent, a.results_json, a.suggested_vocab_json) | {"idempotent_replay": True}


_STOP = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "of", "for", "is", "are", "was", "were", "be", "with", "as", "by", "it", "its", "this", "that", "i", "you", "he", "she", "we", "they", "his", "her", "their", "my", "your", "from", "not", "have", "has", "had", "do", "does", "did", "will", "would", "can", "could", "so", "if", "then", "than", "into", "out", "up", "down", "over", "about"}


def _suggest_vocab(text: str, limit: int = 8) -> list[str]:
    import re

    words = re.findall(r"[A-Za-z']+", text.lower())
    seen: list[str] = []
    for w in words:
        if len(w) >= 4 and w not in _STOP and w not in seen:
            seen.append(w)
    return seen[:limit]


@router.get("/history/me")
async def reading_history(user: CurrentUser, session: DbDep) -> list[dict]:
    res = await session.execute(select(ReadingAttempt).where(ReadingAttempt.user_id == user.id).order_by(ReadingAttempt.created_at.desc()).limit(100))
    return [
        {"id": a.id, "material_id": a.material_id, "percent": a.percent, "score": a.score, "max_score": a.max_score, "created_at": a.created_at.isoformat()}
        for a in res.scalars().all()
    ]

