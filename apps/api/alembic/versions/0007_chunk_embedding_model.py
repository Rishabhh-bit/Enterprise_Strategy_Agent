"""Add embedding_model column to chunks table.

Revision ID: 0007_chunk_embed_model
Revises: 0006_rls_roles
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_chunk_embed_model"
down_revision: str | Sequence[str] | None = "0006_rls_roles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chunks",
        sa.Column(
            "embedding_model",
            sa.String(length=128),
            nullable=False,
            server_default="text-embedding-3-small",
        ),
    )


def downgrade() -> None:
    op.drop_column("chunks", "embedding_model")
