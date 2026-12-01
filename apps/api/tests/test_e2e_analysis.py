import json
import uuid

from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.models import File, RunStep
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from sqlalchemy import select, text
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


def test_e2e_upload_csv_ask_question_and_trace_results() -> None:
    email = f"e2e-analyst-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    login = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert login.status_code == 200
    verify_last_signup_email(client)
    tenant_id = uuid.UUID(login.json()["tenant_id"])

    try:
        # 1. Request upload URL & upload CSV to MinIO
        csv_bytes = b"account_id,segment,mrr\na1,Enterprise,2400\na2,Mid-Market,800\na3,SMB,200\n"
        up_resp = client.post(
            "/files/upload-url",
            json={"name": "accounts.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
        )
        assert up_resp.status_code == 200
        file_id = uuid.UUID(up_resp.json()["file_id"])

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            assert f is not None
            storage_key = f.storage_path

        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(Bucket=settings.s3_bucket, Key=storage_key, Body=csv_bytes)
        ingest_tabular_file(file_id, tenant_id)

        # 2. Create thread & ask a question
        t_resp = client.post("/threads", json={"title": "MRR Check"})
        assert t_resp.status_code == 201
        thread_id = t_resp.json()["id"]

        m_resp = client.post(
            f"/threads/{thread_id}/messages",
            json={"text": "What is total MRR by segment?"},
        )
        assert m_resp.status_code == 200
        run_id = m_resp.json()["run_id"]

        # 3. Stream SSE events
        sse_resp = client.get(f"/runs/{run_id}/events")
        assert sse_resp.status_code == 200
        events = _parse_sse(sse_resp.text)

        blocks = [data for name, data in events if name == "block"]
        block_types = [b["type"] for b in blocks]
        assert block_types[0] == "answer"
        assert "exhibit" in block_types
        assert block_types[-2] == "caveats"
        assert block_types[-1] == "trace"

        # Verify answer contains computed 3400 (2400+800+200) and [c1]
        assert "3400" in str(blocks[0]["text"])

        # Verify evidence citation and /results/{id}/rows
        evidence = [data for name, data in events if name == "evidence"]
        assert len(evidence) >= 1
        result_id = evidence[0]["result_id"]
        rows_resp = client.get(f"/results/{result_id}/rows")
        assert rows_resp.status_code == 200
        assert rows_resp.json()["row_count"] == 3

        # Verify run_steps logged
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            steps = db.scalars(select(RunStep).where(RunStep.run_id == uuid.UUID(run_id))).all()
            agents = {s.agent for s in steps}
            assert {"router", "analyst"}.issubset(agents)
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
