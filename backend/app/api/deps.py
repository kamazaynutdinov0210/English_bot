"""FastAPI dependencies: DB, auth, admin roles."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db import get_db
from app.models import AdminRole, User
from app.security import InitDataError, verify_session_token
from app.services.users import can_manage_content, can_review_writing, can_view_personal_data, is_admin

DbDep = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    request: Request,
    session: DbDep,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    settings = get_settings()
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = verify_session_token(settings.secret_key, token)
    except InitDataError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid session") from exc
    user_id = int(payload["sub"])
    res = await session.execute(
        select(User).where(User.id == user_id).options(selectinload(User.settings), selectinload(User.profile))
    )
    user = res.scalar_one_or_none()
    if user is None or user.account_status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(roles: set[AdminRole] | None = None):
    async def _dep(user: CurrentUser) -> User:
        if not is_admin(user, roles):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="admin required")
        return user

    return _dep


AdminUser = Annotated[User, Depends(require_admin())]
ContentManager = Annotated[User, Depends(require_admin({AdminRole.CONTENT_MANAGER, AdminRole.TEACHER_REVIEWER}))]
TeacherReviewer = Annotated[User, Depends(require_admin({AdminRole.TEACHER_REVIEWER}))]
SuperAdmin = Annotated[User, Depends(require_admin({AdminRole.SUPER_ADMIN}))]


async def require_content_manager(user: CurrentUser) -> User:
    if not can_manage_content(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="content manager required")
    return user


async def require_reviewer(user: CurrentUser) -> User:
    if not can_review_writing(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="reviewer required")
    return user


async def require_personal_data_viewer(user: CurrentUser) -> User:
    if not can_view_personal_data(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="not allowed")
    return user


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
