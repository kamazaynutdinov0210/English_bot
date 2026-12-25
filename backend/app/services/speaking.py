"""Speaking workflow orchestration.

- Start a speaking session (context: free / lesson-quiz / other source).
- Submit a voice attempt (audio bytes) -> STT -> evaluate -> persist -> feedback.
- Idempotent attempt submission via idempotency_key (duplicate safety).
- Honest fallbacks: no transcript -> no fabricated evaluation; user can retry.

Business logic lives here; API routes stay thin (mirrors the writing module pattern).
"""

from __future__ import annotations

import logging
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.db import get_session_factory
from app.models import (
    EvaluationStatus,
    LearnerProfile,
    Skill,
    SkillLevelEstimate,
    SpeakingAttempt,
    SpeakingEvaluation,
    SpeakingSession,
    SpeakingStatus,
)
from app.services.speaking_eval import SpeakingTaskInfo, get_speaking_evaluator, indicative_level
from app.services.speech import TranscriptResult, get_stt_provider
from app.timeutil import utcnow

logger = logging.getLogger("app.speaking")

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")

_SECRET_KEYS = ("api_key", "authorization", "token", "password", "secret", "bearer")


def _sanitize_raw(raw: object, *, max_chars: int = 4_000) -> dict:
    """Strip anything secret-looking from a provider payload before storing it."""
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    for k, v in raw.items():
        lk = str(k).lower()
        if any(s in lk for s in _SECRET_KEYS):
            continue
        out[str(k)[:64]] = str(v)[:max_chars]
    return out


def _private_audio_dir(settings) -> Path | None:
    """Directory for retained voice files.

    MUST live outside the publicly served media tree (`/media` is a StaticFiles
    mount without authentication). Returns None when no safe location exists,
    in which case the recording is simply not retained.
    """
    media_root = Path(settings.media_dir).resolve()
    candidate = Path(settings.speaking_audio_dir).resolve()
    try:
        candidate.relative_to(media_root)
    except ValueError:
        return candidate  # outside the public media tree -> safe
    logger.warning("speaking audio dir %s is inside the public media tree; audio will not be retained", candidate)
    return None


@dataclass
class StoredAudio:
    filename: str
    content_type: str
    data: bytes


async def start_session(user_id: int, *, context_type: str, source_id: int | None, question: str | None) -> SpeakingSession:
    session = SpeakingSession(
        user_id=user_id,
        context_type=(context_type or "free")[:32],
        source_id=source_id,
        question=(question or None),
        status=SpeakingStatus.IN_PROGRESS,
        created_at=utcnow(),
        started_at=utcnow(),
        updated_at=utcnow(),
    )
    factory = get_session_factory()
    async with factory() as db_session:
        db_session.add(session)
        await db_session.flush()
        await db_session.commit()
        return session


async def get_session_or_none(user_id: int, session_id: int) -> SpeakingSession | None:
    factory = get_session_factory()
    async with factory() as session:
        res = await session.execute(select(SpeakingSession).where(SpeakingSession.id == session_id, SpeakingSession.user_id == user_id))
        return res.scalar_one_or_none()


async def submit_attempt(*, session_id: int, user_id: int, audio: StoredAudio, idempotency_key: str | None) -> dict:
    """Submit a speaking attempt. Returns attempt view + evaluation + feedback message."""
    factory = get_session_factory()
    async with factory() as session:
        res = await session.execute(select(SpeakingSession).where(SpeakingSession.id == session_id, SpeakingSession.user_id == user_id))
        sp = res.scalar_one_or_none()
        if sp is None:
            raise HTTPException(status_code=404, detail="speaking session not found")
        # Captured before any rollback: after a rollback the ORM object is expired
        # and touching an attribute would trigger a lazy load in a sync context.
        sp_id = sp.id

        existing: SpeakingAttempt | None = None
        if idempotency_key:
            eres = await session.execute(select(SpeakingAttempt).where(SpeakingAttempt.idempotency_key == idempotency_key, SpeakingAttempt.user_id == user_id))
            existing = eres.scalar_one_or_none()
        if existing is not None:
            eval_res = await session.execute(select(SpeakingEvaluation).where(SpeakingEvaluation.attempt_id == existing.id).order_by(SpeakingEvaluation.created_at.desc()))
            ev = eval_res.scalars().first()
            return {
                "attempt_id": existing.id,
                "session_id": sp_id,
                "idempotent_replay": True,
                "evaluation_status": existing.evaluation_status.value,
                "evaluation": evaluation_view(ev),
                "feedback": None,
                "message": "Attempt already submitted.",
            }

        settings = get_settings()
        allowed = [m.strip() for m in settings.allowed_audio_mimes.split(",") if m.strip()]
        # browsers append codec parameters, e.g. "audio/webm;codecs=opus"
        mime = (audio.content_type or "").split(";")[0].lower().strip()
        # A missing Content-Type must not bypass the allow-list.
        if mime not in allowed:
            raise HTTPException(status_code=415, detail=f"mime type not allowed: {mime or 'unknown'}")
        if len(audio.data) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="file too large")

        # Voice files are personal data. By default they are NOT written to disk at
        # all: they are transcribed in memory and discarded. When retention is
        # explicitly enabled they are stored OUTSIDE the publicly served media tree.
        orig = _SAFE_NAME.sub("", (audio.filename or "voice").rsplit("/", 1)[-1].rsplit("\\", 1)[-1])[-64:] or "voice"
        stored_path: Path | None = None
        if settings.speaking_store_audio:
            private_dir = _private_audio_dir(settings)
            if private_dir is not None:
                private_dir.mkdir(parents=True, exist_ok=True)
                stored_path = private_dir / f"{user_id}_{secrets.token_hex(8)}_{orig}"
                stored_path.write_bytes(audio.data)

        attempt = SpeakingAttempt(
            user_id=user_id,
            session_id=sp_id,
            voice_file_id=None,
            file_name=orig,
            file_size=len(audio.data),
            mime_type=mime or None,
            evaluation_status=EvaluationStatus.PENDING,
            idempotency_key=idempotency_key,
            created_at=utcnow(),
        )
        session.add(attempt)
        try:
            await session.flush()
        except IntegrityError:
            # A concurrent duplicate with the SAME (user_id, idempotency_key).
            # The constraint is scoped per user, so another learner's key can
            # never land here.
            await session.rollback()
            eres = await session.execute(
                select(SpeakingAttempt).where(
                    SpeakingAttempt.idempotency_key == idempotency_key,
                    SpeakingAttempt.user_id == user_id,
                )
            )
            existing2 = eres.scalar_one_or_none()
            if existing2 is not None:
                ev2_res = await session.execute(
                    select(SpeakingEvaluation)
                    .where(SpeakingEvaluation.attempt_id == existing2.id)
                    .order_by(SpeakingEvaluation.created_at.desc())
                )
                ev2 = ev2_res.scalars().first()
                return {
                    "attempt_id": existing2.id,
                    "session_id": sp_id,
                    "idempotent_replay": True,
                    "evaluation_status": existing2.evaluation_status.value,
                    "evaluation": evaluation_view(ev2),
                    "feedback": None,
                    "message": "Attempt already submitted.",
                }
            # Not a duplicate-key conflict: surface it as a conflict, not a 500.
            raise HTTPException(status_code=409, detail="speaking attempt conflicts with an existing submission") from None

        transcript: TranscriptResult
        try:
            transcript = await get_stt_provider().transcribe(
                audio.data,
                mime_type=mime or "audio/mpeg",
                filename=audio.filename or "voice",
                max_bytes=settings.stt_max_bytes,
            )
        except Exception as exc:  # noqa: BLE001 - provider failure -> honest FAILED, never a 500
            logger.warning("speech transcription failed: %s", exc)
            transcript = TranscriptResult(text=None, provider="unavailable", error=f"stt_error: {exc}")
        finally:
            # Voice data is not needed after transcription unless retention is enabled.
            if stored_path is not None and not settings.speaking_store_audio:
                stored_path.unlink(missing_ok=True)

        attempt.transcript_text = transcript.text
        attempt.transcript_provider = transcript.provider
        attempt.transcript_model = transcript.model
        attempt.duration_sec = transcript.duration_seconds
        if transcript.text is None:
            attempt.evaluation_status = EvaluationStatus.FAILED
            sp.status = SpeakingStatus.FAILED
            sp.finished_at = utcnow()
        else:
            # Evaluate against the learner's actual diagnosed level, not a hard-coded one.
            prof_res = await session.execute(select(LearnerProfile).where(LearnerProfile.user_id == user_id))
            prof = prof_res.scalar_one_or_none()
            cefr_level = (prof.diagnosed_level if prof is not None and prof.diagnosed_level else "A2")
            evaluator = get_speaking_evaluator()
            task_info = SpeakingTaskInfo(
                question=sp.question or "Speak freely.",
                context_type=sp.context_type,
                cefr_level=cefr_level,
                source_id=sp.source_id,
            )
            try:
                result = await evaluator.evaluate(task_info, transcript.text)
            except Exception:  # noqa: BLE001 - provider/validation failure -> honest FAILED
                logger.exception("speaking evaluation failed")
                attempt.evaluation_status = EvaluationStatus.FAILED
                sp.status = SpeakingStatus.FAILED
                sp.finished_at = utcnow()
            else:
                session.add(
                    SpeakingEvaluation(
                        attempt_id=attempt.id,
                        user_id=user_id,
                        provider=result.provider,
                        model=result.model,
                        model_version=result.model_version,
                        prompt_version=result.prompt_version,
                        rubric_version=result.rubric_version,
                        overall_score=result.overall_score,
                        scale_max=result.scale_max,
                        criteria_json={"scores": {"task_completion": result.task_completion, "fluency": result.fluency, "pronunciation": result.pronunciation, "grammar": result.grammar, "vocabulary": result.vocabulary, "coherence": result.coherence}, "comments": result.comments},
                        strengths_json=result.strengths,
                        errors_json=result.errors,
                        recommendations_json=result.recommendations,
                        follow_ups_json=result.follow_ups,
                        explanation=result.explanation,
                        disclaimer=result.disclaimer,
                        confidence=result.confidence,
                        is_official_certification=False,
                        raw_response_json=_sanitize_raw(result.raw),
                        created_at=utcnow(),
                    )
                )
                attempt.evaluation_status = EvaluationStatus.SUCCEEDED
                sp.status = SpeakingStatus.COMPLETED
                sp.finished_at = utcnow()
                # Feed the learner profile so speaking stops reading "not_assessed".
                # The estimate is explicitly indicative (source="learning"), low
                # confidence, and never an official certification.
                indicative = indicative_level(cefr_level, result.overall_score)
                session.add(
                    SkillLevelEstimate(
                        user_id=user_id,
                        skill=Skill.SPEAKING,
                        level=indicative,
                        level_high=None,
                        confidence=round(min(0.4, result.confidence * 0.5), 2),
                        source="learning",
                        assessment_id=None,
                        evidence_json={
                            "kind": "speaking_practice",
                            "attempt_id": attempt.id,
                            "rubric_version": result.rubric_version,
                            "overall_score": result.overall_score,
                            "scale_max": result.scale_max,
                            "note": "Indicative level from a single speaking practice task, not a placement assessment.",
                        },
                        created_at=utcnow(),
                    )
                )
                if prof is not None:
                    snapshot = dict(prof.skill_snapshot or {})
                    snapshot[Skill.SPEAKING.value] = {
                        "level": indicative,
                        "confidence": round(min(0.4, result.confidence * 0.5), 2),
                        "source": "learning",
                    }
                    prof.skill_snapshot = snapshot

        sp.updated_at = utcnow()
        await session.commit()

        res_ev = await session.execute(select(SpeakingEvaluation).where(SpeakingEvaluation.attempt_id == attempt.id).order_by(SpeakingEvaluation.created_at.desc()))
        ev = res_ev.scalars().first()

        message = "Speaking feedback ready." if attempt.evaluation_status == EvaluationStatus.SUCCEEDED and ev is not None else "Automatic feedback is unavailable right now (speech transcription unavailable). Please retry."

        return {
            "attempt_id": attempt.id,
            "session_id": sp_id,
            "idempotent_replay": False,
            "evaluation_status": attempt.evaluation_status.value,
            "evaluation": evaluation_view(ev),
            "feedback": message,
            "message": message,
        }


def evaluation_view(ev: SpeakingEvaluation | None) -> dict | None:
    """Public view of a speaking evaluation (None when no evaluation exists)."""
    if ev is None:
        return None
    return {
        "provider": ev.provider,
        "rubric_version": ev.rubric_version,
        "overall_score": ev.overall_score,
        "scale_max": ev.scale_max,
        "criteria": ev.criteria_json,
        "strengths": ev.strengths_json,
        "errors": ev.errors_json,
        "recommendations": ev.recommendations_json,
        "follow_ups": ev.follow_ups_json,
        "explanation": ev.explanation,
        "disclaimer": ev.disclaimer,
        "confidence": ev.confidence,
        "is_official_certification": ev.is_official_certification,
    }
