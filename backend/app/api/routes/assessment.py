"""Placement assessment flow."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbDep
from app.models import (
    Assessment,
    AssessmentAnswer,
    AssessmentAttempt,
    AssessmentItem,
    ContentStatus,
    LearningEventType,
    Skill,
    SkillLevelEstimate,
)
from app.services.assessment import (
    CALIBRATED_SCORING_VERSION,
    SCORING_VERSION,
    ItemOutcome,
    combine_overall,
    estimate_skill,
    objective_answer_correct,
)
from app.services.engagement import grant_xp, record_activity
from app.services.writing_eval import WritingTaskInfo, get_evaluator
from app.timeutil import utcnow

router = APIRouter(prefix="/assessment", tags=["assessment"])

WRITING_SCORE_SCALE = 4.0


def _item_public(item: AssessmentItem) -> dict:
    """Never expose correct answers before attempt completion."""
    content = {k: v for k, v in (item.content_json or {}).items() if k not in {"correct_answer"} and not k.startswith("transcript_hint") and k != "answer_key"}
    return {
        "id": item.id,
        "external_id": item.external_id,
        "skill": item.skill.value,
        "cefr_level": item.cefr_level,
        "subskill": item.subskill,
        "item_type": item.item_type,
        "prompt": item.prompt,
        "content": content,
        # NOTE: correct_answer + explanation intentionally withheld until results
    }


@router.get("/current")
async def get_current(user: CurrentUser, session: DbDep) -> dict:
    res = await session.execute(select(Assessment).where(Assessment.status == ContentStatus.PUBLISHED).order_by(Assessment.id))
    assessment = res.scalars().first()
    if assessment is None:
        raise HTTPException(status_code=404, detail="no assessment available")
    items_res = await session.execute(select(AssessmentItem).where(AssessmentItem.assessment_id == assessment.id).order_by(AssessmentItem.id))
    items = items_res.scalars().all()
    # any in-progress attempt?
    att_res = await session.execute(
        select(AssessmentAttempt).where(AssessmentAttempt.user_id == user.id, AssessmentAttempt.assessment_id == assessment.id, AssessmentAttempt.status == "in_progress")
    )
    attempt = att_res.scalar_one_or_none()
    return {
        "assessment": {
            "id": assessment.id,
            "slug": assessment.slug,
            "title": assessment.title,
            "description": assessment.description,
            "version": assessment.version,
            "methodology_note": assessment.methodology_note,
        },
        "items": [_item_public(i) for i in items],
        "in_progress_attempt_id": attempt.id if attempt else None,
        "honesty": {
            "official_certificate": False,
            "psychometrically_calibrated": False,
            "note": "Preliminary placement estimate; not an official CEFR certificate.",
        },
    }


@router.post("/attempts")
async def start_attempt(user: CurrentUser, session: DbDep, idempotency_key: str | None = None) -> dict:
    res = await session.execute(select(Assessment).where(Assessment.status == ContentStatus.PUBLISHED).order_by(Assessment.id))
    assessment = res.scalars().first()
    if assessment is None:
        raise HTTPException(status_code=404, detail="no assessment available")
    # reuse in-progress attempt (idempotent)
    existing = await session.execute(
        select(AssessmentAttempt).where(AssessmentAttempt.user_id == user.id, AssessmentAttempt.assessment_id == assessment.id, AssessmentAttempt.status == "in_progress")
    )
    att = existing.scalar_one_or_none()
    if att:
        return {"attempt_id": att.id}
    if idempotency_key:
        key_res = await session.execute(select(AssessmentAttempt).where(AssessmentAttempt.idempotency_key == idempotency_key))
        prev = key_res.scalar_one_or_none()
        if prev:
            return {"attempt_id": prev.id}
    att = AssessmentAttempt(user_id=user.id, assessment_id=assessment.id, started_at=utcnow(), status="in_progress", idempotency_key=idempotency_key)
    session.add(att)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await session.execute(
            select(AssessmentAttempt).where(AssessmentAttempt.user_id == user.id, AssessmentAttempt.assessment_id == assessment.id, AssessmentAttempt.status == "in_progress")
        )
        att = existing.scalar_one()
    return {"attempt_id": att.id}


class AnswerIn(BaseModel):
    item_id: int
    answer: dict | list | str | None = None


class AnswerBatch(BaseModel):
    answers: list[AnswerIn] = Field(default_factory=list)


@router.post("/attempts/{attempt_id}/answers")
async def submit_answers(attempt_id: int, payload: AnswerBatch, user: CurrentUser, session: DbDep) -> dict:
    att = await _get_owned_attempt(session, attempt_id, user.id)
    if att.status != "in_progress":
        raise HTTPException(status_code=409, detail="attempt not in progress")
    for a in payload.answers:
        # upsert answer
        existing = await session.execute(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt_id, AssessmentAnswer.item_id == a.item_id))
        row = existing.scalar_one_or_none()
        if row:
            row.answer_json = a.answer
            row.answered_at = utcnow()
        else:
            session.add(AssessmentAnswer(attempt_id=attempt_id, user_id=user.id, item_id=a.item_id, answer_json=a.answer, answered_at=utcnow()))
    await session.commit()
    return {"ok": True, "saved": len(payload.answers)}


async def _get_owned_attempt(session: DbDep, attempt_id: int, user_id: int) -> AssessmentAttempt:
    res = await session.execute(select(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id, AssessmentAttempt.user_id == user_id))
    att = res.scalar_one_or_none()
    if att is None:
        raise HTTPException(status_code=404, detail="attempt not found")
    return att


@router.post("/attempts/{attempt_id}/finish")
async def finish_attempt(attempt_id: int, user: CurrentUser, session: DbDep) -> dict:
    att = await _get_owned_attempt(session, attempt_id, user.id)
    if att.status == "completed":
        return att.profile_json  # idempotent

    items_res = await session.execute(select(AssessmentItem).where(AssessmentItem.assessment_id == att.assessment_id))
    items = {i.id: i for i in items_res.scalars().all()}
    ans_res = await session.execute(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt_id))
    answers = {a.item_id: a for a in ans_res.scalars().all()}

    outcomes: list[ItemOutcome] = []
    total_items = len(items)
    total_correct = 0
    evaluator = get_evaluator()
    calibrated = any(i.discrimination is not None for i in items.values())
    scoring_version = CALIBRATED_SCORING_VERSION if calibrated else SCORING_VERSION

    for item_id, item in items.items():
        ans = answers.get(item_id)
        given = ans.answer_json if ans else None
        if item.item_type == "writing":
            # score short writing sample with transparent rubric → 0..1
            score01 = 0.0
            eval_json: dict = {}
            text = given if isinstance(given, str) else ""
            if text.strip():
                task = WritingTaskInfo(
                    title=item.prompt,
                    instruction=item.prompt,
                    task_type="writing",
                    cefr_level=item.cefr_level,
                    recommended_word_count_min=(item.content_json or {}).get("recommended_word_count_min"),
                    recommended_word_count_max=(item.content_json or {}).get("recommended_word_count_max"),
                )
                try:
                    res = await evaluator.evaluate(task, text)
                    score01 = max(0.0, min(1.0, res.overall_score / WRITING_SCORE_SCALE))
                    eval_json = {"provider": res.provider, "overall": res.overall_score, "criteria": res.criteria, "confidence": res.confidence, "notes": res.notes}
                except Exception as exc:  # noqa: BLE001
                    score01 = 0.0
                    eval_json = {"error": str(exc)[:300]}
            outcomes.append(ItemOutcome(skill=item.skill, cefr_level=item.cefr_level, difficulty=item.difficulty, score=score01, max_score=1.0, discrimination=item.discrimination))
            correct = score01 >= 0.5
            if ans:
                ans.is_correct = None  # open item; score stored
                ans.score = score01
                ans.evaluation_json = eval_json
            if correct:
                total_correct += 1
        else:
            correct = objective_answer_correct(item.correct_answer, given)
            outcomes.append(ItemOutcome(skill=item.skill, cefr_level=item.cefr_level, difficulty=item.difficulty, score=1.0 if correct else 0.0, max_score=1.0, discrimination=item.discrimination))
            if correct:
                total_correct += 1
            if ans:
                ans.is_correct = correct
                ans.score = 1.0 if correct else 0.0
                ans.evaluation_json = {"explanation": item.explanation}  # revealed after finish

    # per-skill results
    skills = [s for s in Skill]
    skill_results = [estimate_skill(outcomes, s, calibrated=calibrated) for s in skills]
    speaking_assessed = any(o.skill == Skill.SPEAKING for o in outcomes)
    placement = combine_overall(skill_results, speaking_assessed=speaking_assessed)

    profile_json = {
        "overall_level": placement.overall_level,
        "overall_level_high": placement.overall_level_high,
        "overall_confidence": placement.overall_confidence,
        "skills": [
            {
                "skill": s.skill.value, "level": s.level, "level_high": s.level_high, "confidence": s.confidence,
                "items_total": s.items_total, "accuracy": s.accuracy, "buckets": s.buckets, "notes": s.notes,
                "calibrated": s.calibrated,
            }
            for s in placement.skills
        ],
        "assessed_skills": placement.assessed_skills,
        "missing_skills": placement.missing_skills,
        "strong_skills": placement.strong_skills,
        "weak_skills": placement.weak_skills,
        "recommendations": placement.recommendations,
        "note": placement.note,
        "official_certificate": False,
        "psychometrically_calibrated": calibrated,
        "scoring_version": scoring_version,
        # per-item review revealed after completion
        "items": [
            {
                "item_id": item.id, "external_id": item.external_id, "skill": item.skill.value,
                "correct_answer": item.correct_answer, "explanation": item.explanation,
                "your_answer": (answers[item.id].answer_json if item.id in answers else None),
                "is_correct": (answers[item.id].is_correct if item.id in answers else None),
                "score": (answers[item.id].score if item.id in answers else 0.0),
            }
            for item in items.values()
        ],
    }

    att.total_items = total_items
    att.total_correct = total_correct
    att.finished_at = utcnow()
    att.status = "completed"
    att.overall_level = placement.overall_level
    att.overall_level_high = placement.overall_level_high
    att.overall_confidence = placement.overall_confidence
    att.skill_scores_json = profile_json["skills"]  # type: ignore[assignment]
    att.profile_json = profile_json
    att.scoring_version = scoring_version

    # persist per-skill estimates
    for s in placement.skills:
        if s.level == "not_assessed":
            continue
        session.add(
            SkillLevelEstimate(
                user_id=user.id, skill=s.skill, level=s.level, level_high=s.level_high, confidence=s.confidence,
                source="placement", assessment_id=att.id, evidence_json={"items_total": s.items_total, "accuracy": s.accuracy}, created_at=utcnow(),
            )
        )

    # update learner profile
    prof = user.profile
    if prof:
        prof.diagnosed_level = placement.overall_level
        prof.level_confidence = placement.overall_confidence
        prof.last_assessment_id = att.id
        prof.skill_snapshot = {s.skill.value: {"level": s.level, "confidence": s.confidence} for s in placement.skills}
        prof.onboarding_completed = True

    await record_activity(session, user, LearningEventType.ASSESSMENT_COMPLETED, event_key=f"assessment:{att.id}", entity_type="assessment", entity_id=att.assessment_id, payload={"overall": placement.overall_level})
    await grant_xp(session, user, 20, "assessment_completed", event_key=f"xp:assessment:{att.id}")
    await session.commit()
    return profile_json


@router.get("/attempts/{attempt_id}")
async def get_attempt(attempt_id: int, user: CurrentUser, session: DbDep) -> dict:
    att = await _get_owned_attempt(session, attempt_id, user.id)
    return att.profile_json or {"status": att.status}


@router.get("/history")
async def history(user: CurrentUser, session: DbDep) -> list[dict]:
    res = await session.execute(select(AssessmentAttempt).where(AssessmentAttempt.user_id == user.id, AssessmentAttempt.status == "completed").order_by(AssessmentAttempt.finished_at.desc()))
    return [
        {"id": a.id, "overall_level": a.overall_level, "overall_confidence": a.overall_confidence, "finished_at": a.finished_at.isoformat() if a.finished_at else None}
        for a in res.scalars().all()
    ]


