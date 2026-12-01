import uuid

from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Tenant, Thread, User
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def test_healthz() -> None:
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_rls_tenant_isolation() -> None:
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    thread_a = uuid.uuid4()
    thread_b = uuid.uuid4()

    with SessionLocal() as db:
        db.add_all(
            [
                Tenant(id=tenant_a, name="Tenant A"),
                Tenant(id=tenant_b, name="Tenant B"),
            ]
        )
        db.flush()
        set_tenant_context(db, tenant_a)
        db.add(
            User(
                id=user_a,
                tenant_id=tenant_a,
                email=f"a-{tenant_a}@example.com",
                role="Owner",
            )
        )
        db.flush()
        db.add(Thread(id=thread_a, tenant_id=tenant_a, user_id=user_a, title="Secret A"))
        db.flush()

        set_tenant_context(db, tenant_b)
        db.add(
            User(
                id=user_b,
                tenant_id=tenant_b,
                email=f"b-{tenant_b}@example.com",
                role="Owner",
            )
        )
        db.flush()
        db.add(Thread(id=thread_b, tenant_id=tenant_b, user_id=user_b, title="Secret B"))
        db.commit()

    try:
        # Query under non-superuser role `esa_app` with tenant_a context
        with SessionLocal() as db:
            db.execute(text("SET LOCAL ROLE esa_app"))
            set_tenant_context(db, tenant_a)
            rows = db.scalars(select(Thread)).all()
            assert len(rows) == 1
            assert rows[0].id == thread_a
            assert rows[0].title == "Secret A"

        # Query under non-superuser role `esa_app` with tenant_b context
        with SessionLocal() as db:
            db.execute(text("SET LOCAL ROLE esa_app"))
            set_tenant_context(db, tenant_b)
            rows = db.scalars(select(Thread)).all()
            assert len(rows) == 1
            assert rows[0].id == thread_b
            assert rows[0].title == "Secret B"

        # Query with no tenant context returns zero rows
        with SessionLocal() as db:
            db.execute(text("SET LOCAL ROLE esa_app"))
            rows = db.scalars(select(Thread)).all()
            assert rows == []
    finally:
        with SessionLocal() as db:
            db.execute(
                text("DELETE FROM tenants WHERE id IN (:a, :b)"),
                {"a": tenant_a, "b": tenant_b},
            )
            db.commit()
