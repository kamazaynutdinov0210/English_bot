"""Speaking module: sessions + voice attempts + structured feedback.

HONESTY CONTRACT (see docs/api.md):
- A voice attempt can always be recorded and saved.
- Feedback requires a speech-to-text provider. Without one the attempt is
  marked FAILED and NO score is returned - never a fabricated one.
- Pronunciation can only be measured with phonetic signals. A text transcript
  cannot produce them, so the pronunciation dimension is always "not measured".
- Nothing here is an official CEFR certification.
"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import CurrentUser, DbDep
from app.config import get_settings
from app.models import (
    LearnerProfile,
    SpeakingAttempt,
    SpeakingEvaluation,
    SpeakingSession,
)
from app.services import speaking as speaking_service
from app.services.speaking_eval import get_speaking_evaluator
from app.services.speaking_tasks import get_task, task_view, tasks_for_level
from app.services.speech import get_stt_provider

router = APIRouter(prefix="/speaking", tags=["speaking"])


class SpeakingSessionCreate(BaseModel):
    context_type: str = Field(default="free", max_length=32)
    source_id: int | None = None
    question: str | None = Field(default=None, max_length=2000)
    task_id: str | None = Field(default=None, max_length=64)


def _session_view(sp: SpeakingSession) -> dict:
    return {
        "session_id": sp.id,
        "user_id": sp.user_id,
        "context_type": sp.context_type,
        "source_id": sp.source_id,
        "question": sp.question,
        "status": sp.status.value if sp.status is not None else None,
        "created_at": sp.created_at.isoformat() if sp.created_at else None,
        "started_at": sp.started_at.isoformat() if sp.started_at else None,
        "finished_at": sp.finished_at.isoformat() if sp.finished_at else None,
    }


def _attempt_view(a: SpeakingAttempt) -> dict:
    return {
        "attempt_id": a.id,
        "session_id": a.session_id,
        "evaluation_status": a.evaluation_status.value,
        "transcript_provider": a.transcript_provider,
        "transcript_model": a.transcript_model,
        "transcript_text": a.transcript_text,
        "duration_sec": a.duration_sec,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/capabilities")
async def speaking_capabilities(user: CurrentUser) -> dict:
    """Honest capability probe so the UI can say up-front what is and is not possible."""
    s = get_settings()
    stt = get_stt_provider()
    evaluator = get_speaking_evaluator()
    return {
        "stt_available": stt.provider_name != "unavailable",
        "stt_provider": stt.provider_name,
        "eval_provider": getattr(evaluator, "provider", "unknown"),
        # Text-only STT can never produce phonetic signals -> pronunciation is unmeasurable.
        "pronunciation_measurable": False,
        "audio_max_bytes": s.max_upload_bytes,
        "allowed_mimes": [m.strip() for m in s.allowed_audio_mimes.split(",") if m.strip()],
        "audio_retained": s.speaking_store_audio,
        "is_official_certification": False,
        "note": (
            "Speaking feedback is teaching feedback, not an official CEFR certificate. "
            "Pronunciation is not measured because only text is transcribed."
        ),
    }


@router.get("/tasks")
async def list_speaking_tasks(user: CurrentUser, session: DbDep, level: str | None = None) -> list[dict]:
    resolved = level
    if not resolved:
        res = await session.execute(select(LearnerProfile).where(LearnerProfile.user_id == user.id))
        prof = res.scalar_one_or_none()
        resolved = prof.diagnosed_level if prof is not None else None
    return [task_view(t) for t in tasks_for_level(resolved)]


@router.post("/sessions")
async def create_speaking_session(payload: SpeakingSessionCreate, user: CurrentUser) -> dict:
    question = payload.question
    context_type = payload.context_type
    if payload.task_id:
        task = get_task(payload.task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="speaking task not found")
        question = question or task.prompt
        context_type = context_type or task.context_type
    sp = await speaking_service.start_session(
        user.id,
        context_type=context_type,
        source_id=payload.source_id,
        question=question,
    )
    return _session_view(sp)


@router.get("/sessions")
async def list_speaking_sessions(user: CurrentUser, session: DbDep, limit: int = 20) -> list[dict]:
    """Own sessions only - never another learner's."""
    limit = max(1, min(limit, 100))
    res = await session.execute(
        select(SpeakingSession)
        .where(SpeakingSession.user_id == user.id)
        .order_by(SpeakingSession.created_at.desc())
        .limit(limit)
    )
    return [_session_view(sp) for sp in res.scalars().all()]


@router.get("/attempts/{attempt_id}")
async def get_speaking_attempt(attempt_id: int, user: CurrentUser, session: DbDep) -> dict:
    res = await session.execute(
        select(SpeakingAttempt).where(SpeakingAttempt.id == attempt_id, SpeakingAttempt.user_id == user.id)
    )
    attempt = res.scalar_one_or_none()
    if attempt is None:
        raise HTTPException(status_code=404, detail="speaking attempt not found")
    ev_res = await session.execute(
        select(SpeakingEvaluation)
        .where(SpeakingEvaluation.attempt_id == attempt.id)
        .order_by(SpeakingEvaluation.created_at.desc())
    )
    ev = ev_res.scalars().first()
    view = _attempt_view(attempt)
    view["evaluation"] = speaking_service.evaluation_view(ev)
    return view


@router.get("/history")
async def speaking_history(user: CurrentUser, session: DbDep, limit: int = 20) -> list[dict]:
    """Attempt history with the evaluation (or an honest 'no feedback' marker)."""
    limit = max(1, min(limit, 100))
    res = await session.execute(
        select(SpeakingAttempt)
        .where(SpeakingAttempt.user_id == user.id)
        .order_by(SpeakingAttempt.created_at.desc())
        .limit(limit)
    )
    attempts = res.scalars().all()
    out: list[dict] = []
    for a in attempts:
        ev_res = await session.execute(
            select(SpeakingEvaluation)
            .where(SpeakingEvaluation.attempt_id == a.id)
            .order_by(SpeakingEvaluation.created_at.desc())
        )
        ev = ev_res.scalars().first()
        view = _attempt_view(a)
        view["evaluation"] = speaking_service.evaluation_view(ev)
        out.append(view)
    return out


@router.get("/sessions/{session_id}")
async def get_speaking_session(session_id: int, user: CurrentUser, session: DbDep) -> dict:
    sp = await speaking_service.get_session_or_none(user.id, session_id)
    if sp is None:
        raise HTTPException(status_code=404, detail="speaking session not found")
    attempts_res = await session.execute(
        select(SpeakingAttempt)
        .where(SpeakingAttempt.session_id == session_id, SpeakingAttempt.user_id == user.id)
        .order_by(SpeakingAttempt.created_at.desc())
    )
    attempts = attempts_res.scalars().all()
    return {
        "session": _session_view(sp),
        "attempts": [_attempt_view(a) for a in attempts],
    }


@router.post("/sessions/{session_id}/attempts")
async def submit_speaking_attempt(
    session_id: int,
    user: CurrentUser,
    audio: UploadFile = File(...),  # noqa: B008 - FastAPI idiomatic
    idempotency_key: str | None = Form(None),  # noqa: B008 - FastAPI idiomatic
) -> dict:
    settings = get_settings()
    # Read at most the configured limit + 1 byte so an oversized upload is
    # rejected without pulling the whole file into memory.
    audio_data = await audio.read(settings.max_upload_bytes + 1)
    stored = speaking_service.StoredAudio(
        filename=audio.filename or "voice",
        content_type=audio.content_type or "",
        data=audio_data,
    )
    result = await speaking_service.submit_attempt(
        session_id=session_id,
        user_id=user.id,
        audio=stored,
        idempotency_key=idempotency_key,
    )
    return result
