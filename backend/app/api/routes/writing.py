"""Writing module + AI/offline evaluation. Submissions are never lost."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbDep
from app.models import (
    ContentStatus,
    EvaluationStatus,
    LearningEventType,
    WritingAppeal,
    WritingEvaluation,
    WritingSubmission,
    WritingTask,
)
from app.services.engagement import bump_daily, grant_xp, record_activity
from app.services.writing_eval import WritingTaskInfo, count_words, get_evaluator
from app.timeutil import utcnow

router = APIRouter(prefix="/writing", tags=["writing"])

MAX_SUBMISSION_CHARS = 20_000


@router.get("/tasks")
async def list_tasks(user: CurrentUser, session: DbDep, cefr_level: str | None = None) -> list[dict]:
    stmt = select(WritingTask).where(WritingTask.status == ContentStatus.PUBLISHED)
    if cefr_level:
        stmt = stmt.where(WritingTask.cefr_level == cefr_level)
    stmt = stmt.order_by(WritingTask.cefr_level, WritingTask.id)
    res = await session.execute(stmt)
    return [_task_brief(t) for t in res.scalars().all()]


def _task_brief(t: WritingTask) -> dict:
    return {
        "id": t.id, "slug": t.slug, "title": t.title, "instruction": t.instruction, "task_type": t.task_type,
        "cefr_level": t.cefr_level, "target_text_type": t.target_text_type,
        "recommended_word_count_min": t.recommended_word_count_min, "recommended_word_count_max": t.recommended_word_count_max,
        "time_guidance_minutes": t.time_guidance_minutes, "extra_constraints": t.extra_constraints_json,
        "rubric_version": t.rubric_version, "image_url": t.image_url, "source_material": t.source_material,
    }


@router.get("/tasks/{task_id}")
async def task_detail(task_id: int, user: CurrentUser, session: DbDep) -> dict:
    res = await session.execute(select(WritingTask).where(WritingTask.id == task_id, WritingTask.status == ContentStatus.PUBLISHED))
    t = res.scalar_one_or_none()
    if t is None:
        raise HTTPException(status_code=404, detail="task not found")
    return _task_brief(t)


class WritingSubmit(BaseModel):
    task_id: int | None = None
    text: str = Field(min_length=1, max_length=MAX_SUBMISSION_CHARS)
    idempotency_key: str | None = None
    parent_submission_id: int | None = None  # rewrite & compare


def _task_info(t: WritingTask) -> WritingTaskInfo:
    return WritingTaskInfo(
        title=t.title, instruction=t.instruction, task_type=t.task_type, cefr_level=t.cefr_level,
        target_text_type=t.target_text_type, recommended_word_count_min=t.recommended_word_count_min,
        recommended_word_count_max=t.recommended_word_count_max, extra_constraints=t.extra_constraints_json or {},
        source_material=t.source_material, rubric_version=t.rubric_version,
    )


@router.post("/submissions")
async def submit_writing(payload: WritingSubmit, user: CurrentUser, session: DbDep) -> dict:
    task: WritingTask | None = None
    if payload.task_id is not None:
        res = await session.execute(select(WritingTask).where(WritingTask.id == payload.task_id, WritingTask.status == ContentStatus.PUBLISHED))
        task = res.scalar_one_or_none()
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")

    # idempotency
    if payload.idempotency_key:
        prev = await session.execute(select(WritingSubmission).where(WritingSubmission.idempotency_key == payload.idempotency_key, WritingSubmission.user_id == user.id))
        existing = prev.scalar_one_or_none()
        if existing:
            return await _submission_view(session, existing, idempotent=True)

    # attempt number for this task
    attempt_no = 1
    if payload.task_id is not None:
        cnt = await session.execute(select(func.count()).select_from(WritingSubmission).where(WritingSubmission.user_id == user.id, WritingSubmission.task_id == payload.task_id))
        attempt_no = int(cnt.scalar_one()) + 1

    task_info = _task_info(task) if task else WritingTaskInfo(title="Free writing", instruction="Write freely.", task_type="topic", cefr_level="A2")
    submission = WritingSubmission(
        user_id=user.id,
        task_id=payload.task_id,
        task_snapshot_json=_snapshot(task),
        original_text=payload.text,  # preserved verbatim; never lost on eval failure
        word_count=count_words(payload.text),
        attempt_number=attempt_no,
        parent_submission_id=payload.parent_submission_id,
        created_at=utcnow(),
        idempotency_key=payload.idempotency_key,
        evaluation_status=EvaluationStatus.PENDING,
    )
    session.add(submission)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        if payload.idempotency_key:
            prev = await session.execute(select(WritingSubmission).where(WritingSubmission.idempotency_key == payload.idempotency_key, WritingSubmission.user_id == user.id))
            existing = prev.scalar_one()
            return await _submission_view(session, existing, idempotent=True)
        raise

    # record activity + XP for submitting (once, keyed on submission id)
    await record_activity(session, user, LearningEventType.WRITING_SUBMITTED, event_key=f"writing:{submission.id}", entity_type="writing", entity_id=submission.id)
    await grant_xp(session, user, 10, "writing_submitted", event_key=f"xp:writing:{submission.id}")
    await bump_daily(session, user, "writing_done")
    await session.commit()

    # --- evaluation; submission already saved, eval failure does NOT lose work
    evaluator = get_evaluator()
    eval_provider = evaluator.provider if hasattr(evaluator, "provider") else type(evaluator).__name__
    try:
        result = await evaluator.evaluate(task_info, payload.text)
        evaluation = WritingEvaluation(
            submission_id=submission.id, user_id=user.id, provider=result.provider, model=result.model, model_version=result.model_version,
            prompt_version=result.prompt_version, rubric_version=result.rubric_version, overall_score=result.overall_score, scale_max=result.scale_max,
            criteria_json={"scores": result.criteria, "comments": result.criteria_comments}, strengths_json=result.strengths, errors_json=result.errors,
            corrected_text=result.corrected_text, explanation=result.explanation, recommendations_json=result.recommendations, stronger_example=result.stronger_example,
            is_official_certification=False, disclaimer=result.disclaimer, raw_response_json=_scrub(result.raw), created_at=utcnow(),
        )
        session.add(evaluation)
        submission.evaluation_status = EvaluationStatus.SUCCEEDED
        await session.commit()
        eval_error = None
    except Exception as exc:  # noqa: BLE001 - provider down, invalid output, etc.
        submission.evaluation_status = EvaluationStatus.FAILED
        await session.commit()
        eval_error = str(exc)[:300]

    view = await _submission_view(session, submission)
    view["evaluation_error"] = eval_error
    view["message"] = (
        "Feedback ready."
        if submission.evaluation_status == EvaluationStatus.SUCCEEDED
        else "Your work is saved. Automatic feedback is unavailable right now; you can retry or submit again."
    )
    _ = eval_provider
    return view


def _snapshot(t: WritingTask | None) -> dict:
    if t is None:
        return {}
    return _task_brief(t)


def _scrub(raw: dict) -> dict:
    """Strip anything secret-looking from provider raw payloads."""
    safe = {}
    for k, v in (raw or {}).items():
        if any(s in k.lower() for s in ("key", "token", "secret", "authorization")):
            continue
        safe[k] = v
    return safe


async def _submission_view(session: DbDep, submission: WritingSubmission, *, idempotent: bool = False) -> dict:
    ev_res = await session.execute(select(WritingEvaluation).where(WritingEvaluation.submission_id == submission.id).order_by(WritingEvaluation.created_at.desc()))
    ev = ev_res.scalars().first()
    evaluation = None
    if ev:
        evaluation = {
            "provider": ev.provider, "model": ev.model, "model_version": ev.model_version, "prompt_version": ev.prompt_version,
            "rubric_version": ev.rubric_version, "overall_score": ev.overall_score, "scale_max": ev.scale_max,
            "criteria": ev.criteria_json, "strengths": ev.strengths_json, "errors": ev.errors_json, "corrected_text": ev.corrected_text,
            "explanation": ev.explanation, "recommendations": ev.recommendations_json, "stronger_example": ev.stronger_example,
            "is_official_certification": ev.is_official_certification, "disclaimer": ev.disclaimer,
        }
    return {
        "submission_id": submission.id,
        "task_id": submission.task_id,
        "word_count": submission.word_count,
        "attempt_number": submission.attempt_number,
        "original_text": submission.original_text,  # your work is always preserved
        "evaluation_status": submission.evaluation_status.value,
        "evaluation": evaluation,
        "idempotent_replay": idempotent,
        "created_at": submission.created_at.isoformat(),
    }


@router.get("/submissions/{submission_id}")
async def get_submission(submission_id: int, user: CurrentUser, session: DbDep) -> dict:
    res = await session.execute(select(WritingSubmission).where(WritingSubmission.id == submission_id, WritingSubmission.user_id == user.id))
    s = res.scalar_one_or_none()
    if s is None:
        raise HTTPException(status_code=404, detail="submission not found")
    return await _submission_view(session, s)


@router.get("/history")
async def writing_history(user: CurrentUser, session: DbDep, limit: int = 50) -> list[dict]:
    res = await session.execute(select(WritingSubmission).where(WritingSubmission.user_id == user.id).order_by(WritingSubmission.created_at.desc()).limit(limit))
    out = []
    for s in res.scalars().all():
        view = await _submission_view(session, s)
        out.append(view)
    return out


class AppealIn(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/submissions/{submission_id}/appeal")
async def appeal(submission_id: int, payload: AppealIn, user: CurrentUser, session: DbDep) -> dict:
    ev_res = await session.execute(select(WritingEvaluation).where(WritingEvaluation.submission_id == submission_id, WritingEvaluation.user_id == user.id))
    ev = ev_res.scalars().first()
    if ev is None:
        raise HTTPException(status_code=404, detail="evaluation not found")
    session.add(WritingAppeal(user_id=user.id, evaluation_id=ev.id, comment=payload.comment, created_at=utcnow()))
    await session.commit()
    return {"ok": True}
