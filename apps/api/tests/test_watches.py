import uuid

from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Watch
from esa.notifications import InMemoryNotifier
from esa.routers.watches import check_watch_and_notify
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def test_watches_crud_and_threshold_crossing() -> None:
    email = f"watch-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    login = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert login.status_code == 200
    tenant_id = uuid.UUID(login.json()["tenant_id"])

    with SessionLocal() as db:
        db.execute(text("UPDATE tenants SET plan = 'pro' WHERE id = :tid"), {"tid": tenant_id})
        db.commit()

    try:
        # Create watch
        c_resp = client.post(
            "/watches",
            json={
                "question": "What was overall churn in Q3 2026?",
                "schedule": "0 9 * * *",
                "threshold": {"field": "overall_churn_pct", "op": "gt", "value": 4.0},
            },
        )
        assert c_resp.status_code == 201
        wid = uuid.UUID(c_resp.json()["id"])

        # Seeded threshold crossing triggers email notification
        notifier = InMemoryNotifier()
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            w = db.scalars(select(Watch).where(Watch.id == wid)).first()
            assert w is not None
            crossed = check_watch_and_notify(
                w,
                scalars={"overall_churn_pct": 5.0},
                recipient_email=email,
                notifier=notifier,
            )
            db.commit()
            assert crossed is True
            assert len(notifier.sent) == 1
            assert notifier.sent[0][0] == email

        # Pause watch via PATCH
        p_resp = client.patch(f"/watches/{wid}", json={"active": False})
        assert p_resp.status_code == 200
        assert p_resp.json()["active"] is False

        # Delete watch
        d_resp = client.delete(f"/watches/{wid}")
        assert d_resp.status_code == 200
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
