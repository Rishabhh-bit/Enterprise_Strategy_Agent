"""Add disable_external_research boolean on tenants table.

Revision ID: 0020_research_toggle
Revises: 0019_demo_feedback_saved
Create Date: 2026-12-02 13:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_research_toggle"
down_revision: str | None = "0019_demo_feedback_saved"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column(
            "disable_external_research",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenants", "disable_external_research")
