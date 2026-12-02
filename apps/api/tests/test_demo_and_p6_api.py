import uuid
from datetime import UTC, datetime, timedelta

from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Feedback, Message, Run, Tenant, Thread
from esa.routers.demo import purge_expired_demo_tenants
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def test_p62_ephemeral_demo_start_cap_and_purge() -> None:
    with TestClient(app, base_url="https://testserver") as client:
        resp = client.post("/demo/start", json={})
        assert resp.status_code == 200
        data = resp.json()
        assert data["tenant_name"] == "Sample Workspace"
        assert data["email_verified"] is True
        tenant_id = uuid.UUID(data["tenant_id"])

        sug = client.get("/threads/suggestions")
        assert sug.status_code == 200
        assert len(sug.json()["sources"]) == 2
        assert sug.json()["total_sources"] == 2
        assert len(sug.json()["suggestions"]) == 3

        # Seed 10 runs to verify 10-run cap on demo tenant
        t_resp = client.post("/threads", json={"title": "Demo cap"})
        tid = uuid.UUID(t_resp.json()["id"])
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            m = Message(
                tenant_id=tenant_id,
                thread_id=tid,
                role="user",
                blocks=[{"type": "answer", "text": "x", "cites": []}],
                citations={},
            )
            db.add(m)
            db.flush()
            for _ in range(10):
                db.add(
                    Run(
                        tenant_id=tenant_id,
                        user_id=uuid.UUID(data["id"]),
                        message_id=m.id,
                        route={},
                        status="done",
                    )
                )
            db.commit()

        blocked = client.post(f"/threads/{tid}/messages", json={"text": "11th run"})
        assert blocked.status_code == 429
        assert "demo workspace" in blocked.json()["detail"].lower()

        # Expire and purge
        with SessionLocal() as db:
            db.execute(
                text("UPDATE tenants SET demo_expires_at = :past WHERE id = :tid"),
                {"past": datetime.now(UTC) - timedelta(minutes=5), "tid": tenant_id},
            )
            db.commit()
            assert purge_expired_demo_tenants(db) >= 1
            assert db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first() is None


def test_p65_feedback_and_p67_saved_questions() -> None:
    email = f"p6-api-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        s = client.post(
            "/auth/signup",
            json={"email": email, "password": "StrongPassword99!", "tenant_name": "P6 Org"},
        )
        assert s.status_code == 200
        tenant_id = uuid.UUID(s.json()["tenant_id"])
        user_id = uuid.UUID(s.json()["id"])

        msg_id = uuid.uuid4()
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            th = Thread(tenant_id=tenant_id, user_id=user_id, title="FB")
            db.add(th)
            db.flush()
            db.add(
                Message(
                    id=msg_id,
                    tenant_id=tenant_id,
                    thread_id=th.id,
                    role="assistant",
                    blocks=[{"type": "answer", "text": "ok", "cites": []}],
                    citations={},
                )
            )
            db.commit()

        fb = client.post(
            f"/messages/{msg_id}/feedback",
            json={"rating": 1, "note": "Clear SQL citation"},
        )
        assert fb.status_code == 200
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            row = db.scalars(select(Feedback).where(Feedback.message_id == msg_id)).first()
            assert row is not None and row.rating == 1

        sq = client.post("/saved-questions", json={"question": "What is MRR by segment?"})
        assert sq.status_code == 201
        sq_id = sq.json()["id"]
        lst = client.get("/saved-questions")
        assert lst.status_code == 200
        assert any(i["id"] == sq_id for i in lst.json())
        assert client.delete(f"/saved-questions/{sq_id}").status_code == 200
