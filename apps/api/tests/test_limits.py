import uuid

from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Message, Run
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.support.fake_email import verify_last_signup_email


def test_daily_cost_ceiling_blocks_new_runs() -> None:
    email = f"limits-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    login = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert login.status_code == 200
    verify_last_signup_email(client)
    tenant_id = uuid.UUID(login.json()["tenant_id"])

    try:
        t_resp = client.post("/threads", json={"title": "Cost Test"})
        thread_id = uuid.UUID(t_resp.json()["id"])

        # Seed a run that hits the free plan $1.00 daily ceiling
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            msg_id = uuid.uuid4()
            db.add(
                Message(
                    id=msg_id,
                    tenant_id=tenant_id,
                    thread_id=thread_id,
                    role="user",
                    blocks=[{"type": "answer", "text": "seed", "cites": []}],
                )
            )
            db.flush()
            db.add(
                Run(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    message_id=msg_id,
                    status="done",
                    cost_usd=1.25,
                )
            )
            db.commit()

        blocked = client.post(
            f"/threads/{thread_id}/messages",
            json={"text": "Should be blocked"},
        )
        assert blocked.status_code == 429
        assert "Daily cost ceiling" in blocked.json()["detail"]
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
