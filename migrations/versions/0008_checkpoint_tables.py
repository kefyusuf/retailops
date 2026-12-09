"""LangGraph checkpoint tables (M6.2): owned by migrations, not app startup.

Executes the installed saver's own MIGRATIONS DDL (single source of truth for
schema shape) with CONCURRENTLY stripped — at migration time the tables are
empty, so plain CREATE INDEX is instant and cannot deadlock on snapshots
from long-lived application sessions the way concurrent builds can.

Revision ID: 0008_checkpoint_tables
Revises: 0007_operation_attempts
Create Date: 2026-12-09

"""

from alembic import op

revision: str = "0008_checkpoint_tables"
down_revision: str | None = "0007_operation_attempts"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    from langgraph.checkpoint.postgres import PostgresSaver

    for version, migration in enumerate(PostgresSaver.MIGRATIONS):
        sql = migration.replace("CREATE INDEX CONCURRENTLY", "CREATE INDEX")
        op.execute(sql)
        op.execute(
            f"INSERT INTO checkpoint_migrations (v) VALUES ({version}) "
            "ON CONFLICT (v) DO NOTHING"
        )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS checkpoint_writes CASCADE")
    op.execute("DROP TABLE IF EXISTS checkpoint_blobs CASCADE")
    op.execute("DROP TABLE IF EXISTS checkpoints CASCADE")
    op.execute("DROP TABLE IF EXISTS checkpoint_migrations CASCADE")
