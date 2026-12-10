"""Enum column robustness: DB stores the enum NAME, the API uses the VALUE.

Regression test for a 500: a row written by raw SQL / psql using the documented
API value (e.g. 'content_manager') must still load, not raise LookupError.
"""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from sqlalchemy import text

from app.models import AdminRole, TolerantEnum


def test_tolerant_enum_resolves_name_and_value() -> None:
    t = TolerantEnum(AdminRole)
    assert t._object_value_for_elem("CONTENT_MANAGER") is AdminRole.CONTENT_MANAGER
    assert t._object_value_for_elem("content_manager") is AdminRole.CONTENT_MANAGER
    assert t._object_value_for_elem("SUPER_ADMIN") is AdminRole.SUPER_ADMIN
    assert t._object_value_for_elem("super_admin") is AdminRole.SUPER_ADMIN


def test_tolerant_enum_still_rejects_unknown_values() -> None:
    t = TolerantEnum(AdminRole)
    with pytest.raises(LookupError):
        t._object_value_for_elem("not_a_role")
    with pytest.raises(LookupError):
        t._object_value_for_elem("admin")


def test_tolerant_enum_keeps_identical_ddl() -> None:
    """No data migration may be required: the column type must not change."""
    plain = sa.Enum(AdminRole)
    tolerant = TolerantEnum(AdminRole)
    assert tolerant.name == plain.name
    assert tolerant.enums == plain.enums
    assert tolerant.native == plain.native

    from sqlalchemy.dialects import postgresql, sqlite
    from sqlalchemy.schema import CreateTable

    # Same table name in separate MetaData objects so the DDL is directly comparable.
    meta_a = sa.MetaData()
    meta_b = sa.MetaData()
    a = sa.Table("t", meta_a, sa.Column("role", tolerant))
    b = sa.Table("t", meta_b, sa.Column("role", plain))
    for dialect in (postgresql.dialect(), sqlite.dialect()):
        da = str(CreateTable(a).compile(dialect=dialect))
        db = str(CreateTable(b).compile(dialect=dialect))
        assert da == db, f"DDL differs on {dialect.name}:\n{da}\n---\n{db}"


@pytest.mark.parametrize("stored", ["content_manager", "CONTENT_MANAGER"])
async def test_user_row_with_either_enum_spelling_loads(db_session, stored: str) -> None:
    from app.models import User, UserSettings
    from app.timeutil import utcnow

    user = User(telegram_id=888001, created_at=utcnow(), account_status="active", interface_language="en")
    db_session.add(user)
    await db_session.flush()
    db_session.add(UserSettings(user_id=user.id))
    await db_session.flush()

    # write the raw stored string exactly as psql/SQL would
    await db_session.execute(
        text("UPDATE users SET admin_role = :v WHERE id = :i"),
        {"v": stored, "i": user.id},
    )
    await db_session.commit()

    # force a fresh load from the database
    from sqlalchemy import select

    loaded = (await db_session.execute(select(User).where(User.id == user.id))).scalar_one()
    assert loaded.admin_role is AdminRole.CONTENT_MANAGER
