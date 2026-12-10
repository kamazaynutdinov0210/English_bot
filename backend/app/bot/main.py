"""Telegram bot (aiogram v3).

Bot = entry point, communication channel, reminder sender. Mini App = main
learning space. Commands are simple; complex flows live in the Mini App.
Business logic lives in app.services; handlers are thin.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    BotCommand,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    TelegramObject,
    WebAppInfo,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.i18n import normalize_lang, t
from app.models import CardState, UserVocabularyCard
from app.security import RateLimiter, TelegramUser
from app.services.users import get_or_create_user
from app.timeutil import utcnow

logger = logging.getLogger("bot")

router = Router()

COMMANDS = [
    BotCommand(command="start", description="Start onboarding"),
    BotCommand(command="app", description="Open the app"),
    BotCommand(command="help", description="Help"),
    BotCommand(command="progress", description="Quick progress"),
    BotCommand(command="settings", description="Settings"),
    BotCommand(command="reminders", description="Reminder settings"),
    BotCommand(command="vocab", description="Vocabulary review"),
    BotCommand(command="level", description="Current level profile"),
    BotCommand(command="speak", description="Practice speaking with a voice note"),
]


def create_bot(token: str) -> Bot:
    return Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def create_dispatcher(session_factory: async_sessionmaker[AsyncSession]) -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(router)
    dp.message.middleware(UserMiddleware(session_factory))
    return dp


class UserMiddleware(BaseMiddleware):
    """Provision user + provide DB session + per-user rate limit."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.limiter = RateLimiter()

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject, data: dict[str, Any]) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)
        settings = get_settings()
        frm = event.from_user
        if frm is None:
            return await handler(event, data)
        # per-user rate limit
        if not self.limiter.allow(f"bot:{frm.id}", settings.rate_limit_per_minute, 60):
            return None
        async with self.session_factory() as session:
            tg = TelegramUser(
                id=frm.id, first_name=frm.first_name, last_name=frm.last_name, username=frm.username, language_code=frm.language_code
            )
            user = await get_or_create_user(session, tg, settings.default_interface_language)
            await session.commit()
            data["user"] = user
            data["session"] = session
            data["lang"] = user.interface_language
            return await handler(event, data)


def _app_keyboard(lang: str) -> InlineKeyboardMarkup:
    settings = get_settings()
    url = settings.miniapp_url
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t(lang, "open_app"), web_app=WebAppInfo(url=url))]]
    )


# ---------------- handlers ----------------


@router.message(Command("start"))
async def cmd_start(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    key = "welcome_back" if user.profile and user.profile.onboarding_completed else "welcome"
    text = t(lang, key)
    await message.answer(text, reply_markup=_app_keyboard(lang))
    if not settings_ok():
        await message.answer(t(lang, "open_app_fallback", url=get_settings().miniapp_url))


def settings_ok() -> bool:
    return bool(get_settings().miniapp_url)


@router.message(Command("app"))
async def cmd_app(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    await message.answer(t(lang, "open_app"), reply_markup=_app_keyboard(lang))
    await message.answer(t(lang, "open_app_fallback", url=get_settings().miniapp_url))


@router.message(Command("help"))
async def cmd_help(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    await message.answer(t(lang, "help", support=get_settings().support_contact or "-"), reply_markup=_app_keyboard(lang))


@router.message(Command("settings"))
async def cmd_settings(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    # deep-link style; settings live in the app
    await message.answer(t(lang, "open_app"), reply_markup=_app_keyboard(lang))


@router.message(Command("reminders"))
async def cmd_reminders(message: Message, user, session, lang: str, command: CommandObject | None = None) -> None:  # noqa: ANN001
    # minimal toggle via command arg; full settings in app
    arg = (command.args or "").strip().lower() if command else ""
    from app.models import ReminderPreference

    res = await session.execute(select(ReminderPreference).where(ReminderPreference.user_id == user.id))
    pref = res.scalar_one_or_none()
    if pref is not None and arg in {"on", "off"}:
        pref.enabled = arg == "on"
        await session.commit()
        await message.answer(t(lang, "reminders_on" if pref.enabled else "reminders_off"), reply_markup=_app_keyboard(lang))
        return
    await message.answer(t(lang, "open_app"), reply_markup=_app_keyboard(lang))


@router.message(Command("progress"))
async def cmd_progress(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    due_res = await session.execute(select(func.count()).select_from(UserVocabularyCard).where(UserVocabularyCard.user_id == user.id, UserVocabularyCard.due_at <= utcnow()))
    due = int(due_res.scalar_one())
    learned_res = await session.execute(select(func.count()).select_from(UserVocabularyCard).where(UserVocabularyCard.user_id == user.id, UserVocabularyCard.state == CardState.LEARNED))
    learned = int(learned_res.scalar_one())
    level = user.profile.diagnosed_level if user.profile else None
    text = t(lang, "progress", streak=user.current_streak, xp=user.total_xp, learned=learned, due=due, level=level or t(lang, "no_data"))
    await message.answer(text, reply_markup=_app_keyboard(lang))


@router.message(Command("vocab"))
async def cmd_vocab(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    await message.answer(t(lang, "open_app"), reply_markup=_app_keyboard(lang))


@router.message(Command("level"))
async def cmd_level(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    prof = user.profile
    if not prof or not prof.diagnosed_level:
        await message.answer(t(lang, "no_data"), reply_markup=_app_keyboard(lang))
        return
    conf = prof.level_confidence
    await message.answer(t(lang, "level", level=prof.diagnosed_level, confidence=(f"{conf:.0%}" if conf is not None else "-")), reply_markup=_app_keyboard(lang))


# ---------------- speaking (voice messages) ----------------


@router.message(Command("speak"))
async def cmd_speak(message: Message, user, session, lang: str, command: CommandObject | None = None) -> None:  # noqa: ANN001
    """Ask for a topic, then accept a voice message and return honest feedback."""
    from app.services.speaking_tasks import get_task, tasks_for_level

    prof = user.profile
    level = prof.diagnosed_level if prof else None
    arg = (command.args or "").strip() if command else ""
    task = get_task(arg) if arg else None
    if task is None:
        task = tasks_for_level(level)[0]
    await message.answer(
        t(lang, "speak_prompt", prompt=task.prompt, seconds=task.seconds_hint),
        reply_markup=_app_keyboard(lang),
    )


@router.message(F.voice)
async def on_voice(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    """Accept a Telegram voice message -> STT -> honest feedback."""
    from app.services import speaking as speaking_service
    from app.services.speaking_tasks import tasks_for_level

    settings = get_settings()
    voice = message.voice
    if voice is None:
        return
    if voice.file_size is not None and voice.file_size > settings.max_upload_bytes:
        await message.answer(t(lang, "speak_too_large"))
        return

    bot = message.bot
    if bot is None:
        await message.answer(t(lang, "speak_failed"))
        return
    try:
        file = await bot.download(voice.file_id)
    except Exception:  # noqa: BLE001
        logger.exception("failed to download voice message")
        await message.answer(t(lang, "speak_failed"))
        return
    if not file:
        await message.answer(t(lang, "speak_failed"))
        return
    audio_bytes = file.read() if hasattr(file, "read") else bytes(file)  # type: ignore[arg-type]
    if not audio_bytes:
        await message.answer(t(lang, "speak_failed"))
        return

    prof = user.profile
    level = prof.diagnosed_level if prof else None
    task = tasks_for_level(level)[0]
    sp = await speaking_service.start_session(
        user.id, context_type="telegram_voice", source_id=None, question=task.prompt
    )
    result = await speaking_service.submit_attempt(
        session_id=sp.id,
        user_id=user.id,
        audio=speaking_service.StoredAudio(
            filename="voice.ogg",
            content_type=voice.mime_type or "audio/ogg",
            data=audio_bytes,
        ),
        idempotency_key=f"tg-voice-{message.message_id}",
    )
    ev = result.get("evaluation")
    if not ev:
        await message.answer(t(lang, "speak_failed"))
        return
    scores = (ev.get("criteria") or {}).get("scores") or {}
    lines = [
        t(lang, "speak_feedback", score=ev.get("overall_score"), scale=ev.get("scale_max")),
    ]
    for key, label in (
        ("task_completion", "speak_task_completion"),
        ("fluency", "speak_fluency"),
        ("coherence", "speak_coherence"),
        ("grammar", "speak_grammar"),
        ("vocabulary", "speak_vocabulary"),
    ):
        val = scores.get(key)
        if val is not None:
            lines.append(f"• {t(lang, label)}: {val}/{ev.get('scale_max')}")
    lines.append(t(lang, "speak_pronunciation_unmeasured"))
    for s in (ev.get("strengths") or [])[:3]:
        lines.append(f"✅ {s}")
    for r in (ev.get("recommendations") or [])[:3]:
        lines.append(f"→ {r}")
    lines.append(t(lang, "speak_disclaimer"))
    await message.answer("\n".join(lines), reply_markup=_app_keyboard(lang))


@router.message(F.text)
async def unknown(message: Message, user, session, lang: str) -> None:  # noqa: ANN001
    await message.answer(t(lang, "unknown_command"), reply_markup=_app_keyboard(lang))


@router.error()
async def on_error(event: ErrorEvent) -> None:
    logger.exception("bot error: %s", event.exception)
    if event.update.message:
        lang = normalize_lang(event.update.message.from_user.language_code if event.update.message.from_user else None)
        await event.update.message.answer(t(lang, "error_generic"))


async def register_commands(bot: Bot) -> None:
    await bot.set_my_commands(COMMANDS)


async def run_polling(bot: Bot, dp: Dispatcher) -> None:
    await register_commands(bot)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


# expose for webhook wiring
__all__ = ["create_bot", "create_dispatcher", "register_commands", "router"]


