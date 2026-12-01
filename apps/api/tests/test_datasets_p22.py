from __future__ import annotations

import uuid

from esa.config import get_settings
from esa.datasets import register_dataset_for_file
from esa.db import SessionLocal, set_tenant_context
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.models import File
from esa.sandbox import execute_s3_parquet_sql
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def test_duplicate_4x_and_distinct_data_csvs_both_queryable() -> None:
    email = f"ds-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    signup = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert signup.status_code == 200
    tenant_id = uuid.UUID(signup.json()["tenant_id"])

    try:
        settings = get_settings()
        ensure_bucket()
        s3 = get_s3_client()

        # 1. Upload the exact same CSV 4 times -> leaves 1 Dataset
        same_csv = b"id,val\n1,100\n2,200\n"
        for i in range(4):
            up = client.post(
                "/files/upload-url",
                json={"name": f"dup_{i}.csv", "mime": "text/csv", "bytes": len(same_csv)},
            )
            assert up.status_code == 200
            fid = uuid.UUID(up.json()["file_id"])
            s3.put_object(
                Bucket=settings.s3_bucket,
                Key=f"{tenant_id}/uploads/{fid}/dup_{i}.csv",
                Body=same_csv,
            )
            ingest_tabular_file(fid, tenant_id)

        ds_resp = client.get("/datasets")
        assert ds_resp.status_code == 200
        assert len(ds_resp.json()) == 1
        assert ds_resp.json()[0]["alias"] == "dup_0"

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            dup_files = db.scalars(
                select(File).where(File.tenant_id == tenant_id, File.status == "duplicate")
            ).all()
            assert len(dup_files) == 3
            assert all("Already uploaded as dup_0.csv" in (f.error or "") for f in dup_files)

        # 2. Upload two different CSVs both named data.csv -> distinct aliases, both queryable
        csv1 = b"id,amount\n1,10\n"
        csv2 = b"id,amount\n2,25\n"
        for body in (csv1, csv2):
            up = client.post(
                "/files/upload-url",
                json={"name": "data.csv", "mime": "text/csv", "bytes": len(body)},
            )
            assert up.status_code == 200
            fid = uuid.UUID(up.json()["file_id"])
            s3.put_object(
                Bucket=settings.s3_bucket,
                Key=f"{tenant_id}/uploads/{fid}/data.csv",
                Body=body,
            )
            ingest_tabular_file(fid, tenant_id)

        ds_list = client.get("/datasets").json()
        data_ds = [d for d in ds_list if d["alias"].startswith("data")]
        assert len(data_ds) == 2
        aliases = {d["alias"] for d in data_ds}
        assert aliases == {"data", "data_2"}

        # Both aliases are queryable via DuckDB
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            files_map = {
                f.id: f.parquet_path
                for f in db.scalars(select(File).where(File.tenant_id == tenant_id)).all()
                if f.parquet_path
            }
        s3_keys = {d["alias"]: files_map[uuid.UUID(d["current_file_id"])] for d in data_ds}
        r1 = execute_s3_parquet_sql(
            "SELECT SUM(amount) AS s FROM data", s3_keys, s3, settings.s3_bucket
        )
        r2 = execute_s3_parquet_sql(
            "SELECT SUM(amount) AS s FROM data_2", s3_keys, s3, settings.s3_bucket
        )
        assert r1.rows[0]["s"] == 10
        assert r2.rows[0]["s"] == 25

        # 3. Replace mode keeps 1 dataset and increments version
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f3 = File(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                name="data.csv",
                mime="text/csv",
                bytes=10,
                status="ready",
                storage_path=f"{tenant_id}/uploads/x/data.csv",
                content_sha256="replaced-sha-" + str(uuid.uuid4())[:8],
            )
            db.add(f3)
            db.flush()
            reg = register_dataset_for_file(db, tenant_id, f3, resolution="replace")
            assert reg["duplicate"] is False
            assert f3.version == 2
            db.commit()
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
