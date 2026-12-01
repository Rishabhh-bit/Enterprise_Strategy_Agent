from __future__ import annotations

import json
import uuid

import pytest
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.ingest.tabular import ingest_tabular_file
from esa.llm.pricing import MODEL_PRICING_USD_PER_1M, compute_cost_usd
from esa.main import app
from esa.models import Run, RunStep
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from tests.support.fake_email import verify_last_signup_email


def test_real_cost_metering_records_exact_cost_and_blocks_at_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    priced_model = "test-priced-model"
    # High rate so a single run exceeds the $1.00 free plan ceiling
    MODEL_PRICING_USD_PER_1M[priced_model] = (10_000.0, 20_000.0)
    monkeypatch.setenv("ESA_MODEL_ROUTER", priced_model)
    monkeypatch.setenv("ESA_MODEL_ANALYST", priced_model)
    get_settings.cache_clear()

    email = f"cost-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    signup = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert signup.status_code == 200
    verify_last_signup_email(client)
    tenant_id = uuid.UUID(signup.json()["tenant_id"])

    try:
        csv_bytes = b"account_id,segment,mrr\na1,Enterprise,2400\n"
        up = client.post(
            "/files/upload-url",
            json={"name": "accounts.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
        )
        assert up.status_code == 200
        file_id = uuid.UUID(up.json()["file_id"])
        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=f"{tenant_id}/uploads/{file_id}/accounts.csv",
            Body=csv_bytes,
        )
        ingest_tabular_file(file_id, tenant_id)

        t_resp = client.post("/threads", json={"title": "Cost Check"})
        assert t_resp.status_code == 201
        thread_id = t_resp.json()["id"]

        m_resp = client.post(
            f"/threads/{thread_id}/messages",
            json={"text": "What is total MRR by segment?"},
        )
        assert m_resp.status_code == 200
        run_id = m_resp.json()["run_id"]

        sse = client.get(f"/runs/{run_id}/events")
        assert sse.status_code == 200

        # Extract TraceBlock cost from SSE
        trace_cost = None
        for line in sse.text.splitlines():
            if line.startswith("data: "):
                payload = json.loads(line[6:])
                if isinstance(payload, dict) and payload.get("type") == "trace":
                    trace_cost = payload.get("cost_usd")
        assert trace_cost is not None and trace_cost > 1.0

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            run = db.scalars(select(Run).where(Run.id == uuid.UUID(run_id))).first()
            steps = db.scalars(select(RunStep).where(RunStep.run_id == uuid.UUID(run_id))).all()
            assert run is not None
            assert run.cost_usd == pytest.approx(trace_cost)
            expected_step_sum = sum(
                compute_cost_usd(priced_model, s.tokens_in, s.tokens_out) for s in steps
            )
            assert sum(s.cost_usd for s in steps) == pytest.approx(expected_step_sum)
            assert run.cost_usd >= 1.0

        # Next run must be blocked with 429 and upgrade link
        blocked = client.post(
            f"/threads/{thread_id}/messages",
            json={"text": "Another question"},
        )
        assert blocked.status_code == 429
        assert "/settings" in blocked.json()["detail"]
    finally:
        MODEL_PRICING_USD_PER_1M.pop(priced_model, None)
        get_settings.cache_clear()
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
