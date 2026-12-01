"""Add tenant_id + RLS to table_profiles and run_steps, update users policy, and grant esa_app role.

Revision ID: 0006_rls_roles
Revises: 0005_watches
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_rls_roles"
down_revision: str | Sequence[str] | None = "0005_watches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "table_profiles",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute("ALTER TABLE files NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "UPDATE table_profiles tp SET tenant_id = f.tenant_id "
        "FROM files f WHERE tp.file_id = f.id"
    )
    op.execute("ALTER TABLE files FORCE ROW LEVEL SECURITY")
    op.alter_column("table_profiles", "tenant_id", nullable=False)
    op.create_foreign_key(
        "fk_table_profiles_tenant_id",
        "table_profiles",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_table_profiles_tenant_id", "table_profiles", ["tenant_id"])

    op.add_column(
        "run_steps",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute("ALTER TABLE runs NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "UPDATE run_steps rs SET tenant_id = r.tenant_id "
        "FROM runs r WHERE rs.run_id = r.id"
    )
    op.execute("ALTER TABLE runs FORCE ROW LEVEL SECURITY")
    op.alter_column("run_steps", "tenant_id", nullable=False)
    op.create_foreign_key(
        "fk_run_steps_tenant_id",
        "run_steps",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_run_steps_tenant_id", "run_steps", ["tenant_id"])

    for table in ("table_profiles", "run_steps"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_tenant_isolation ON {table} "
            "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
        )

    op.execute("DROP POLICY IF EXISTS users_tenant_isolation ON users")
    op.execute(
        "CREATE POLICY users_tenant_isolation ON users "
        "USING ("
        "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid "
        "OR email = NULLIF(current_setting('app.login_email', true), '')"
        ") "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'esa_app') THEN
                GRANT USAGE ON SCHEMA public TO esa_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO esa_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS users_tenant_isolation ON users")
    op.execute(
        "CREATE POLICY users_tenant_isolation ON users "
        "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
    )

    for table in ("run_steps", "table_profiles"):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_index("ix_run_steps_tenant_id", table_name="run_steps")
    op.drop_constraint("fk_run_steps_tenant_id", "run_steps", type_="foreignkey")
    op.drop_column("run_steps", "tenant_id")

    op.drop_index("ix_table_profiles_tenant_id", table_name="table_profiles")
    op.drop_constraint("fk_table_profiles_tenant_id", "table_profiles", type_="foreignkey")
    op.drop_column("table_profiles", "tenant_id")
