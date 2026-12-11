"""Document source authority (M6.4 follow-up, issue #41).

Adds documents.canonical_for (JSONB list of topics where the document
is the canonical source). Empty default = supporting document.

Revision ID: 0009_document_authority
Revises: 0008_checkpoint_tables
Create Date: 2026-12-11

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_document_authority"
down_revision: str | None = "0008_checkpoint_tables"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column(
            "canonical_for",
            postgresql.JSONB(),
            nullable=False,
            server_default="[]",
        ),
    )


def downgrade() -> None:
    op.drop_column("documents", "canonical_for")
