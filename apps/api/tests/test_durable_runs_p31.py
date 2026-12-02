import uuid
from unittest.mock import patch

from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Message, Run, RunEvent
from esa.runs import run_durable_execution
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from tests.support.fake_email import verify_last_signup_email


def test_durable_run_events_tail_and_idempotency() -> None:
    email = f"p31-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        signup = client.post(
            "/auth/signup",
            json={"email": email, "password": "StrongPassword123!", "tenant_name": "Durable Org"},
        )
        assert signup.status_code == 200
        verify_last_signup_email(client)
        tenant_id = uuid.UUID(signup.json()["tenant_id"])
        user_id = uuid.UUID(signup.json()["id"])

        t_resp = client.post("/threads", json={"title": "Durable test"})
        assert t_resp.status_code == 201
        thread_id = t_resp.json()["id"]

        m_resp = client.post(
            f"/threads/{thread_id}/messages",
            json={"text": "What is our total revenue?"},
        )
        assert m_resp.status_code == 200
        run_id = uuid.UUID(m_resp.json()["run_id"])

        # Background task runs inside TestClient; verify run_events were persisted
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            events = db.scalars(
                select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
            ).all()
            assert len(events) >= 2
            assert events[-1].event in ("done", "error")
            msg_count_before = db.scalar(
                select(func.count(Message.id)).where(
                    Message.thread_id == uuid.UUID(thread_id),
                    Message.role == "assistant",
                )
            )
            assert msg_count_before == 1

        # Tailing GET /runs/{id}/events never calls execute_analysis_run
        with patch("esa.runs.execute_analysis_run") as mock_exec:
            sse_all = client.get(f"/runs/{run_id}/events")
            assert sse_all.status_code == 200
            assert "event: done" in sse_all.text or "event: error" in sse_all.text
            assert "id: 1\n" in sse_all.text

            # Reconnect with Last-Event-ID skips already-seen events
            sse_tail = client.get(
                f"/runs/{run_id}/events",
                headers={"Last-Event-ID": str(len(events) - 1)},
            )
            assert sse_tail.status_code == 200
            assert "id: 1\n" not in sse_tail.text
            assert f"id: {len(events)}\n" in sse_tail.text
            mock_exec.assert_not_called()

        # Re-running durable execution on a completed run is idempotent (no duplicate message)
        import asyncio

        asyncio.run(
            run_durable_execution(
                run_id=run_id,
                tenant_id=tenant_id,
                user_id=user_id,
                user_email=email,
                user_role="Owner",
            )
        )
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            msg_count_after = db.scalar(
                select(func.count(Message.id)).where(
                    Message.thread_id == uuid.UUID(thread_id),
                    Message.role == "assistant",
                )
            )
            assert msg_count_after == 1


def test_get_thread_reports_active_run_id() -> None:
    email = f"p31-act-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        signup = client.post(
            "/auth/signup",
            json={"email": email, "password": "StrongPassword123!", "tenant_name": "Active Org"},
        )
        assert signup.status_code == 200
        verify_last_signup_email(client)
        tenant_id = uuid.UUID(signup.json()["tenant_id"])

        t_resp = client.post("/threads", json={"title": "Active run test"})
        thread_id = uuid.UUID(t_resp.json()["id"])

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            msg = Message(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                thread_id=thread_id,
                role="user",
                blocks=[{"type": "answer", "text": "hi", "cites": []}],
                citations={},
            )
            db.add(msg)
            db.flush()
            run = Run(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                message_id=msg.id,
                route={"thread_id": str(thread_id)},
                status="running",
            )
            db.add(run)
            db.commit()
            run_id_str = str(run.id)

        detail = client.get(f"/threads/{thread_id}")
        assert detail.status_code == 200
        assert detail.json()["active_run_id"] == run_id_str
