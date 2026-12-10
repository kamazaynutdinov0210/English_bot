"""Audit logging for critical admin actions."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, User
from app.timeutil import utcnow


async def audit(
    session: AsyncSession,
    actor: User | None,
    action: str,
    *,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    detail: dict | None = None,
    ip_address: str | None = None,
) -> None:
    session.add(
        AuditLog(
            actor_user_id=actor.id if actor else None,
            actor_role=actor.admin_role.value if actor and actor.admin_role else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            detail_json=detail or {},
            ip_address=ip_address,
            created_at=utcnow(),
        )
    )
    await session.flush()
