import json
import uuid

from esa.db import SessionLocal
from esa.main import app
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.support.fake_email import verify_last_signup_email


def _parse_sse(raw: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    for chunk in raw.strip().split("\n\n"):
        if not chunk.strip():
            continue
        ev = ""
        data_line = "{}"
        for line in chunk.splitlines():
            if line.startswith("event: "):
                ev = line[len("event: ") :]
            elif line.startswith("data: "):
                data_line = line[len("data: ") :]
        events.append((ev, json.loads(data_line)))
    return events


def test_threads_stub_run_sse_and_cancel() -> None:
    email = f"threads-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    login = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert login.status_code == 200
    verify_last_signup_email(client)
    tenant_id = uuid.UUID(login.json()["tenant_id"])

    try:
        # Create thread
        t_resp = client.post("/threads", json={"title": "Q3 Churn"})
        assert t_resp.status_code == 201
        thread_id = t_resp.json()["id"]

        # List threads
        list_resp = client.get("/threads")
        assert list_resp.status_code == 200
        assert any(t["id"] == thread_id for t in list_resp.json())

        # Post message -> run_id
        m_resp = client.post(f"/threads/{thread_id}/messages", json={"text": "What was Q3 churn?"})
        assert m_resp.status_code == 200
        run_id = m_resp.json()["run_id"]

        # Read SSE events in order
        sse_resp = client.get(f"/runs/{run_id}/events")
        assert sse_resp.status_code == 200
        events = _parse_sse(sse_resp.text)
        names = [name for name, _ in events]
        assert names == [
            "plan",
            "step_start",
            "step_done",
            "block",
            "block",
            "block",
            "done",
        ]
        assert events[3][1]["type"] == "answer"
        assert "No sources are ready" in events[3][1]["text"]
        assert events[4][1]["type"] == "caveats"
        assert events[5][1]["type"] == "trace"

        # Persisted messages in GET /threads/{id}
        detail = client.get(f"/threads/{thread_id}")
        assert detail.status_code == 200
        msgs = detail.json()["messages"]
        assert len(msgs) == 2
        assert msgs[0]["role"] == "user"
        assert msgs[1]["role"] == "assistant"

        # Cancel test: post another message (queued), cancel run before worker executes, then stream
        import asyncio
        from unittest.mock import AsyncMock, patch

        from esa.runs import run_durable_execution

        with patch("esa.routers.threads.run_durable_execution", new=AsyncMock()):
            m2_resp = client.post(f"/threads/{thread_id}/messages", json={"text": "Cancel me"})
            run2_id = m2_resp.json()["run_id"]
        del_resp = client.delete(f"/runs/{run2_id}")
        assert del_resp.status_code == 200

        me = client.get("/me").json()
        asyncio.run(
            run_durable_execution(
                run_id=uuid.UUID(run2_id),
                tenant_id=tenant_id,
                user_id=uuid.UUID(me["id"]),
                user_email=me["email"],
                user_role=me["role"],
            )
        )

        sse2_resp = client.get(f"/runs/{run2_id}/events")
        events2 = _parse_sse(sse2_resp.text)
        assert [name for name, _ in events2] == ["cancelled"]
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
