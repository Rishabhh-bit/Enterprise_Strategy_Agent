import uuid
from unittest.mock import AsyncMock, patch

from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Message, Run
from fastapi.testclient import TestClient
from tests.support.fake_email import verify_last_signup_email


def test_read_patch_delete_thread_never_429_when_over_limit() -> None:
    email = f"p32-read-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        signup = client.post(
            "/auth/signup",
            json={"email": email, "password": "StrongPassword123!", "tenant_name": "Limits Org"},
        )
        assert signup.status_code == 200
        verify_last_signup_email(client)
        tenant_id = uuid.UUID(signup.json()["tenant_id"])
        user_id = uuid.UUID(signup.json()["id"])

        t_resp = client.post("/threads", json={"title": "Readable Thread"})
        assert t_resp.status_code == 201
        thread_id = t_resp.json()["id"]

        # Put tenant over free-plan $1.00 daily cost ceiling
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            msg = Message(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                thread_id=uuid.UUID(thread_id),
                role="user",
                blocks=[{"type": "answer", "text": "x", "cites": []}],
                citations={},
            )
            db.add(msg)
            db.flush()
            db.add(
                Run(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    user_id=user_id,
                    message_id=msg.id,
                    route={},
                    status="done",
                    cost_usd=2.0,
                )
            )
            db.commit()

        assert client.get(f"/threads/{thread_id}").status_code == 200
        assert (
            client.patch(f"/threads/{thread_id}", json={"title": "Renamed"}).status_code == 200
        )
        assert client.post(f"/threads/{thread_id}/messages", json={"text": "hi"}).status_code == 429
        assert client.delete(f"/threads/{thread_id}").status_code == 200


def test_max_two_concurrent_runs_per_user() -> None:
    email = f"p32-conc-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        signup = client.post(
            "/auth/signup",
            json={"email": email, "password": "StrongPassword123!", "tenant_name": "Conc Org"},
        )
        assert signup.status_code == 200
        verify_last_signup_email(client)
        t_resp = client.post("/threads", json={"title": "Concurrency"})
        thread_id = t_resp.json()["id"]

        with patch("esa.routers.threads.run_durable_execution", new=AsyncMock()):
            r1 = client.post(f"/threads/{thread_id}/messages", json={"text": "q1"})
            assert r1.status_code == 200
            r2 = client.post(f"/threads/{thread_id}/messages", json={"text": "q2"})
            assert r2.status_code == 200
            r3 = client.post(f"/threads/{thread_id}/messages", json={"text": "q3"})
            assert r3.status_code == 429
            assert "concurrent" in r3.json()["detail"].lower()
