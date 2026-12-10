"""Admin / CMS. Role-checked server-side; audit-logged. Least privilege.

Roles: SUPER_ADMIN, CONTENT_MANAGER, TEACHER_REVIEWER, SUPPORT, USER.
Support cannot edit content; content manager cannot see personal writing data;
only super admin manages roles. (docs/security.md role matrix.)
"""

from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import AdminUser, ContentManager, DbDep, SuperAdmin, TeacherReviewer, client_ip
from app.config import get_settings
from app.models import (
    AdminRole,
    AssessmentItem,
    AuditLog,
    ContentStatus,
    Course,
    LearningActivity,
    Lesson,
    Quiz,
    QuizQuestion,
    ReadingMaterial,
    User,
    VideoAsset,
    VideoProviderKind,
    VocabularyItem,
    WritingAppeal,
    WritingTask,
)
from app.services.audit import audit

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------- content: courses / lessons ----------

class CourseIn(BaseModel):
    slug: str
    title: str
    description: str | None = None
    cefr_level: str = "A1"
    topic: str | None = None
    order_index: int = 0
    status: ContentStatus = ContentStatus.DRAFT


@router.get("/courses")
async def admin_list_courses(user: ContentManager, session: DbDep) -> list[dict]:
    res = await session.execute(select(Course).order_by(Course.order_index, Course.id))
    return [_course(c) for c in res.scalars().all()]


def _course(c: Course) -> dict:
    return {"id": c.id, "slug": c.slug, "title": c.title, "cefr_level": c.cefr_level, "status": c.status.value, "order_index": c.order_index}


@router.post("/courses")
async def create_course(payload: CourseIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    c = Course(**payload.model_dump())
    session.add(c)
    await session.flush()
    await audit(session, user, "course.create", entity_type="course", entity_id=c.id, ip_address=client_ip(request))
    await session.commit()
    return _course(c)


@router.patch("/courses/{course_id}")
async def update_course(course_id: int, payload: CourseIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(Course).where(Course.id == course_id))
    c = res.scalar_one_or_none()
    if not c:
        raise HTTPException(404, "not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    await audit(session, user, "course.update", entity_type="course", entity_id=c.id, ip_address=client_ip(request))
    await session.commit()
    return _course(c)


@router.post("/courses/{course_id}/publish")
async def publish_course(course_id: int, publish: bool, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(Course).where(Course.id == course_id))
    c = res.scalar_one_or_none()
    if not c:
        raise HTTPException(404, "not found")
    c.status = ContentStatus.PUBLISHED if publish else ContentStatus.UNPUBLISHED
    await audit(session, user, "course.publish" if publish else "course.unpublish", entity_type="course", entity_id=c.id, ip_address=client_ip(request))
    await session.commit()
    return _course(c)


class LessonIn(BaseModel):
    course_id: int
    slug: str
    title: str
    description: str | None = None
    learning_objective: str | None = None
    cefr_level: str = "A1"
    topic: str | None = None
    duration_seconds: int | None = None
    order_index: int = 0
    status: ContentStatus = ContentStatus.DRAFT
    min_watch_ratio: float = Field(0.8, ge=0, le=1)
    require_quiz_pass: bool = True
    quiz_pass_ratio: float = Field(0.6, ge=0, le=1)
    transcript: str | None = None
    vocabulary_json: list = Field(default_factory=list)


@router.get("/lessons")
async def admin_list_lessons(user: ContentManager, session: DbDep, course_id: int | None = None) -> list[dict]:
    stmt = select(Lesson)
    if course_id:
        stmt = stmt.where(Lesson.course_id == course_id)
    res = await session.execute(stmt.order_by(Lesson.order_index, Lesson.id))
    return [_lesson(l) for l in res.scalars().all()]


def _lesson(l: Lesson) -> dict:
    return {"id": l.id, "course_id": l.course_id, "slug": l.slug, "title": l.title, "cefr_level": l.cefr_level, "status": l.status.value, "order_index": l.order_index, "min_watch_ratio": l.min_watch_ratio, "require_quiz_pass": l.require_quiz_pass}


@router.post("/lessons")
async def create_lesson(payload: LessonIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    l = Lesson(**payload.model_dump())
    session.add(l)
    await session.flush()
    # create empty quiz
    session.add(Quiz(owner_type="lesson", owner_id=l.id, title=l.title, pass_ratio=l.quiz_pass_ratio))
    await audit(session, user, "lesson.create", entity_type="lesson", entity_id=l.id, ip_address=client_ip(request))
    await session.commit()
    return _lesson(l)


@router.patch("/lessons/{lesson_id}")
async def update_lesson(lesson_id: int, payload: LessonIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(Lesson).where(Lesson.id == lesson_id))
    l = res.scalar_one_or_none()
    if not l:
        raise HTTPException(404, "not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(l, k, v)
    await audit(session, user, "lesson.update", entity_type="lesson", entity_id=l.id, ip_address=client_ip(request))
    await session.commit()
    return _lesson(l)


@router.post("/lessons/{lesson_id}/publish")
async def publish_lesson(lesson_id: int, publish: bool, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(Lesson).where(Lesson.id == lesson_id))
    l = res.scalar_one_or_none()
    if not l:
        raise HTTPException(404, "not found")
    l.status = ContentStatus.PUBLISHED if publish else ContentStatus.UNPUBLISHED
    await audit(session, user, "lesson.publish" if publish else "lesson.unpublish", entity_type="lesson", entity_id=l.id, ip_address=client_ip(request))
    await session.commit()
    return _lesson(l)


@router.get("/lessons/{lesson_id}")
async def admin_lesson_detail(lesson_id: int, user: ContentManager, session: DbDep) -> dict:
    """Lesson detail for the CMS editor: video asset + quiz questions."""
    res = await session.execute(select(Lesson).where(Lesson.id == lesson_id))
    lesson = res.scalar_one_or_none()
    if lesson is None:
        raise HTTPException(404, "not found")
    vres = await session.execute(select(VideoAsset).where(VideoAsset.lesson_id == lesson_id))
    video = vres.scalar_one_or_none()
    qres = await session.execute(select(Quiz).where(Quiz.owner_type == "lesson", Quiz.owner_id == lesson_id))
    quiz = qres.scalar_one_or_none()
    questions: list[dict] = []
    if quiz is not None:
        qlist = await session.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id).order_by(QuizQuestion.order_index, QuizQuestion.id))
        questions = [_question(q) for q in qlist.scalars().all()]
    return {
        **_lesson(lesson),
        "description": lesson.description,
        "learning_objective": lesson.learning_objective,
        "topic": lesson.topic,
        "duration_seconds": lesson.duration_seconds,
        "quiz_pass_ratio": lesson.quiz_pass_ratio,
        "transcript": lesson.transcript,
        "video": {
            "provider": video.provider.value if video else "none",
            "url": video.url if video else None,
            "external_id": video.external_id if video else None,
            "hls_url": video.hls_url if video else None,
            "poster_url": video.poster_url if video else None,
            "duration_seconds": video.duration_seconds if video else None,
            "embed_allowed": video.embed_allowed if video else True,
        },
        "questions": questions,
    }


def _question(q: QuizQuestion) -> dict:
    return {
        "id": q.id,
        "question_type": q.question_type,
        "prompt": q.prompt,
        "content_json": q.content_json or {},
        "correct_answer": q.correct_answer,
        "explanation": q.explanation,
        "order_index": q.order_index,
        "video_timestamp_sec": q.video_timestamp_sec,
        "subskill": q.subskill,
        "times_answered": q.times_answered,
        "times_correct": q.times_correct,
    }


class VideoAssetIn(BaseModel):
    # Validated against the enum so an unsupported provider returns 422, not a DB error.
    provider: VideoProviderKind = VideoProviderKind.NONE
    external_id: str | None = None
    url: str | None = None
    hls_url: str | None = None
    poster_url: str | None = None
    duration_seconds: int | None = None
    embed_allowed: bool = True
    captions_json: dict = Field(default_factory=dict)
    source: str = "original"
    license: str = "original-for-project"
    license_note: str | None = None
    storage_backend: str | None = None


@router.put("/lessons/{lesson_id}/video")
async def set_video(lesson_id: int, payload: VideoAssetIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(VideoAsset).where(VideoAsset.lesson_id == lesson_id))
    va = res.scalar_one_or_none()
    if va is None:
        va = VideoAsset(lesson_id=lesson_id)
        session.add(va)
    for k, v in payload.model_dump().items():
        setattr(va, k, v)
    await audit(session, user, "video.update", entity_type="lesson", entity_id=lesson_id, ip_address=client_ip(request))
    await session.commit()
    return {"ok": True}


class QuizQuestionIn(BaseModel):
    question_type: str
    prompt: str
    content_json: dict = Field(default_factory=dict)
    correct_answer: object = None
    explanation: str | None = None
    order_index: int = 0
    video_timestamp_sec: float | None = None
    subskill: str | None = None
    cefr_level: str | None = None


@router.post("/lessons/{lesson_id}/questions")
async def add_question(lesson_id: int, payload: QuizQuestionIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    qres = await session.execute(select(Quiz).where(Quiz.owner_type == "lesson", Quiz.owner_id == lesson_id))
    quiz = qres.scalar_one_or_none()
    if quiz is None:
        raise HTTPException(404, "quiz not found")
    q = QuizQuestion(quiz_id=quiz.id, **payload.model_dump())
    session.add(q)
    await session.flush()
    await audit(session, user, "question.create", entity_type="quiz_question", entity_id=q.id, ip_address=client_ip(request))
    await session.commit()
    return {"id": q.id}


# ---------- reading / writing / vocab content ----------

class ReadingIn(BaseModel):
    slug: str
    title: str
    cefr_level: str = "A1"
    topic: str | None = None
    text: str
    material_type: str = "article"
    status: ContentStatus = ContentStatus.DRAFT


@router.get("/reading")
async def admin_list_reading(user: ContentManager, session: DbDep) -> list[dict]:
    res = await session.execute(select(ReadingMaterial).order_by(ReadingMaterial.id))
    out = []
    for m in res.scalars().all():
        qres = await session.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == m.quiz_id)) if m.quiz_id else None
        out.append({
            "id": m.id, "slug": m.slug, "title": m.title, "cefr_level": m.cefr_level, "topic": m.topic,
            "material_type": m.material_type, "status": m.status.value, "word_count": m.word_count,
            "questions_count": len(qres.scalars().all()) if qres is not None else 0,
        })
    return out


@router.get("/reading/{material_id}")
async def admin_reading_detail(material_id: int, user: ContentManager, session: DbDep) -> dict:
    res = await session.execute(select(ReadingMaterial).where(ReadingMaterial.id == material_id))
    m = res.scalar_one_or_none()
    if m is None:
        raise HTTPException(404, "not found")
    questions: list[dict] = []
    if m.quiz_id:
        qlist = await session.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == m.quiz_id).order_by(QuizQuestion.order_index, QuizQuestion.id))
        questions = [_question(q) for q in qlist.scalars().all()]
    return {
        "id": m.id, "slug": m.slug, "title": m.title, "cefr_level": m.cefr_level, "topic": m.topic,
        "text": m.text, "material_type": m.material_type, "status": m.status.value,
        "word_count": m.word_count, "questions": questions,
    }


@router.post("/reading")
async def create_reading(payload: ReadingIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    m = ReadingMaterial(**payload.model_dump(), word_count=len(payload.text.split()))
    session.add(m)
    await session.flush()
    quiz = Quiz(owner_type="reading", owner_id=m.id, title=m.title)
    session.add(quiz)
    await session.flush()
    m.quiz_id = quiz.id
    await audit(session, user, "reading.create", entity_type="reading", entity_id=m.id, ip_address=client_ip(request))
    await session.commit()
    return {"id": m.id}


@router.post("/reading/{material_id}/questions")
async def add_reading_question(material_id: int, payload: QuizQuestionIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(ReadingMaterial).where(ReadingMaterial.id == material_id))
    m = res.scalar_one_or_none()
    if not m or not m.quiz_id:
        raise HTTPException(404, "not found")
    q = QuizQuestion(quiz_id=m.quiz_id, **payload.model_dump())
    session.add(q)
    await session.flush()
    await audit(session, user, "reading.question.create", entity_type="reading", entity_id=material_id, ip_address=client_ip(request))
    await session.commit()
    return {"id": q.id}


class WritingTaskIn(BaseModel):
    slug: str
    title: str
    instruction: str
    task_type: str = "paragraph"
    cefr_level: str = "A2"
    target_text_type: str | None = None
    recommended_word_count_min: int | None = None
    recommended_word_count_max: int | None = None
    time_guidance_minutes: int | None = None
    status: ContentStatus = ContentStatus.DRAFT
    source_material: str | None = None


@router.post("/writing-tasks")
async def create_writing_task(payload: WritingTaskIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    t = WritingTask(**payload.model_dump())
    session.add(t)
    await session.flush()
    await audit(session, user, "writing_task.create", entity_type="writing_task", entity_id=t.id, ip_address=client_ip(request))
    await session.commit()
    return {"id": t.id}


class VocabIn(BaseModel):
    english: str
    ipa: str | None = None
    part_of_speech: str | None = None
    definition_en: str | None = None
    translations_json: dict = Field(default_factory=dict)
    example_en: str | None = None
    example_translations_json: dict = Field(default_factory=dict)
    collocations_json: list = Field(default_factory=list)
    cefr_level: str = "A1"
    topics_json: list = Field(default_factory=list)
    audio_url: str | None = None
    image_url: str | None = None
    emoji: str | None = None


@router.get("/writing-tasks")
async def admin_list_writing_tasks(user: ContentManager, session: DbDep) -> list[dict]:
    res = await session.execute(select(WritingTask).order_by(WritingTask.id))
    return [
        {
            "id": t.id, "slug": t.slug, "title": t.title, "task_type": t.task_type, "cefr_level": t.cefr_level,
            "status": t.status.value, "recommended_word_count_min": t.recommended_word_count_min,
            "recommended_word_count_max": t.recommended_word_count_max, "time_guidance_minutes": t.time_guidance_minutes,
        }
        for t in res.scalars().all()
    ]


@router.get("/vocabulary")
async def admin_list_vocabulary(user: ContentManager, session: DbDep, limit: int = 200, offset: int = 0) -> dict:
    """Paged vocabulary list for the CMS. Returns items plus total count."""
    total_res = await session.execute(select(func.count()).select_from(VocabularyItem))
    total = int(total_res.scalar_one())
    res = await session.execute(
        select(VocabularyItem).order_by(VocabularyItem.key).limit(limit).offset(offset)
    )
    items = [
        {
            "id": v.id, "key": v.key, "english": v.english, "ipa": v.ipa, "part_of_speech": v.part_of_speech,
            "definition_en": v.definition_en, "cefr_level": v.cefr_level, "emoji": v.emoji,
            "image_url": v.image_url, "audio_url": v.audio_url, "source": v.source, "license": v.license,
        }
        for v in res.scalars().all()
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("/vocabulary")
async def create_vocab(payload: VocabIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    from app.services.vocab_srs import normalize_word

    key = normalize_word(payload.english)
    existing = await session.execute(select(VocabularyItem).where(VocabularyItem.key == key))
    if existing.scalar_one_or_none():
        raise HTTPException(409, "word already exists")
    v = VocabularyItem(key=key, **payload.model_dump())
    session.add(v)
    await session.flush()
    await audit(session, user, "vocab.create", entity_type="vocab", entity_id=v.id, ip_address=client_ip(request))
    await session.commit()
    return {"id": v.id}


# ---------- placement item management ----------

class AssessmentItemIn(BaseModel):
    assessment_id: int
    external_id: str
    skill: str
    cefr_level: str
    item_type: str
    prompt: str
    content_json: dict = Field(default_factory=dict)
    correct_answer: object = None
    explanation: str | None = None
    difficulty: float = Field(0.5, ge=0, le=1)


@router.post("/assessment-items")
async def create_assessment_item(payload: AssessmentItemIn, user: ContentManager, session: DbDep, request: Request) -> dict:
    item = AssessmentItem(**payload.model_dump())
    session.add(item)
    await session.flush()
    await audit(session, user, "assessment_item.create", entity_type="assessment_item", entity_id=item.id, ip_address=client_ip(request))
    await session.commit()
    return {"id": item.id}


@router.get("/assessment-items/problem-report")
async def problem_items(user: ContentManager, session: DbDep) -> list[dict]:
    # admin-only; not personal data
    res = await session.execute(select(AssessmentItem).order_by(AssessmentItem.id))
    return [{"id": i.id, "external_id": i.external_id, "pvalue": i.pvalue, "discrimination": i.discrimination, "skill": i.skill.value, "cefr_level": i.cefr_level} for i in res.scalars().all()]


# ---------- writing review ----------

@router.get("/writing-appeals")
async def list_appeals(user: TeacherReviewer, session: DbDep) -> list[dict]:
    res = await session.execute(select(WritingAppeal).order_by(WritingAppeal.created_at.desc()).limit(100))
    return [{"id": a.id, "user_id": a.user_id, "evaluation_id": a.evaluation_id, "comment": a.comment, "status": a.status} for a in res.scalars().all()]


@router.post("/writing-appeals/{appeal_id}/resolve")
async def resolve_appeal(appeal_id: int, user: TeacherReviewer, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(WritingAppeal).where(WritingAppeal.id == appeal_id))
    a = res.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "not found")
    a.status = "reviewed"
    await audit(session, user, "writing_appeal.resolve", entity_type="writing_appeal", entity_id=a.id, ip_address=client_ip(request))
    await session.commit()
    return {"ok": True}


# ---------- users & roles ----------

@router.get("/users")
async def list_users(user: SuperAdmin, session: DbDep, limit: int = 100) -> list[dict]:
    res = await session.execute(select(User).order_by(User.id).limit(limit))
    return [
        {"id": u.id, "telegram_id": u.telegram_id, "username": u.username, "account_status": u.account_status, "admin_role": u.admin_role.value if u.admin_role else None}
        for u in res.scalars().all()
    ]


class RoleIn(BaseModel):
    admin_role: AdminRole | None


@router.post("/users/{user_id}/role")
async def set_role(user_id: int, payload: RoleIn, user: SuperAdmin, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(User).where(User.id == user_id))
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(404, "not found")
    target.admin_role = payload.admin_role
    await audit(session, user, "user.role.set", entity_type="user", entity_id=target.id, detail={"role": payload.admin_role.value if payload.admin_role else None}, ip_address=client_ip(request))
    await session.commit()
    return {"ok": True}


# ---------- analytics ----------

@router.get("/stats/overview")
async def stats_overview(user: AdminUser, session: DbDep) -> dict:
    async def count(model, *conds) -> int:
        r = await session.execute(select(func.count()).select_from(model).where(*conds))
        return int(r.scalar_one())

    total_users = await count(User)
    active = await count(User, User.account_status == "active")
    lessons_pub = await count(Lesson, Lesson.status == ContentStatus.PUBLISHED)
    events = await count(LearningActivity)
    return {
        "total_users": total_users, "active_users": active, "published_lessons": lessons_pub, "learning_events": events,
    }


@router.get("/audit")
async def audit_log(user: SuperAdmin, session: DbDep, limit: int = 100) -> list[dict]:
    res = await session.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))
    return [{"id": a.id, "actor_user_id": a.actor_user_id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "created_at": a.created_at.isoformat()} for a in res.scalars().all()]


# ---------- content import/export ----------

@router.get("/export/vocabulary")
async def export_vocab(user: ContentManager, session: DbDep) -> list[dict]:
    res = await session.execute(select(VocabularyItem).order_by(VocabularyItem.key))
    return [
        {"english": v.english, "ipa": v.ipa, "part_of_speech": v.part_of_speech, "definition_en": v.definition_en,
         "translations_json": v.translations_json, "example_en": v.example_en, "example_translations_json": v.example_translations_json,
         "collocations_json": v.collocations_json, "cefr_level": v.cefr_level, "topics_json": v.topics_json, "source": v.source, "license": v.license}
        for v in res.scalars().all()
    ]

# ---------- publish toggles (reading/writing) ----------

@router.post("/reading/{material_id}/publish")
async def publish_reading(material_id: int, publish: bool, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(ReadingMaterial).where(ReadingMaterial.id == material_id))
    m = res.scalar_one_or_none()
    if not m:
        raise HTTPException(404, "not found")
    m.status = ContentStatus.PUBLISHED if publish else ContentStatus.UNPUBLISHED
    await audit(session, user, "reading.publish" if publish else "reading.unpublish", entity_type="reading", entity_id=m.id, ip_address=client_ip(request))
    await session.commit()
    return {"ok": True, "status": m.status.value}


@router.post("/writing-tasks/{task_id}/publish")
async def publish_writing_task(task_id: int, publish: bool, user: ContentManager, session: DbDep, request: Request) -> dict:
    res = await session.execute(select(WritingTask).where(WritingTask.id == task_id))
    t = res.scalar_one_or_none()
    if not t:
        raise HTTPException(404, "not found")
    t.status = ContentStatus.PUBLISHED if publish else ContentStatus.UNPUBLISHED
    await audit(session, user, "writing_task.publish" if publish else "writing_task.unpublish", entity_type="writing_task", entity_id=t.id, ip_address=client_ip(request))
    await session.commit()
    return {"ok": True, "status": t.status.value}


# ---------- safe transactional bulk import (JSON) ----------

class VocabImportItem(BaseModel):
    english: str
    ipa: str | None = None
    part_of_speech: str | None = None
    definition_en: str | None = None
    translations_json: dict = Field(default_factory=dict)
    example_en: str | None = None
    example_translations_json: dict = Field(default_factory=dict)
    collocations_json: list = Field(default_factory=list)
    cefr_level: str = "A1"
    topics_json: list = Field(default_factory=list)
    audio_url: str | None = None
    image_url: str | None = None
    emoji: str | None = None
    source: str = "imported"
    license: str = "original-for-project"


@router.post("/import/vocabulary")
async def import_vocabulary(items: list[VocabImportItem], user: ContentManager, session: DbDep, request: Request) -> dict:
    """Transactional JSON import. Validates; rejects invalid set without touching DB."""
    from app.services.vocab_srs import normalize_word

    if not items:
        raise HTTPException(400, "empty import")
    keys = [normalize_word(i.english) for i in items]
    if any(not k for k in keys):
        raise HTTPException(422, "empty english key")
    if len(set(keys)) != len(keys):
        raise HTTPException(422, "duplicate keys within import")
    added, skipped = 0, 0
    try:
        async with session.begin_nested():
            for item, key in zip(items, keys, strict=True):
                existing = await session.execute(select(VocabularyItem).where(VocabularyItem.key == key))
                if existing.scalar_one_or_none():
                    skipped += 1
                    continue
                session.add(VocabularyItem(key=key, **item.model_dump()))
                added += 1
            await session.flush()
    except Exception as exc:  # noqa: BLE001
        await session.rollback()
        raise HTTPException(422, f"import rejected: {exc}") from exc
    await audit(session, user, "vocab.import", detail={"added": added, "skipped": skipped, "total": len(items)}, ip_address=client_ip(request))
    await session.commit()
    return {"added": added, "skipped": skipped, "total": len(items)}



# ---------- CSV export / import (safe, transactional) ----------

CSV_VOCAB_COLUMNS = [
    "english", "ipa", "part_of_speech", "definition_en", "example_en", "cefr_level",
    "translations_json", "example_translations_json", "collocations_json", "topics_json",
    "audio_url", "image_url", "emoji", "source", "license",
]


@router.get("/export/vocabulary.csv")
async def export_vocab_csv(user: ContentManager, session: DbDep):
    from fastapi.responses import PlainTextResponse

    res = await session.execute(select(VocabularyItem).order_by(VocabularyItem.key))
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_VOCAB_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for v in res.scalars().all():
        writer.writerow(
            {
                "english": v.english, "ipa": v.ipa or "", "part_of_speech": v.part_of_speech or "",
                "definition_en": v.definition_en or "", "example_en": v.example_en or "", "cefr_level": v.cefr_level,
                "translations_json": json.dumps(v.translations_json or {}, ensure_ascii=False),
                "example_translations_json": json.dumps(v.example_translations_json or {}, ensure_ascii=False),
                "collocations_json": json.dumps(v.collocations_json or [], ensure_ascii=False),
                "topics_json": json.dumps(v.topics_json or [], ensure_ascii=False),
                "audio_url": v.audio_url or "", "image_url": v.image_url or "", "emoji": v.emoji or "",
                "source": v.source, "license": v.license,
            }
        )
    return PlainTextResponse(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=vocabulary.csv"})


def _json_cell(value: str, default):
    value = (value or "").strip()
    if not value:
        return default
    try:
        parsed = json.loads(value)
        return parsed
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON cell: {value[:80]}") from exc


@router.post("/import/vocabulary.csv")
async def import_vocab_csv(file: UploadFile, user: ContentManager, session: DbDep, request: Request) -> dict:
    """Safe CSV import: header check, per-row validation, size cap, transactional all-or-nothing."""
    from app.services.vocab_srs import normalize_word

    settings = get_settings()
    raw = await file.read(settings.max_upload_bytes + 1)
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(413, "file too large")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "CSV must be UTF-8") from exc

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or "english" not in reader.fieldnames:
        raise HTTPException(422, "CSV must have a header including 'english'")

    prepared: list[tuple[str, dict]] = []
    seen: set[str] = set()
    errors: list[str] = []
    for lineno, row in enumerate(reader, start=2):
        english = (row.get("english") or "").strip()
        key = normalize_word(english)
        if not key:
            errors.append(f"line {lineno}: empty english")
            continue
        if key in seen:
            errors.append(f"line {lineno}: duplicate key '{key}'")
            continue
        seen.add(key)
        try:
            fields = {
                "english": english,
                "ipa": (row.get("ipa") or "").strip() or None,
                "part_of_speech": (row.get("part_of_speech") or "").strip() or None,
                "definition_en": (row.get("definition_en") or "").strip() or None,
                "example_en": (row.get("example_en") or "").strip() or None,
                "cefr_level": (row.get("cefr_level") or "A1").strip() or "A1",
                "translations_json": _json_cell(row.get("translations_json", ""), {}),
                "example_translations_json": _json_cell(row.get("example_translations_json", ""), {}),
                "collocations_json": _json_cell(row.get("collocations_json", ""), []),
                "topics_json": _json_cell(row.get("topics_json", ""), []),
                "audio_url": (row.get("audio_url") or "").strip() or None,
                "image_url": (row.get("image_url") or "").strip() or None,
                "emoji": (row.get("emoji") or "").strip() or None,
                "source": (row.get("source") or "imported").strip() or "imported",
                "license": (row.get("license") or "original-for-project").strip() or "original-for-project",
            }
        except ValueError as exc:
            errors.append(f"line {lineno}: {exc}")
            continue
        prepared.append((key, fields))

    if errors:
        raise HTTPException(422, {"errors": errors[:50], "count": len(errors)})

    added, skipped = 0, 0
    try:
        async with session.begin_nested():
            for key, fields in prepared:
                existing = await session.execute(select(VocabularyItem).where(VocabularyItem.key == key))
                if existing.scalar_one_or_none():
                    skipped += 1
                    continue
                session.add(VocabularyItem(key=key, **fields))
                added += 1
            await session.flush()
    except Exception as exc:  # noqa: BLE001
        await session.rollback()
        raise HTTPException(422, f"import rejected: {exc}") from exc
    await audit(session, user, "vocab.import.csv", detail={"added": added, "skipped": skipped, "total": len(prepared)}, ip_address=client_ip(request))
    await session.commit()
    return {"added": added, "skipped": skipped, "total": len(prepared)}


