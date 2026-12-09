"""Initial migration (M0.3): enable the pgvector extension.

Business tables arrive in M1+; this baseline migration only guarantees that the
``vector`` type/operator set exists before later migrations build on it.
Downgrade drops the extension and therefore any vector columns — safe only on a
fresh/empty development database, which the migrate-once operating rule ensures.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-09

"""

from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS vector")
