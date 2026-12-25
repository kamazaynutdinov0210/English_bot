"""Progress, daily goal, achievements, skill profile."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbDep
from app.models import (
    Achievement,
    CardState,
    DailyGoal,
    LearningActivity,
    LessonProgress,
    ReadingAttempt,
    SkillLevelEstimate,
    UserAchievement,
    UserVocabularyCard,
    WritingSubmission,
    XpEvent,
)
from app.services.engagement import get_or_create_daily_goal
from app.timeutil import local_today, utcnow

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("/today")
async def today(user: CurrentUser, session: DbDep) -> dict:
    tz = user.settings.timezone if user.settings else "UTC"
    day = local_today(tz)
    goal = await get_or_create_daily_goal(session, user, day)
    await session.commit()
    return {
        "local_date": day.isoformat(),
        "new_words_target": goal.new_words_target, "new_words_done": goal.new_words_done,
        "reviews_done": goal.reviews_done, "lessons_done": goal.lessons_done,
        "reading_done": goal.reading_done, "writing_done": goal.writing_done,
        "activities_done": goal.activities_done, "goal_target": goal.goal_target, "goal_met": goal.goal_met,
        "streak": user.current_streak, "total_xp": user.total_xp,
    }


@router.get("/summary")
async def summary(user: CurrentUser, session: DbDep) -> dict:
    uid = user.id

    async def count(model, *conds) -> int:
        r = await session.execute(select(func.count()).select_from(model).where(*conds))
        return int(r.scalar_one())

    lessons_completed = await count(LessonProgress, LessonProgress.user_id == uid, LessonProgress.completed_at.isnot(None))
    reading_done = await count(ReadingAttempt, ReadingAttempt.user_id == uid)
    writing_done = await count(WritingSubmission, WritingSubmission.user_id == uid)
    words_learned = await count(UserVocabularyCard, UserVocabularyCard.user_id == uid, UserVocabularyCard.state == CardState.LEARNED)
    words_total = await count(UserVocabularyCard, UserVocabularyCard.user_id == uid)

    # skill profile
    skills_res = await session.execute(
        select(SkillLevelEstimate).where(SkillLevelEstimate.user_id == uid).order_by(SkillLevelEstimate.created_at.desc())
    )
    skills: dict[str, dict[str, object]] = {}
    for s in skills_res.scalars().all():
        skills.setdefault(s.skill.value, {"level": s.level, "confidence": s.confidence, "level_high": s.level_high})

    # active days last 30
    since = utcnow() - timedelta(days=30)
    active_days_res = await session.execute(
        select(LearningActivity.local_date).where(LearningActivity.user_id == uid, LearningActivity.occurred_at >= since).group_by(LearningActivity.local_date)
    )
    active_days = len(active_days_res.all())

    return {
        "overall_level": user.profile.diagnosed_level if user.profile else None,
        "level_confidence": user.profile.level_confidence if user.profile else None,
        "skills": skills,
        "lessons_completed": lessons_completed,
        "reading_completed": reading_done,
        "writing_submitted": writing_done,
        "words_learned": words_learned,
        "words_total": words_total,
        "streak": user.current_streak, "longest_streak": user.longest_streak, "total_xp": user.total_xp,
        "active_days_last_30": active_days,
        "note": "Overall CEFR is a preliminary estimate, not an official certificate.",
    }


@router.get("/daily-history")
async def daily_history(user: CurrentUser, session: DbDep, days: int = 30) -> list[dict]:
    res = await session.execute(
        select(DailyGoal).where(DailyGoal.user_id == user.id).order_by(DailyGoal.local_date.desc()).limit(days)
    )
    return [
        {"local_date": g.local_date.isoformat(), "activities_done": g.activities_done, "goal_met": g.goal_met,
         "new_words_done": g.new_words_done, "reviews_done": g.reviews_done, "lessons_done": g.lessons_done}
        for g in res.scalars().all()
    ]


@router.get("/xp-history")
async def xp_history(user: CurrentUser, session: DbDep, days: int = Query(30, ge=1, le=366)) -> list[dict]:
    """XP per local day; days without XP are omitted."""
    tz = user.settings.timezone if user.settings else "UTC"
    since = local_today(tz) - timedelta(days=days - 1)
    res = await session.execute(
        select(XpEvent.local_date, func.sum(XpEvent.amount))
        .where(XpEvent.user_id == user.id, XpEvent.local_date >= since)
        .group_by(XpEvent.local_date)
        .order_by(XpEvent.local_date)
    )
    return [{"local_date": d.isoformat(), "xp": int(xp)} for d, xp in res.all()]


@router.get("/achievements")
async def achievements(user: CurrentUser, session: DbDep) -> dict:
    all_res = await session.execute(select(Achievement))
    earned_res = await session.execute(select(UserAchievement.achievement_id).where(UserAchievement.user_id == user.id))
    earned_ids = {r[0] for r in earned_res.all()}
    return {
        "all": [{"id": a.id, "slug": a.slug, "title": a.title, "description": a.description, "icon": a.icon, "earned": a.id in earned_ids} for a in all_res.scalars().all()],
        "earned_count": len(earned_ids),
    }


@router.get("/next-week")
async def next_week(user: CurrentUser, session: DbDep) -> dict:
    # recommendation engine (simple, transparent)
    uid = user.id
    due_res = await session.execute(select(func.count()).select_from(UserVocabularyCard).where(UserVocabularyCard.user_id == uid, UserVocabularyCard.due_at <= utcnow() + timedelta(days=7)))
    due_soon = int(due_res.scalar_one())
    skills = user.profile.skill_snapshot if user.profile else {}
    weak = sorted(skills.items(), key=lambda kv: kv[1].get("level", "A1"))[:2] if skills else []
    return {
        "reviews_due_next_7_days": due_soon,
        "focus_skills": [w[0] for w in weak],
        "recommendations": [
            "Keep your daily goal; short consistent sessions beat cramming.",
            "Clear due reviews before adding many new words." if due_soon else "Add a few new words today.",
        ],
    }

