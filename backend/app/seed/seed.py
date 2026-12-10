"""Idempotent seed loader for original content + achievements."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Assessment,
    AssessmentItem,
    ContentStatus,
    Course,
    Lesson,
    Quiz,
    QuizQuestion,
    ReadingMaterial,
    Skill,
    VideoAsset,
    VideoProviderKind,
    VocabularyItem,
    WritingTask,
)
from app.services.engagement import SEED_ACHIEVEMENTS
from app.services.vocab_srs import normalize_word

CONTENT = Path(__file__).resolve().parent / "content"
ASSETS_URL_PREFIX = "/seed-assets"

logger = logging.getLogger("seed")


async def seed_all(session: AsyncSession, *, asset_base_url: str | None = None) -> dict:
    counts = {}
    counts["achievements"] = await _seed_achievements(session)
    counts["vocabulary"] = await _seed_vocab(session)
    counts["assessment_items"] = await _seed_assessment(session)
    counts["courses"] = await _seed_courses(session)
    counts["reading"] = await _seed_reading(session)
    counts["writing"] = await _seed_writing(session)
    await session.commit()
    return counts


async def _seed_achievements(session: AsyncSession) -> int:
    n = 0
    for a in SEED_ACHIEVEMENTS:
        from app.models import Achievement

        existing = await session.execute(select(Achievement).where(Achievement.slug == a["slug"]))
        if existing.scalar_one_or_none():
            continue
        session.add(Achievement(**a))
        n += 1
    await session.flush()
    return n


async def _seed_vocab(session: AsyncSession) -> int:
    data = json.loads((CONTENT / "vocab.json").read_text(encoding="utf-8"))
    # Make sure original illustrations exist for every seeded word (idempotent,
    # deterministic, no network). Guarantees image cards work in every deployment.
    try:
        from app.seed.generate_media import generate_vocab_images

        generate_vocab_images()
    except Exception as exc:  # noqa: BLE001 - media generation is optional, never block seeding
        logger.warning("vocabulary illustration generation skipped: %s", exc)
    n = 0
    for v in data:
        key = normalize_word(v["english"])
        existing = await session.execute(select(VocabularyItem).where(VocabularyItem.key == key))
        found = existing.scalar_one_or_none()
        audio_path = ASSETS_URL_PREFIX + "/audio/word_" + key.replace(" ", "_") + ".wav"
        image_file = Path(__file__).resolve().parent / "assets" / "images" / f"word_{key.replace(' ', '_')}.svg"  # noqa: ASYNC240
        image_path = ASSETS_URL_PREFIX + "/images/word_" + key.replace(" ", "_") + ".svg"
        has_image = image_file.exists()
        if found is not None:
            # Backfill assets added by later content revisions (no duplicates).
            # Only seed-owned items are refreshed; admin/imported items are never overwritten.
            changed = False
            if found.source == "original":
                if v.get("ipa") and found.ipa != v["ipa"]:
                    found.ipa = v["ipa"]
                    found.ipa_verified = bool(v.get("ipa_verified", False))
                    changed = True
                if has_image and found.image_url != image_path:
                    found.image_url = image_path
                    found.image_alt = v.get("definition_en") or v["english"]
                    found.asset_status = "full"
                    changed = True
            if changed:
                n += 1
            continue
        session.add(
            VocabularyItem(
                key=key,
                english=v["english"],
                ipa=v.get("ipa"),
                ipa_verified=bool(v.get("ipa_verified", False)),
                part_of_speech=v.get("part_of_speech"),
                definition_en=v.get("definition_en"),
                translations_json=v.get("translations", {}),
                example_en=v.get("example_en"),
                example_translations_json=v.get("example_translations", {}),
                collocations_json=v.get("collocations", []),
                cefr_level=v.get("cefr_level", "A1"),
                topics_json=v.get("topics", []),
                emoji=v.get("emoji"),
                audio_url=audio_path,
                image_url=image_path if has_image else None,
                image_alt=v.get("definition_en") or v["english"],
                source="original",
                license="original-for-project",
                asset_status="full" if has_image else "audio_generated",
            )
        )
        n += 1
    await session.flush()
    return n


async def _seed_assessment(session: AsyncSession) -> int:
    data = json.loads((CONTENT / "placement.json").read_text(encoding="utf-8"))
    slug = data["slug"]
    existing = await session.execute(select(Assessment).where(Assessment.slug == slug))
    assessment = existing.scalar_one_or_none()
    if assessment is None:
        assessment = Assessment(
            slug=slug, title=data["title"], description=data["description"], version=data["version"],
            status=ContentStatus.PUBLISHED, methodology_note=data["methodology_note"], scoring_config=data["scoring_config"],
            source=data["source"], license=data["license"],
        )
        session.add(assessment)
        await session.flush()
    n = 0
    for item in data["items"]:
        ex = await session.execute(select(AssessmentItem).where(AssessmentItem.assessment_id == assessment.id, AssessmentItem.external_id == item["external_id"]))
        if ex.scalar_one_or_none():
            continue
        session.add(
            AssessmentItem(
                assessment_id=assessment.id, external_id=item["external_id"], skill=Skill(item["skill"]), cefr_level=item["cefr_level"],
                subskill=item.get("subskill"), item_type=item["item_type"], prompt=item["prompt"], content_json=item.get("content_json", {}),
                correct_answer=item.get("correct_answer"), explanation=item.get("explanation"), difficulty=item.get("difficulty", 0.5),
                source="original", license="original-for-project",
            )
        )
        n += 1
    await session.flush()
    return n


async def _seed_courses(session: AsyncSession) -> int:
    data = json.loads((CONTENT / "courses.json").read_text(encoding="utf-8"))
    n = 0
    for c in data["courses"]:
        ex = await session.execute(select(Course).where(Course.slug == c["slug"]))
        course = ex.scalar_one_or_none()
        if course is None:
            course = Course(
                slug=c["slug"], title=c["title"], description=c.get("description"), cefr_level=c["cefr_level"], topic=c.get("topic"),
                order_index=c.get("order_index", 0), status=ContentStatus(c["status"]), source=c["source"], license=c["license"],
            )
            session.add(course)
            await session.flush()
            n += 1
        for l in c["lessons"]:
            lex = await session.execute(select(Lesson).where(Lesson.course_id == course.id, Lesson.slug == l["slug"]))
            if lex.scalar_one_or_none():
                continue
            lesson = Lesson(
                course_id=course.id, slug=l["slug"], title=l["title"], description=l.get("description"), learning_objective=l.get("learning_objective"),
                cefr_level=l["cefr_level"], topic=l.get("topic"), duration_seconds=l.get("duration_seconds"), order_index=l.get("order_index", 0),
                status=ContentStatus(l["status"]), min_watch_ratio=l.get("min_watch_ratio", 0.8), require_quiz_pass=l.get("require_quiz_pass", True),
                quiz_pass_ratio=l.get("quiz_pass_ratio", 0.6), transcript=l.get("transcript"), subtitles_json=l.get("subtitles", {}),
                vocabulary_json=l.get("vocabulary", []), source=l.get("source", "original"), license=l.get("license", "original-for-project"),
            )
            session.add(lesson)
            await session.flush()
            v = l.get("video", {})
            session.add(
                VideoAsset(
                    lesson_id=lesson.id, provider=VideoProviderKind(v.get("provider", "none")), url=v.get("url"), external_id=v.get("external_id"),
                    duration_seconds=v.get("duration_seconds"), embed_allowed=v.get("embed_allowed", True), source=v.get("source", "original"),
                    license=v.get("license", "original-for-project"), captions_json=lesson.subtitles_json,
                )
            )
            quiz = Quiz(owner_type="lesson", owner_id=lesson.id, title=lesson.title, pass_ratio=lesson.quiz_pass_ratio)
            session.add(quiz)
            await session.flush()
            for q in l.get("questions", []):
                session.add(
                    QuizQuestion(
                        quiz_id=quiz.id, question_type=q["question_type"], prompt=q["prompt"], content_json=q.get("content_json", {}),
                        correct_answer=q.get("correct_answer"), explanation=q.get("explanation"), order_index=q.get("order_index", 0),
                        video_timestamp_sec=q.get("video_timestamp_sec"), subskill=q.get("subskill"),
                    )
                )
            await session.flush()
    return n


async def _seed_reading(session: AsyncSession) -> int:
    data = json.loads((CONTENT / "reading.json").read_text(encoding="utf-8"))
    n = 0
    for m in data:
        ex = await session.execute(select(ReadingMaterial).where(ReadingMaterial.slug == m["slug"]))
        if ex.scalar_one_or_none():
            continue
        material = ReadingMaterial(
            slug=m["slug"], title=m["title"], cefr_level=m["cefr_level"], topic=m.get("topic"), text=m["text"],
            word_count=len(m["text"].split()), material_type=m.get("material_type", "article"), status=ContentStatus(m["status"]),
            source="original", license="original-for-project",
        )
        session.add(material)
        await session.flush()
        quiz = Quiz(owner_type="reading", owner_id=material.id, title=material.title)
        session.add(quiz)
        await session.flush()
        material.quiz_id = quiz.id
        for i, q in enumerate(m.get("questions", [])):
            session.add(
                QuizQuestion(
                    quiz_id=quiz.id, question_type=q["question_type"], prompt=q["prompt"], content_json=q.get("content_json", {}),
                    correct_answer=q.get("correct_answer"), explanation=q.get("explanation"), order_index=i, subskill=q.get("subskill"),
                )
            )
        n += 1
    await session.flush()
    return n


async def _seed_writing(session: AsyncSession) -> int:
    data = json.loads((CONTENT / "writing.json").read_text(encoding="utf-8"))
    n = 0
    for t in data:
        ex = await session.execute(select(WritingTask).where(WritingTask.slug == t["slug"]))
        if ex.scalar_one_or_none():
            continue
        session.add(
            WritingTask(
                slug=t["slug"], title=t["title"], instruction=t["instruction"], task_type=t["task_type"], cefr_level=t["cefr_level"],
                target_text_type=t.get("target_text_type"), recommended_word_count_min=t.get("recommended_word_count_min"),
                recommended_word_count_max=t.get("recommended_word_count_max"), time_guidance_minutes=t.get("time_guidance_minutes"),
                status=ContentStatus(t["status"]), source="original", license="original-for-project",
            )
        )
        n += 1
    await session.flush()
    return n
