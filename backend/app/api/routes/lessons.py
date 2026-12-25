"""Courses, video lessons, progress, quiz."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbDep
from app.models import (
    ContentStatus,
    Course,
    LearningEventType,
    Lesson,
    LessonProgress,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    VideoAsset,
    VideoProgress,
)
from app.security import scoped_idempotency_key
from app.services.engagement import grant_xp, record_activity
from app.services.quiz import score_quiz
from app.services.video import build_video_source, record_progress
from app.timeutil import utcnow

router = APIRouter(tags=["lessons"])


@router.get("/courses")
async def list_courses(user: CurrentUser, session: DbDep) -> list[dict]:
    res = await session.execute(select(Course).where(Course.status == ContentStatus.PUBLISHED).order_by(Course.order_index, Course.id))
    return [
        {"id": c.id, "slug": c.slug, "title": c.title, "description": c.description, "cefr_level": c.cefr_level, "topic": c.topic, "order_index": c.order_index}
        for c in res.scalars().all()
    ]


@router.get("/courses/{course_id}/lessons")
async def list_lessons(course_id: int, user: CurrentUser, session: DbDep) -> list[dict]:
    res = await session.execute(select(Lesson).where(Lesson.course_id == course_id, Lesson.status == ContentStatus.PUBLISHED).order_by(Lesson.order_index, Lesson.id))
    lessons = res.scalars().all()
    out = []
    for l in lessons:
        prog = await _lesson_progress(session, user.id, l.id)
        out.append(_lesson_brief(l, prog))
    return out


def _lesson_brief(l: Lesson, prog: LessonProgress | None) -> dict:
    return {
        "id": l.id, "slug": l.slug, "title": l.title, "description": l.description, "learning_objective": l.learning_objective,
        "cefr_level": l.cefr_level, "topic": l.topic, "duration_seconds": l.duration_seconds, "order_index": l.order_index,
        "completed": bool(prog and prog.completed_at), "quiz_passed": bool(prog and prog.quiz_passed),
    }


async def _lesson_progress(session: DbDep, user_id: int, lesson_id: int) -> LessonProgress | None:
    res = await session.execute(select(LessonProgress).where(LessonProgress.user_id == user_id, LessonProgress.lesson_id == lesson_id))
    return res.scalar_one_or_none()


async def _get_published_lesson(session: DbDep, lesson_id: int) -> Lesson:
    res = await session.execute(select(Lesson).where(Lesson.id == lesson_id, Lesson.status == ContentStatus.PUBLISHED))
    lesson = res.scalar_one_or_none()
    if lesson is None:
        raise HTTPException(status_code=404, detail="lesson not found")
    return lesson


def _question_public(q: QuizQuestion) -> dict:
    return {
        "id": q.id, "external_id": q.external_id, "question_type": q.question_type, "prompt": q.prompt,
        "content": q.content_json, "order_index": q.order_index, "video_timestamp_sec": q.video_timestamp_sec, "subskill": q.subskill,
        # correct_answer + explanation withheld until submission
    }


@router.get("/lessons/{lesson_id}")
async def lesson_detail(lesson_id: int, user: CurrentUser, session: DbDep) -> dict:
    lesson = await _get_published_lesson(session, lesson_id)
    va_res = await session.execute(select(VideoAsset).where(VideoAsset.lesson_id == lesson.id))
    asset = va_res.scalar_one_or_none()
    source = build_video_source(asset)

    quiz_res = await session.execute(select(Quiz).where(Quiz.owner_type == "lesson", Quiz.owner_id == lesson.id))
    quiz = quiz_res.scalar_one_or_none()
    questions: list[dict] = []
    quiz_id = None
    if quiz:
        quiz_id = quiz.id
        q_res = await session.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id).order_by(QuizQuestion.order_index))
        questions = [_question_public(q) for q in q_res.scalars().all()]

    vp_res = await session.execute(select(VideoProgress).where(VideoProgress.user_id == user.id, VideoProgress.lesson_id == lesson.id))
    vp = vp_res.scalar_one_or_none()
    prog = await _lesson_progress(session, user.id, lesson.id)

    return {
        **_lesson_brief(lesson, prog),
        "course_id": lesson.course_id,
        "video": {
            "provider": source.provider, "embed_url": source.embed_url, "direct_url": source.direct_url, "hls_url": source.hls_url,
            "external_url": source.external_url, "poster_url": source.poster_url, "embed_allowed": source.embed_allowed,
            "captions": source.captions, "duration_seconds": source.duration_seconds, "note": source.note,
        },
        "transcript": lesson.transcript,
        "subtitles": lesson.subtitles_json,
        "vocabulary": lesson.vocabulary_json,
        "pre_activities": lesson.pre_activities_json,
        "min_watch_ratio": lesson.min_watch_ratio,
        "require_quiz_pass": lesson.require_quiz_pass,
        "quiz_pass_ratio": lesson.quiz_pass_ratio,
        "quiz_id": quiz_id,
        "questions": questions,
        "video_progress": {
            "last_position_sec": vp.last_position_sec if vp else 0.0,
            "watched_ratio": vp.watched_ratio if vp else 0.0,
            "watch_condition_met": vp.watch_condition_met if vp else False,
        } if vp else None,
        "source": lesson.source,
        "license": lesson.license,
    }


@router.post("/lessons/{lesson_id}/start")
async def start_lesson(lesson_id: int, user: CurrentUser, session: DbDep) -> dict:
    lesson = await _get_published_lesson(session, lesson_id)
    prog = await _lesson_progress(session, user.id, lesson.id)
    if prog is None:
        try:
            async with session.begin_nested():
                session.add(LessonProgress(user_id=user.id, lesson_id=lesson.id, started_at=utcnow()))
        except IntegrityError:
            pass  # a concurrent start created it
    elif prog.started_at is None:
        prog.started_at = utcnow()
    await record_activity(session, user, LearningEventType.LESSON_STARTED, event_key=f"lesson_started:{user.id}:{lesson.id}", entity_type="lesson", entity_id=lesson.id)
    await session.commit()
    return {"ok": True}


class ProgressIn(BaseModel):
    position_sec: float = Field(ge=0)
    duration_sec: float | None = Field(default=None, ge=0)
    watched_ratio_hint: float | None = Field(default=None, ge=0, le=1)


@router.post("/lessons/{lesson_id}/progress")
async def update_progress(lesson_id: int, payload: ProgressIn, user: CurrentUser, session: DbDep) -> dict:
    lesson = await _get_published_lesson(session, lesson_id)
    vp = await record_progress(session, user_id=user.id, lesson_id=lesson.id, position_sec=payload.position_sec, duration_sec=payload.duration_sec or lesson.duration_seconds, watched_ratio_hint=payload.watched_ratio_hint)
    await session.commit()
    return {"watched_ratio": vp.watched_ratio, "watch_condition_met": vp.watch_condition_met, "last_position_sec": vp.last_position_sec}


class QuizSubmit(BaseModel):
    answers: dict[str, object] = Field(default_factory=dict)
    idempotency_key: str | None = None


@router.post("/lessons/{lesson_id}/quiz")
async def submit_lesson_quiz(lesson_id: int, payload: QuizSubmit, user: CurrentUser, session: DbDep) -> dict:
    lesson = await _get_published_lesson(session, lesson_id)
    quiz_res = await session.execute(select(Quiz).where(Quiz.owner_type == "lesson", Quiz.owner_id == lesson.id))
    quiz = quiz_res.scalar_one_or_none()
    if quiz is None:
        raise HTTPException(status_code=404, detail="no quiz")

    key = scoped_idempotency_key(user.id, quiz.id, payload.idempotency_key)
    if key:
        prev = await session.execute(select(QuizAttempt).where(QuizAttempt.idempotency_key == key))
        existing = prev.scalar_one_or_none()
        if existing:
            return {"score": existing.score, "max_score": existing.max_score, "passed": existing.passed, "results": existing.results_json, "idempotent_replay": True}

    q_res = await session.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id).order_by(QuizQuestion.order_index))
    questions = q_res.scalars().all()
    score, total, results = score_quiz(questions, payload.answers)
    ratio = score / total if total else 0.0
    passed = ratio >= lesson.quiz_pass_ratio

    # per-question stats
    for q in questions:
        r = next((r for r in results if r.question_id == q.id), None)
        q.times_answered += 1
        if r and r.correct:
            q.times_correct += 1

    results_json = [
        {"question_id": r.question_id, "correct": r.correct, "correct_answer": r.correct_answer, "given": r.given, "explanation": r.explanation, "subskill": r.subskill, "video_timestamp_sec": r.video_timestamp_sec}
        for r in results
    ]

    attempt = QuizAttempt(user_id=user.id, quiz_id=quiz.id, answers_json=payload.answers, score=score, max_score=total, passed=passed, results_json=results_json, idempotency_key=key, created_at=utcnow())
    session.add(attempt)
    try:
        await session.flush()
    except IntegrityError:
        # concurrent duplicate submit of the same key
        await session.rollback()
        prev = await session.execute(select(QuizAttempt).where(QuizAttempt.idempotency_key == key))
        existing = prev.scalar_one()
        return {"score": existing.score, "max_score": existing.max_score, "passed": existing.passed, "results": existing.results_json, "idempotent_replay": True}

    # update lesson progress (transactional)
    prog = await _lesson_progress(session, user.id, lesson.id)
    if prog is None:
        # attempts is set explicitly: the column default only applies at flush
        prog = LessonProgress(user_id=user.id, lesson_id=lesson.id, started_at=utcnow(), attempts=0)
        session.add(prog)
    prog.attempts += 1
    prog.best_quiz_ratio = max(prog.best_quiz_ratio or 0.0, ratio)

    # watch condition + quiz → completion
    vp_res = await session.execute(select(VideoProgress).where(VideoProgress.user_id == user.id, VideoProgress.lesson_id == lesson.id))
    vp = vp_res.scalar_one_or_none()
    watch_ok = (vp.watch_condition_met if vp else False) or lesson.duration_seconds is None
    quiz_ok = passed or not lesson.require_quiz_pass
    if watch_ok and quiz_ok:
        prog.quiz_passed = passed or prog.quiz_passed
        if prog.completed_at is None:
            prog.completed_at = utcnow()
            await record_activity(session, user, LearningEventType.LESSON_COMPLETED, event_key=f"lesson_completed:{user.id}:{lesson.id}", entity_type="lesson", entity_id=lesson.id)
            await grant_xp(session, user, 15, "lesson_completed", event_key=f"xp:lesson:{user.id}:{lesson.id}")
            from app.services.engagement import bump_daily

            await bump_daily(session, user, "lessons_done")

    await record_activity(session, user, LearningEventType.QUIZ_COMPLETED, event_key=f"quiz_completed:{attempt.id if attempt.id else lesson.id}:{user.id}:{prog.attempts}", entity_type="quiz", entity_id=quiz.id, payload={"passed": passed, "ratio": ratio})
    await session.commit()

    # XP for quiz (idempotent per lesson+attempt)
    await grant_xp(session, user, 5, "quiz_completed", event_key=f"xp:quiz:{user.id}:{lesson.id}:{prog.attempts}")
    await session.commit()

    # suggested vocab to review
    suggested = list(lesson.vocabulary_json or [])

    return {
        "score": score, "max_score": total, "percent": round(ratio * 100, 1), "passed": passed, "results": results_json,
        "lesson_completed": bool(prog.completed_at), "suggested_vocab": suggested,
    }
