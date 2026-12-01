from __future__ import annotations

import uuid

from esa.config import get_settings
from esa.db import SessionLocal
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from sqlalchemy import text


def test_one_million_row_csv_shows_exact_row_count_in_api_and_suggestions() -> None:
    email = f"meta-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    signup = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert signup.status_code == 200
    tenant_id = uuid.UUID(signup.json()["tenant_id"])

    try:
        lines = ["id,val\n"] + [f"{i},{i % 100}\n" for i in range(1_000_000)]
        csv_bytes = "".join(lines).encode("utf-8")

        up = client.post(
            "/files/upload-url",
            json={"name": "million.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
        )
        assert up.status_code == 200
        file_id = uuid.UUID(up.json()["file_id"])

        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=f"{tenant_id}/uploads/{file_id}/million.csv",
            Body=csv_bytes,
        )
        ingest_tabular_file(file_id, tenant_id)

        files_resp = client.get("/files")
        assert files_resp.status_code == 200
        item = files_resp.json()[0]
        assert item["row_count"] == 1_000_000
        assert item["col_count"] == 2
        assert item["source_kind"] == "tabular"
        assert item["version"] == 1
        assert len(item["content_sha256"]) == 64

        detail_resp = client.get(f"/files/{file_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["row_count"] == 1_000_000

        sug_resp = client.get("/threads/suggestions")
        assert sug_resp.status_code == 200
        assert sug_resp.json()["sources"][0]["row_count"] == 1_000_000
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
