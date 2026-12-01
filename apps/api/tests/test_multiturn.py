import io
import json
import uuid
from pathlib import Path

import pyarrow.csv as pacsv
import yaml
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.demo_data import build_saas_tables
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.models import File
from esa.storage import ensure_bucket, get_s3_client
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


def test_golden_multiturn_session_memory() -> None:
    root = Path(__file__).resolve().parents[3]
    mt_path = root / "evals" / "golden" / "multiturn.yaml"
    cases = yaml.safe_load(mt_path.read_text(encoding="utf-8"))

    email = f"mt-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    login = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert login.status_code == 200
    verify_last_signup_email(client)
    tenant_id = uuid.UUID(login.json()["tenant_id"])
    user_id = uuid.UUID(login.json()["id"])

    settings = get_settings()
    ensure_bucket()
    s3 = get_s3_client()

    try:
        file_ids: list[uuid.UUID] = []
        for name, tbl in build_saas_tables().items():
            sink = io.BytesIO()
            pacsv.write_csv(tbl, sink)
            raw = sink.getvalue()
            fid = uuid.uuid4()
            key = f"{tenant_id}/uploads/{fid}/{name}.csv"
            s3.put_object(Bucket=settings.s3_bucket, Key=key, Body=raw)
            with SessionLocal() as db:
                set_tenant_context(db, tenant_id)
                db.add(
                    File(
                        id=fid,
                        tenant_id=tenant_id,
                        name=f"{name}.csv",
                        mime="text/csv",
                        bytes=len(raw),
                        status="processing",
                        storage_path=key,
                        uploaded_by=user_id,
                    )
                )
                db.commit()
            file_ids.append(fid)
        for fid in file_ids:
            ingest_tabular_file(fid, tenant_id)

        for case in cases:
            t_resp = client.post("/threads", json={"title": case["id"]})
            thread_id = t_resp.json()["id"]
            for turn in case["turns"]:
                m_resp = client.post(
                    f"/threads/{thread_id}/messages",
                    json={"text": turn["question"]},
                )
                run_id = m_resp.json()["run_id"]
                sse_resp = client.get(f"/runs/{run_id}/events")
                events = _parse_sse(sse_resp.text)
                blocks = [d for n, d in events if n == "block"]
                assert turn["expect_contains"] in str(blocks[0]["text"])
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
