"""scope speaking idempotency key per user

Revision ID: c8d4e1a6b902
Revises: b3f2a9c1d4e7
Create Date: 2026-12-09

The speaking attempt idempotency key was globally UNIQUE while the lookup was
scoped per user. Two different learners submitting the same key therefore hit an
IntegrityError that could not be resolved -> HTTP 500. The uniqueness is now
scoped to (user_id, idempotency_key).
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c8d4e1a6b902"
down_revision: Union[str, Sequence[str], None] = "b3f2a9c1d4e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_CONSTRAINT = "uq_speaking_attempt_user_idempotency"


def _existing_unique_constraint_name() -> str | None:
    """Find the name of the unique constraint on `idempotency_key`.

    The constraint created in b3f2a9c1d4e7 was **unnamed**, so the database
    assigns its own name (PostgreSQL: `speaking_attempts_idempotency_key_key`;
    SQLite: an internal `sqlite_autoindex_*`). Rather than hardcoding a name
    that depends on the dialect, introspect the live database.
    """
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for constraint in inspector.get_unique_constraints("speaking_attempts"):
        if constraint.get("column_names") == ["idempotency_key"] and constraint.get("name"):
            return str(constraint["name"])
    return None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # SQLite has no ALTER TABLE ... DROP CONSTRAINT: rebuild the table.
        # The original constraint was created unnamed, so give the reflected
        # constraint a deterministic name first via a naming convention.
        with op.batch_alter_table(
            "speaking_attempts",
            naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
        ) as batch:
            batch.drop_constraint("uq_speaking_attempts_idempotency_key", type_="unique")
            batch.create_unique_constraint(_NEW_CONSTRAINT, ["user_id", "idempotency_key"])
    else:
        name = _existing_unique_constraint_name()
        if name is None:
            raise RuntimeError("could not locate the unique constraint on speaking_attempts.idempotency_key")
        with op.batch_alter_table("speaking_attempts") as batch:
            batch.drop_constraint(name, type_="unique")
            batch.create_unique_constraint(_NEW_CONSTRAINT, ["user_id", "idempotency_key"])


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(
            "speaking_attempts",
            naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
        ) as batch:
            batch.drop_constraint(_NEW_CONSTRAINT, type_="unique")
            batch.create_unique_constraint("uq_speaking_attempts_idempotency_key", ["idempotency_key"])
    else:
        with op.batch_alter_table("speaking_attempts") as batch:
            batch.drop_constraint(_NEW_CONSTRAINT, type_="unique")
            batch.create_unique_constraint("speaking_attempts_idempotency_key_key", ["idempotency_key"])
