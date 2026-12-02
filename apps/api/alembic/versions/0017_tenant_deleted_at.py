"""Add deleted_at to tenants for 7-day soft-delete lifecycle.

Revision ID: 0017_tenant_deleted_at
Revises: 0016_auth_tokens_sessions
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_tenant_deleted_at"
down_revision: str | None = "0016_auth_tokens_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tenants", "deleted_at")
