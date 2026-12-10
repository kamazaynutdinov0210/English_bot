"""Telegram Mini App authentication + session issuing."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import CurrentUser, DbDep
from app.config import get_settings
from app.models import AuthReplay, User
from app.security import (
    InitDataError,
    expires_at,
    issue_session_token,
    replay_token_hash,
    validate_init_data,
)
from app.services.users import CONSENT_VERSION, get_or_create_user
from app.timeutil import utcnow

router = APIRouter(prefix="/auth", tags=["auth"])


class TelegramAuthRequest(BaseModel):
    init_data: str = Field(min_length=1, max_length=16_384)


class SessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user_id: int
    needs_onboarding: bool
    needs_consent: bool


@router.post("/telegram", response_model=SessionResponse)
async def telegram_auth(payload: TelegramAuthRequest, session: DbDep) -> SessionResponse:
    settings = get_settings()
    try:
        data = validate_init_data(
            payload.init_data,
            settings.bot_token,
            ttl_seconds=settings.init_data_ttl_seconds,
            clock_skew_seconds=settings.init_data_clock_skew_seconds,
        )
    except InitDataError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"invalid initData: {exc}") from exc

    # Optional strict replay protection (off by default; see docs/security.md)
    if settings.strict_init_data_replay:
        token_hash = replay_token_hash(payload.init_data)
        existing = await session.execute(select(AuthReplay).where(AuthReplay.kind == "init_data", AuthReplay.token_hash == token_hash))
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="initData replayed")
        session.add(
            AuthReplay(
                kind="init_data",
                token_hash=token_hash,
                user_id=data.user.id,
                created_at=utcnow(),
                expires_at=expires_at(settings.init_data_ttl_seconds),
            )
        )

    user = await get_or_create_user(session, data.user, settings.default_interface_language)
    await session.commit()
    from sqlalchemy.orm import selectinload

    res = await session.execute(
        select(User).where(User.id == user.id).options(selectinload(User.profile), selectinload(User.settings))
    )
    user = res.scalar_one()

    token = issue_session_token(
        settings.secret_key,
        user_id=user.id,
        telegram_id=user.telegram_id,
        ttl_seconds=settings.session_ttl_seconds,
    )
    needs_consent = user.consent_terms_at is None or user.consent_privacy_at is None
    needs_onboarding = not (user.profile.onboarding_completed if user.profile else False)
    return SessionResponse(
        access_token=token,
        expires_in=settings.session_ttl_seconds,
        user_id=user.id,
        needs_onboarding=needs_onboarding,
        needs_consent=needs_consent,
    )


class ConsentRequest(BaseModel):
    accept_terms: bool
    accept_privacy: bool


@router.post("/consent")
async def grant_consent(payload: ConsentRequest, user: CurrentUser, session: DbDep) -> dict:
    if not (payload.accept_terms and payload.accept_privacy):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="must accept terms and privacy policy")
    now = utcnow()
    user.consent_terms_at = now
    user.consent_privacy_at = now
    user.consent_version = CONSENT_VERSION
    await session.commit()
    return {"ok": True, "consent_version": CONSENT_VERSION}
