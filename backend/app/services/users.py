"""User provisioning and access control."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import AdminRole, LearnerProfile, ReminderPreference, User, UserSettings
from app.security import TelegramUser
from app.timeutil import utcnow

CONSENT_VERSION = "terms-privacy-v1"


async def get_user_by_telegram_id(session: AsyncSession, telegram_id: int) -> User | None:
    res = await session.execute(select(User).where(User.telegram_id == telegram_id))
    return res.scalar_one_or_none()


async def get_or_create_user(session: AsyncSession, tg: TelegramUser, default_language: str) -> User:
    """Idempotent: repeated logins never create duplicate accounts.

    Always returns user with `settings` and `profile` loaded (no async lazy-load).
    """
    from sqlalchemy.orm import selectinload

    existing = (
        await session.execute(
            select(User).where(User.telegram_id == tg.id).options(selectinload(User.settings), selectinload(User.profile))
        )
    ).scalar_one_or_none()
    settings = get_settings()
    if existing:
        # refresh non-critical profile fields
        if tg.username is not None:
            existing.username = tg.username
        if tg.first_name is not None:
            existing.first_name = tg.first_name
        if tg.last_name is not None:
            existing.last_name = tg.last_name
        existing.last_active_at = utcnow()
        await session.flush()
        return existing

    lang = _pick_language(tg.language_code, default_language, settings.supported_languages)
    user = User(
        telegram_id=tg.id,
        username=tg.username,
        first_name=tg.first_name,
        last_name=tg.last_name,
        language_code_tg=tg.language_code,
        interface_language=lang,
        created_at=utcnow(),
        last_active_at=utcnow(),
    )
    try:
        async with session.begin_nested():
            session.add(user)
    except IntegrityError:
        # a concurrent first sign-in created the account
        return await get_or_create_user(session, tg, default_language)

    user_settings = UserSettings(user_id=user.id)
    profile = LearnerProfile(user_id=user.id)
    session.add(user_settings)
    session.add(profile)
    session.add(ReminderPreference(user_id=user.id, enabled=settings.notifications_enabled_default, timezone="UTC"))
    user.settings = user_settings
    user.profile = profile

    if user.telegram_id in settings.initial_admin_ids:
        user.admin_role = AdminRole.SUPER_ADMIN

    await session.flush()
    return user


def _pick_language(tg_code: str | None, default: str, supported: list[str]) -> str:
    for candidate in (tg_code, default):
        if candidate:
            code = candidate.split("-")[0].lower()
            if code in supported:
                return code
    return "en"


def is_admin(user: User, roles: set[AdminRole] | None = None) -> bool:
    if user.admin_role is None:
        return False
    if roles is None:
        return True
    return user.admin_role in roles or user.admin_role == AdminRole.SUPER_ADMIN


def can_manage_content(user: User) -> bool:
    return is_admin(user, {AdminRole.CONTENT_MANAGER, AdminRole.TEACHER_REVIEWER})


def can_review_writing(user: User) -> bool:
    return is_admin(user, {AdminRole.TEACHER_REVIEWER})


def can_manage_users(user: User) -> bool:
    return is_admin(user, {AdminRole.SUPER_ADMIN, AdminRole.SUPPORT})


def can_view_personal_data(user: User) -> bool:
    return is_admin(user, {AdminRole.SUPER_ADMIN, AdminRole.SUPPORT})


