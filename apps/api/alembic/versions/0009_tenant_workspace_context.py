"""Add workspace_context column to tenants table.

Revision ID: 0009_tenant_workspace_context
Revises: 0008_run_step_cost_usd
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_tenant_workspace_context"
down_revision: str | Sequence[str] | None = "0008_run_step_cost_usd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("workspace_context", sa.String(length=500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tenants", "workspace_context")
