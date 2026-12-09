"""Actor sessions and episodic references (M3.3, MEMORY-SPECIFICATION).

Revision ID: 0005_sessions_episodic
Revises: 0004_documents_chunks
Create Date: 2026-12-09

"""

import sqlalchemy as sa
from alembic import op

revision: str = "0005_sessions_episodic"
down_revision: str | None = "0004_documents_chunks"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("session_id", sa.String(128), primary_key=True),
        sa.Column(
            "owner_id", sa.String(64), sa.ForeignKey("users.user_id"), nullable=False
        ),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "last_accessed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_sessions_owner_id", "sessions", ["owner_id"])
    op.create_table(
        "episodic_refs",
        sa.Column("episodic_id", sa.String(64), primary_key=True),
        sa.Column(
            "owner_id", sa.String(64), sa.ForeignKey("users.user_id"), nullable=False
        ),
        sa.Column("run_id", sa.String(64), sa.ForeignKey("runs.run_id"), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False, server_default="run_outcome"),
        sa.Column("reference_id", sa.String(128), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_episodic_owner_id", "episodic_refs", ["owner_id"])
    op.create_index("ix_episodic_expires_at", "episodic_refs", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_episodic_expires_at", table_name="episodic_refs")
    op.drop_index("ix_episodic_owner_id", table_name="episodic_refs")
    op.drop_table("episodic_refs")
    op.drop_index("ix_sessions_owner_id", table_name="sessions")
    op.drop_table("sessions")
