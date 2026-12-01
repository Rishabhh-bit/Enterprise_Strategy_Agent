"""Add ingest_stage and ingest_percent columns to files table.

Revision ID: 0012_file_ingest_progress
Revises: 0011_datasets_table_rls
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_file_ingest_progress"
down_revision: str | Sequence[str] | None = "0011_datasets_table_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("files", sa.Column("ingest_stage", sa.String(length=64), nullable=True))
    op.add_column(
        "files", sa.Column("ingest_percent", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade() -> None:
    op.drop_column("files", "ingest_percent")
    op.drop_column("files", "ingest_stage")
