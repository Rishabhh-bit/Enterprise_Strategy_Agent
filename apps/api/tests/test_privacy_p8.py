from __future__ import annotations

import asyncio
import uuid

from esa.agents.analyst import _format_column_profile
from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Message, Run, Tenant
from esa.orchestrator.executor import execute_analysis_run
from fastapi.testclient import TestClient
from tests.support.fake_llm import FakeLLMClient


def test_pii_column_samples_and_bounds_never_in_prompt() -> None:
    col = {
        "column_name": "customer_email",
        "dtype": "VARCHAR",
        "null_rate": 0.0,
        "distinct_count": 500,
        "min_value": "alice@example.com",
        "max_value": "zoe@example.com",
        "is_pii": True,
        "samples": ["alice@example.com", "bob@example.com"],
    }
    formatted = _format_column_profile(col)
    assert "PII" in formatted
    assert "alice@example.com" not in formatted
    assert "bob@example.com" not in formatted
    assert "zoe@example.com" not in formatted


def test_workspace_disable_external_research_toggle_and_enforcement(
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:
    with TestClient(app, base_url="https://testserver") as client:
        demo = client.post("/demo/start", json={})
        assert demo.status_code == 200
        tenant_id = demo.json()["tenant_id"]
        user_id = demo.json()["id"]
        email = demo.json()["email"]

        ws_before = client.get("/workspace")
        assert ws_before.status_code == 200
        assert ws_before.json()["disable_external_research"] is False

        ws_patch = client.patch("/workspace", json={"disable_external_research": True})
        assert ws_patch.status_code == 200
        assert ws_patch.json()["disable_external_research"] is True

        called = {"research": 0}

        async def fail_if_called(self, ctx, payload):  # type: ignore[no-untyped-def]
            called["research"] += 1
            raise AssertionError("ResearchAgent should not run when disable_external_research=True")

        monkeypatch.setattr("esa.agents.research.ResearchAgent.run", fail_if_called)
        monkeypatch.setattr("esa.orchestrator.executor.get_llm_client", lambda: FakeLLMClient())

        with SessionLocal() as db:
            set_tenant_context(db, uuid.UUID(tenant_id))
            t = db.get(Tenant, uuid.UUID(tenant_id))
            assert t is not None and t.disable_external_research is True

        thread_resp = client.post("/threads", json={"title": "Privacy check"})
        assert thread_resp.status_code == 201
        thread_id = uuid.UUID(thread_resp.json()["id"])

        msg_id = uuid.uuid4()
        run_id = uuid.uuid4()
        with SessionLocal() as db:
            set_tenant_context(db, uuid.UUID(tenant_id))
            db.add(
                Message(
                    id=msg_id,
                    tenant_id=uuid.UUID(tenant_id),
                    thread_id=thread_id,
                    role="user",
                    blocks=[{"type": "text", "text": "What are industry churn benchmarks?"}],
                )
            )
            db.flush()
            db.add(
                Run(
                    id=run_id,
                    tenant_id=uuid.UUID(tenant_id),
                    message_id=msg_id,
                    user_id=uuid.UUID(user_id),
                    status="running",
                )
            )
            db.commit()

        async def _collect() -> list[tuple[str, dict[str, object]]]:
            events: list[tuple[str, dict[str, object]]] = []
            async for ev, data in execute_analysis_run(
                run_id=run_id,
                thread_id=thread_id,
                tenant_id=uuid.UUID(tenant_id),
                user_id=uuid.UUID(user_id),
                user_email=email,
                user_role="Owner",
                question="What are industry churn benchmarks?",
                scope={},
                is_cancelled=lambda: False,
            ):
                events.append((ev, data))
            return events

        events = asyncio.run(_collect())
        assert called["research"] == 0
        assert any(ev == "done" for ev, _ in events)
