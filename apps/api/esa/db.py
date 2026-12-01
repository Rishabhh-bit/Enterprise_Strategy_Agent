from collections.abc import Generator
from typing import Any
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from esa.config import get_settings

settings = get_settings()
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@event.listens_for(Session, "after_begin")
def _bind_tenant_on_begin(session: Session, _transaction: Any, connection: Any) -> None:
    """Re-bind app.tenant_id at the start of every transaction on this Session."""
    tid = session.info.get("tenant_id")
    if tid:
        connection.execute(
            text("SELECT set_config('app.tenant_id', :tid, true)"),
            {"tid": str(tid)},
        )


def set_tenant_context(session: Session, tenant_id: UUID) -> None:
    """Bind app.tenant_id for the current and subsequent transactions on this Session."""
    tid = str(tenant_id)
    session.info["tenant_id"] = tid
    session.execute(
        text("SELECT set_config('app.tenant_id', :tid, true)"),
        {"tid": tid},
    )


def verify_non_superuser_db_role() -> None:
    """Refuse to boot if the DB role is a superuser or bypasses RLS."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT current_user, rolsuper, rolbypassrls "
                "FROM pg_roles WHERE rolname = current_user"
            )
        ).first()
    if row is None:
        raise RuntimeError("Could not inspect current PostgreSQL role.")
    role_name, is_super, bypass_rls = row[0], bool(row[1]), bool(row[2])
    if is_super or bypass_rls:
        raise RuntimeError(
            f"Refusing to boot: DB role '{role_name}' has rolsuper={is_super}, "
            f"rolbypassrls={bypass_rls}. Connect as non-superuser esa_app."
        )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
