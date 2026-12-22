"""Evidence records match contracts/schemas/evidence.schema.json (issue #68).

Adds schema_version, makes the locator mandatory and requires a scope. Records
written before this migration hold agent findings without a locator; they get
one, and an empty scope becomes "*" (readable by administrators only).

Downgrade keeps all rows and the filled-in values.

Revision ID: 0010_evidence_envelope
Revises: 0009_document_authority
Create Date: 2026-12-22

"""

import sqlalchemy as sa
from alembic import op

revision: str = "0010_evidence_envelope"
down_revision: str | None = "0009_document_authority"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "evidence_records",
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.execute(
        "UPDATE evidence_records SET locator = source_type || ':' || source_id"
        " WHERE locator IS NULL"
    )
    op.execute("UPDATE evidence_records SET scope = '[\"*\"]' WHERE scope = '[]'")
    op.alter_column(
        "evidence_records",
        "locator",
        existing_type=sa.String(512),
        type_=sa.String(500),
        nullable=False,
    )
    op.alter_column("evidence_records", "scope", server_default=None)
    op.create_check_constraint(
        "ck_evidence_scope_not_empty",
        "evidence_records",
        "jsonb_array_length(scope) > 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_evidence_scope_not_empty", "evidence_records")
    op.alter_column("evidence_records", "scope", server_default="[]")
    op.alter_column(
        "evidence_records",
        "locator",
        existing_type=sa.String(500),
        type_=sa.String(512),
        nullable=True,
    )
    op.drop_column("evidence_records", "schema_version")
