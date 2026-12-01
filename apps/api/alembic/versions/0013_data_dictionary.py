"""Add description to table_profiles and join_keys to datasets.

Revision ID: 0013_data_dictionary
Revises: 0012_file_ingest_progress
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_data_dictionary"
down_revision: str | Sequence[str] | None = "0012_file_ingest_progress"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("table_profiles", sa.Column("description", sa.Text(), nullable=True))
    op.add_column(
        "datasets",
        sa.Column(
            "join_keys",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
    )


def downgrade() -> None:
    op.drop_column("datasets", "join_keys")
    op.drop_column("table_profiles", "description")
