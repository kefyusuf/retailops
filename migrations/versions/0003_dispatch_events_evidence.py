"""Durable dispatch jobs, run events and evidence records (M2.3).

Revision ID: 0003_dispatch_events
Revises: 0002_users_runs
Create Date: 2026-12-09

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_dispatch_events"
down_revision: str | None = "0002_users_runs"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "dispatch_jobs",
        sa.Column("job_id", sa.String(64), primary_key=True),
        sa.Column(
            "run_id", sa.String(64), sa.ForeignKey("runs.run_id"), nullable=False
        ),
        sa.Column("generation", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_owner", sa.String(128), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fence", sa.Integer(), nullable=False, server_default="0"),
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
        sa.UniqueConstraint("run_id", "generation", name="uq_dispatch_run_generation"),
    )
    op.create_index("ix_dispatch_run_id", "dispatch_jobs", ["run_id"])
    op.create_index("ix_dispatch_eligible", "dispatch_jobs", ["status", "lease_until"])
    op.create_table(
        "run_events",
        sa.Column(
            "run_id", sa.String(64), sa.ForeignKey("runs.run_id"), primary_key=True
        ),
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_table(
        "evidence_records",
        sa.Column("evidence_id", sa.String(64), primary_key=True),
        sa.Column(
            "run_id", sa.String(64), sa.ForeignKey("runs.run_id"), nullable=False
        ),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("source_id", sa.String(128), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("scope", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("locator", sa.String(512), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evidence_run_id", "evidence_records", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_evidence_run_id", table_name="evidence_records")
    op.drop_table("evidence_records")
    op.drop_table("run_events")
    op.drop_index("ix_dispatch_eligible", table_name="dispatch_jobs")
    op.drop_index("ix_dispatch_run_id", table_name="dispatch_jobs")
    op.drop_table("dispatch_jobs")
