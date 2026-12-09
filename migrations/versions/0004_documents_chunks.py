"""Policy documents, revisions and chunks with pgvector embeddings (M3.1).

Revision ID: 0004_documents_chunks
Revises: 0003_dispatch_events
Create Date: 2026-12-09

"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0004_documents_chunks"
down_revision: str | None = "0003_dispatch_events"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "documents",
        sa.Column("document_id", sa.String(64), primary_key=True),
        sa.Column("policy_key", sa.String(128), nullable=False, unique=True),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
    )
    op.create_table(
        "document_revisions",
        sa.Column(
            "document_id",
            sa.String(64),
            sa.ForeignKey("documents.document_id"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="DRAFT"),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("parser_version", sa.String(32), nullable=False),
        sa.Column("chunker_version", sa.String(32), nullable=False),
        sa.Column("embedding_profile_id", sa.String(128), nullable=False),
        sa.Column("regions", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("roles", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "uq_one_active_revision_per_document",
        "document_revisions",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_table(
        "chunks",
        sa.Column("chunk_id", sa.String(128), primary_key=True),
        sa.Column("document_id", sa.String(64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("heading_path", sa.Text(), nullable=False, server_default=""),
        sa.Column("anchor", sa.String(64), nullable=False, server_default=""),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding_profile_id", sa.String(128), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.UniqueConstraint(
            "document_id", "revision", "ordinal", name="uq_chunk_revision_ordinal"
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "revision"],
            ["document_revisions.document_id", "document_revisions.revision"],
            name="fk_chunks_revision",
        ),
    )


def downgrade() -> None:
    op.drop_table("chunks")
    op.drop_index(
        "uq_one_active_revision_per_document", table_name="document_revisions"
    )
    op.drop_table("document_revisions")
    op.drop_table("documents")
