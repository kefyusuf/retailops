"""Users, user regions and the runs skeleton (M1.2).

Revision ID: 0002_users_runs
Revises: 0001_initial
Create Date: 2026-12-09

"""

import sqlalchemy as sa
from alembic import op

revision: str = "0002_users_runs"
down_revision: str | None = "0001_initial"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_table(
        "user_regions",
        sa.Column(
            "user_id",
            sa.String(64),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("region", sa.String(32), primary_key=True),
    )
    op.create_table(
        "runs",
        sa.Column("run_id", sa.String(64), primary_key=True),
        sa.Column(
            "actor_id", sa.String(64), sa.ForeignKey("users.user_id"), nullable=False
        ),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("outcome", sa.String(64), nullable=True),
        sa.Column("normalized_request", sa.Text(), nullable=False),
        sa.Column("client_idempotency_key", sa.String(128), nullable=True),
        sa.Column("request_digest", sa.String(64), nullable=True),
        sa.Column("graph_version", sa.String(64), nullable=True),
        sa.Column("state_version", sa.Integer(), nullable=False, server_default="1"),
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
        sa.UniqueConstraint(
            "actor_id",
            "client_idempotency_key",
            name="uq_run_actor_idempotency_key",
        ),
    )
    op.create_index("ix_runs_actor_created", "runs", ["actor_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_runs_actor_created", table_name="runs")
    op.drop_table("runs")
    op.drop_table("user_regions")
    op.drop_table("users")
