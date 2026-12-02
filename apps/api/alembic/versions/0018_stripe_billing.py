"""Add Stripe billing columns on tenants and stripe_events idempotency table.

Revision ID: 0018_stripe_billing
Revises: 0017_tenant_deleted_at
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_stripe_billing"
down_revision: str | None = "0017_tenant_deleted_at"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("stripe_customer_id", sa.String(length=128), nullable=True))
    op.add_column("tenants", sa.Column("subscription_status", sa.String(length=32), nullable=True))
    op.add_column(
        "tenants",
        sa.Column("grace_period_ends_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_tenants_stripe_customer_id", "tenants", ["stripe_customer_id"])

    op.create_table(
        "stripe_events",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON stripe_events TO esa_app;")


def downgrade() -> None:
    op.drop_table("stripe_events")
    op.drop_index("ix_tenants_stripe_customer_id", table_name="tenants")
    op.drop_column("tenants", "grace_period_ends_at")
    op.drop_column("tenants", "subscription_status")
    op.drop_column("tenants", "stripe_customer_id")
