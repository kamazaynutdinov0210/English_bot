"""add speaking module

Revision ID: b3f2a9c1d4e7
Revises: 81ac853c98c5
Create Date: 2026-12-09

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b3f2a9c1d4e7"
down_revision: Union[str, Sequence[str], None] = "81ac853c98c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "speaking_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("context_type", sa.String(length=32), server_default="free", nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column("status", sa.Enum("IN_PROGRESS", "COMPLETED", "FAILED", name="speakingstatus"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_speaking_sessions_user_id"), "speaking_sessions", ["user_id"], unique=False)
    op.create_table(
        "speaking_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("voice_file_id", sa.String(length=255), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(length=64), nullable=True),
        sa.Column("duration_sec", sa.Float(), nullable=True),
        sa.Column("transcript_text", sa.Text(), nullable=True),
        sa.Column("transcript_provider", sa.String(length=32), nullable=True),
        sa.Column("transcript_model", sa.String(length=128), nullable=True),
        sa.Column("evaluation_status", sa.Enum("PENDING", "SUCCEEDED", "FAILED", name="evaluationstatus"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["speaking_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(op.f("ix_speaking_attempts_user_id"), "speaking_attempts", ["user_id"], unique=False)
    op.create_index(op.f("ix_speaking_attempts_session_id"), "speaking_attempts", ["session_id"], unique=False)
    op.create_table(
        "speaking_evaluations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("model_version", sa.String(length=128), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
        sa.Column("rubric_version", sa.String(length=32), server_default="speaking-rubric-v1", nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("scale_max", sa.Float(), nullable=False),
        sa.Column("criteria_json", sa.JSON(), nullable=False),
        sa.Column("strengths_json", sa.JSON(), nullable=False),
        sa.Column("errors_json", sa.JSON(), nullable=False),
        sa.Column("recommendations_json", sa.JSON(), nullable=False),
        sa.Column("follow_ups_json", sa.JSON(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("disclaimer", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("is_official_certification", sa.Boolean(), nullable=False),
        sa.Column("raw_response_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["speaking_attempts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_speaking_evaluations_attempt_id"), "speaking_evaluations", ["attempt_id"], unique=False)
    op.create_index(op.f("ix_speaking_evaluations_user_id"), "speaking_evaluations", ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_speaking_evaluations_user_id"), table_name="speaking_evaluations")
    op.drop_index(op.f("ix_speaking_evaluations_attempt_id"), table_name="speaking_evaluations")
    op.drop_table("speaking_evaluations")
    op.drop_index(op.f("ix_speaking_attempts_session_id"), table_name="speaking_attempts")
    op.drop_index(op.f("ix_speaking_attempts_user_id"), table_name="speaking_attempts")
    op.drop_table("speaking_attempts")
    op.drop_index(op.f("ix_speaking_sessions_user_id"), table_name="speaking_sessions")
    op.drop_table("speaking_sessions")
    # PostgreSQL keeps enum types as standalone objects; dropping the table does
    # not drop the type, so a downgrade -> upgrade cycle would fail with
    # `type "speakingstatus" already exists`.
    # NOTE: `evaluationstatus` is shared with the writing module and is dropped
    # by the initial-schema downgrade - do not drop it here.
    if op.get_bind().dialect.name == "postgresql":
        op.execute(sa.text('DROP TYPE IF EXISTS "speakingstatus"'))
