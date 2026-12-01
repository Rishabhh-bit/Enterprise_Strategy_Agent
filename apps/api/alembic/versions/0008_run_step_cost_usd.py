"""Add cost_usd column to run_steps table.

Revision ID: 0008_run_step_cost_usd
Revises: 0007_chunk_embed_model
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_run_step_cost_usd"
down_revision: str | Sequence[str] | None = "0007_chunk_embed_model"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "run_steps",
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0.0"),
    )


def downgrade() -> None:
    op.drop_column("run_steps", "cost_usd")
