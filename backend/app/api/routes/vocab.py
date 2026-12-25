"""Vocabulary + spaced repetition."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbDep
from app.config import get_settings
from app.models import (
    CardState,
    Grade,
    LearningEventType,
    ReviewEvent,
    ReviewMode,
    UserVocabularyCard,
    VocabularyItem,
)
from app.security import scoped_idempotency_key
from app.services.engagement import bump_daily, grant_xp, record_activity
from app.services.vocab_srs import normalize_word, schedule_card
from app.timeutil import local_today, utcnow

router = APIRouter(prefix="/vocab", tags=["vocabulary"])


def _item_out(i: VocabularyItem, lang: str) -> dict:
    translations = i.translations_json or {}
    return {
        "id": i.id, "english": i.english, "ipa": i.ipa, "ipa_verified": i.ipa_verified, "part_of_speech": i.part_of_speech,
        "audio_url": i.audio_url, "image_url": i.image_url, "image_alt": i.image_alt, "emoji": i.emoji,
        "definition": i.definition_en, "translation": translations.get(lang) or translations.get("en") or i.definition_en,
        "translations": translations, "example_en": i.example_en,
        "example_translation": (i.example_translations_json or {}).get(lang), "collocations": i.collocations_json,
        "cefr_level": i.cefr_level, "topics": i.topics_json, "source": i.source, "license": i.license,
    }


def _card_out(card: UserVocabularyCard, item: VocabularyItem, lang: str) -> dict:
    return {
        **_item_out(item, lang),
        "card_id": card.id, "source": card.source, "added_at": card.added_at.isoformat(),
        "state": card.state.value, "ease_factor": card.ease_factor, "interval_days": card.interval_days,
        "repetitions": card.repetitions, "due_at": card.due_at.isoformat(), "last_reviewed_at": card.last_reviewed_at.isoformat() if card.last_reviewed_at else None,
        "last_grade": card.last_grade, "total_reviews": card.total_reviews, "total_correct": card.total_correct, "lapses": card.lapses,
        "learned": card.state == CardState.LEARNED,
    }


@router.get("/catalog")
async def catalog(user: CurrentUser, session: DbDep, q: str | None = None, cefr_level: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
    stmt = select(VocabularyItem)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(VocabularyItem.key.like(like), VocabularyItem.english.like(like)))
    if cefr_level:
        stmt = stmt.where(VocabularyItem.cefr_level == cefr_level)
    stmt = stmt.order_by(VocabularyItem.cefr_level, VocabularyItem.english).limit(limit).offset(offset)
    res = await session.execute(stmt)
    return [_item_out(i, user.interface_language) for i in res.scalars().all()]


@router.get("/daily-goal")
async def daily_goal(user: CurrentUser, session: DbDep) -> dict:
    settings = get_settings()
    tz = user.settings.timezone if user.settings else "UTC"
    today = local_today(tz)
    target = user.settings.daily_new_words_goal if user.settings else settings.daily_new_words_default
    # new words added today
    res = await session.execute(
        select(func.count()).select_from(UserVocabularyCard).where(UserVocabularyCard.user_id == user.id, func.date(UserVocabularyCard.added_at) == today)
    )
    new_today = int(res.scalar_one())
    # due reviews
    due_res = await session.execute(select(func.count()).select_from(UserVocabularyCard).where(UserVocabularyCard.user_id == user.id, UserVocabularyCard.due_at <= utcnow()))
    due = int(due_res.scalar_one())
    suggestion = None
    if due >= settings.overdue_backlog_threshold:
        suggestion = "You have many overdue reviews. Consider temporarily reducing new words; reviews aren't cancelled."
    return {
        "new_words_target": target, "new_words_done": new_today, "due_reviews": due,
        "pause_new_words": user.settings.pause_new_words if user.settings else False,
        "recommendation": suggestion,
    }


@router.get("/due")
async def due_cards(user: CurrentUser, session: DbDep, limit: int = 50) -> list[dict]:
    res = await session.execute(
        select(UserVocabularyCard, VocabularyItem)
        .join(VocabularyItem, VocabularyItem.id == UserVocabularyCard.vocabulary_item_id)
        .where(UserVocabularyCard.user_id == user.id, UserVocabularyCard.due_at <= utcnow())
        .order_by(UserVocabularyCard.due_at)
        .limit(limit)
    )
    return [_card_out(c, i, user.interface_language) for c, i in res.all()]


@router.get("/cards")
async def my_cards(user: CurrentUser, session: DbDep, state: str | None = None, limit: int = 200) -> list[dict]:
    stmt = select(UserVocabularyCard, VocabularyItem).join(VocabularyItem, VocabularyItem.id == UserVocabularyCard.vocabulary_item_id).where(UserVocabularyCard.user_id == user.id)
    if state:
        stmt = stmt.where(UserVocabularyCard.state == CardState(state))
    stmt = stmt.order_by(UserVocabularyCard.added_at.desc()).limit(limit)
    res = await session.execute(stmt)
    return [_card_out(c, i, user.interface_language) for c, i in res.all()]


class AddCardIn(BaseModel):
    english: str = Field(min_length=1, max_length=255)
    source: str = "manual"  # lesson|reading|writing|test|manual
    source_ref: str | None = None


@router.post("/cards")
async def add_card(payload: AddCardIn, user: CurrentUser, session: DbDep) -> dict:
    key = normalize_word(payload.english)
    # find or create vocabulary item
    res = await session.execute(select(VocabularyItem).where(VocabularyItem.key == key))
    item = res.scalar_one_or_none()
    if item is None:
        item = VocabularyItem(key=key, english=payload.english.strip(), source="user_added", license="original-for-project", asset_status="text_only")
        session.add(item)
        await session.flush()
    # dedupe per user
    existing = await session.execute(select(UserVocabularyCard).where(UserVocabularyCard.user_id == user.id, UserVocabularyCard.vocabulary_item_id == item.id))
    card = existing.scalar_one_or_none()
    if card is not None:
        return _card_out(card, item, user.interface_language) | {"duplicate": True}
    # respect pause_new_words + daily goal softly (not blocking manual add... respect pause)
    if user.settings and user.settings.pause_new_words:
        raise HTTPException(status_code=409, detail="new words are paused")
    card = UserVocabularyCard(user_id=user.id, vocabulary_item_id=item.id, source=payload.source, source_ref=payload.source_ref, added_at=utcnow(), due_at=utcnow(), state=CardState.NEW)
    session.add(card)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await session.execute(select(UserVocabularyCard).where(UserVocabularyCard.user_id == user.id, UserVocabularyCard.vocabulary_item_id == item.id))
        card = existing.scalar_one()
        return _card_out(card, item, user.interface_language) | {"duplicate": True}
    return _card_out(card, item, user.interface_language) | {"duplicate": False}


class ReviewIn(BaseModel):
    grade: Grade
    mode: ReviewMode = ReviewMode.RECALL
    correct: bool | None = None
    idempotency_key: str | None = None


@router.post("/cards/{card_id}/review")
async def review_card(card_id: int, payload: ReviewIn, user: CurrentUser, session: DbDep) -> dict:
    res = await session.execute(select(UserVocabularyCard).where(UserVocabularyCard.id == card_id, UserVocabularyCard.user_id == user.id))
    card = res.scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=404, detail="card not found")

    settings = get_settings()
    now = utcnow()

    # idempotent replay
    key = scoped_idempotency_key(user.id, card.id, payload.idempotency_key)
    if key:
        prev = await session.execute(select(ReviewEvent).where(ReviewEvent.idempotency_key == key))
        if prev.scalar_one_or_none():
            return {"ok": True, "idempotent_replay": True, "state": card.state.value, "due_at": card.due_at.isoformat()}

    result = schedule_card(
        algorithm=settings.srs_algorithm,
        repetitions=card.repetitions,
        ease_factor=card.ease_factor,
        interval_days=card.interval_days,
        grade=payload.grade,
        now=now,
        total_reviews=card.total_reviews,
        total_correct=card.total_correct,
        lapses=card.lapses,
        learned_at=card.learned_at,
        prev_state=card.state,
        retry_minutes_again=settings.srs_retry_minutes_again,
    )
    snap = result.snapshot
    tz = user.settings.timezone if user.settings else "UTC"
    today = local_today(tz, now)

    event = ReviewEvent(
        user_id=user.id, card_id=card.id, vocabulary_item_id=card.vocabulary_item_id, grade=payload.grade, mode=payload.mode,
        correct=payload.correct if payload.correct is not None else result.success,
        prev_interval_days=result.prev_interval_days, next_interval_days=result.next_interval_days,
        prev_due_at=card.due_at, next_due_at=snap.due_at, ease_before=result.ease_before, ease_after=result.ease_after,
        repetitions_after=snap.repetitions, reviewed_at=now, local_date=today, idempotency_key=key,
    )

    prev_state = card.state
    card.state = snap.state
    card.ease_factor = snap.ease_factor
    card.interval_days = snap.interval_days
    card.repetitions = snap.repetitions
    card.due_at = snap.due_at
    card.last_reviewed_at = now
    card.last_grade = payload.grade.value
    card.total_reviews = snap.total_reviews
    card.total_correct = snap.total_correct
    card.lapses = snap.lapses
    card.learned_at = snap.learned_at

    session.add(event)
    try:
        async with session.begin_nested():
            await session.flush()
    except IntegrityError:
        return {"ok": True, "idempotent_replay": True}

    await record_activity(session, user, LearningEventType.WORD_REVIEWED, event_key=f"review:{event.idempotency_key or card.id}:{card.total_reviews}", entity_type="vocab", entity_id=card.vocabulary_item_id, local_date=today)
    await bump_daily(session, user, "reviews_done", local_date=today)
    await grant_xp(session, user, 1, "word_reviewed", event_key=f"xp:review:{event.idempotency_key or card.id}:{card.total_reviews}", local_date=today)
    if snap.state == CardState.LEARNED and prev_state != CardState.LEARNED:
        await record_activity(session, user, LearningEventType.WORD_LEARNED, event_key=f"word_learned:{card.id}", entity_type="vocab", entity_id=card.vocabulary_item_id, local_date=today)
        await grant_xp(session, user, 2, "word_learned", event_key=f"xp:word_learned:{card.id}", local_date=today)
    # new word tracking (first successful review on a NEW card)
    if prev_state == CardState.NEW and result.success:
        await bump_daily(session, user, "new_words_done", local_date=today)

    await session.commit()
    return {
        "ok": True, "state": snap.state.value, "ease_factor": snap.ease_factor, "interval_days": snap.interval_days,
        "repetitions": snap.repetitions, "due_at": snap.due_at.isoformat(), "next_review_in_days": snap.interval_days,
        "learned": snap.state == CardState.LEARNED,
    }


@router.get("/stats")
async def stats(user: CurrentUser, session: DbDep) -> dict:
    uid = user.id
    async def c(cond) -> int:
        r = await session.execute(select(func.count()).select_from(UserVocabularyCard).where(UserVocabularyCard.user_id == uid, cond))
        return int(r.scalar_one())

    total = await c(UserVocabularyCard.id.isnot(None))
    learned = await c(UserVocabularyCard.state == CardState.LEARNED)
    due = await c(UserVocabularyCard.due_at <= utcnow())
    new = await c(UserVocabularyCard.state == CardState.NEW)
    learning = await c(UserVocabularyCard.state == CardState.LEARNING)
    review = await c(UserVocabularyCard.state == CardState.REVIEW)
    # retention: correct / total reviews
    rev_res = await session.execute(select(func.coalesce(func.sum(UserVocabularyCard.total_correct), 0), func.coalesce(func.sum(UserVocabularyCard.total_reviews), 0)).where(UserVocabularyCard.user_id == uid))
    correct_sum, reviews_sum = rev_res.one()
    retention = round(correct_sum / reviews_sum, 3) if reviews_sum else None
    # most-forgotten
    forgotten = await session.execute(select(UserVocabularyCard, VocabularyItem).join(VocabularyItem, VocabularyItem.id == UserVocabularyCard.vocabulary_item_id).where(UserVocabularyCard.user_id == uid, UserVocabularyCard.lapses > 0).order_by(UserVocabularyCard.lapses.desc()).limit(10))
    return {
        "total_cards": total, "learned": learned, "due": due, "new": new, "learning": learning, "review": review,
        "retention_rate": retention, "most_forgotten": [{"english": i.english, "lapses": c.lapses} for c, i in forgotten.all()],
    }
