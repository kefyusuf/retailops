"""Durable operation attempts and append-only attempt history (M4.2).

Revision ID: 0007_operation_attempts
Revises: 0006_proposals_approvals
Create Date: 2026-12-09

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_operation_attempts"
down_revision: str | None = "0006_proposals_approvals"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "operation_attempts",
        sa.Column("operation_key", sa.String(128), primary_key=True),
        sa.Column(
            "proposal_id",
            sa.String(64),
            sa.ForeignKey("proposals.proposal_id"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "run_id", sa.String(64), sa.ForeignKey("runs.run_id"), nullable=False
        ),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("remote_request_id", sa.String(64), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_operation_attempts_run_id", "operation_attempts", ["run_id"])
    op.create_table(
        "operation_attempt_events",
        sa.Column("attempt_event_id", sa.String(64), primary_key=True),
        sa.Column(
            "operation_key",
            sa.String(128),
            sa.ForeignKey("operation_attempts.operation_key"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("detail", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_attempt_events_operation_key",
        "operation_attempt_events",
        ["operation_key"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_attempt_events_operation_key", table_name="operation_attempt_events"
    )
    op.drop_table("operation_attempt_events")
    op.drop_index("ix_operation_attempts_run_id", table_name="operation_attempts")
    op.drop_table("operation_attempts")
