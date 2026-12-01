"""Add true metadata columns to files table.

Revision ID: 0010_file_true_metadata
Revises: 0009_tenant_workspace_context
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_file_true_metadata"
down_revision: str | Sequence[str] | None = "0009_tenant_workspace_context"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("files", sa.Column("row_count", sa.BigInteger(), nullable=True))
    op.add_column("files", sa.Column("col_count", sa.Integer(), nullable=True))
    op.add_column("files", sa.Column("page_count", sa.Integer(), nullable=True))
    op.add_column("files", sa.Column("content_sha256", sa.String(length=64), nullable=True))
    op.add_column(
        "files", sa.Column("version", sa.Integer(), nullable=False, server_default="1")
    )
    op.add_column(
        "files",
        sa.Column("source_kind", sa.String(length=32), nullable=False, server_default="tabular"),
    )
    op.create_index("ix_files_content_sha256", "files", ["content_sha256"])


def downgrade() -> None:
    op.drop_index("ix_files_content_sha256", table_name="files")
    op.drop_column("files", "source_kind")
    op.drop_column("files", "version")
    op.drop_column("files", "content_sha256")
    op.drop_column("files", "page_count")
    op.drop_column("files", "col_count")
    op.drop_column("files", "row_count")
