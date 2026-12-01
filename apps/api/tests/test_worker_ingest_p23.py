from __future__ import annotations

import asyncio
import resource
import uuid
from pathlib import Path

from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.ingest.tabular import convert_csv_to_parquet_duckdb, profile_parquet_duckdb
from esa.main import app
from esa.models import File
from esa.storage import ensure_bucket, get_s3_client
from esa.worker import ingest_file_job
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def test_200mb_csv_ingests_with_duckdb_under_1gb_peak_memory(tmp_path: Path) -> None:
    csv_path = tmp_path / "big_200mb.csv"
    chunk = "".join(
        f"{i},Enterprise,{100 + (i % 900)}.50,2026-01-{(i % 28) + 1:02d}\n" for i in range(10_000)
    )
    chunk_bytes = chunk.encode("utf-8")
    with csv_path.open("wb") as fh:
        fh.write(b"account_id,segment,mrr,created_date\n")
        written = 0
        while written < 200 * 1024 * 1024:
            fh.write(chunk_bytes)
            written += len(chunk_bytes)

    assert csv_path.stat().st_size >= 200 * 1024 * 1024
    parquet_path = tmp_path / "big_200mb.parquet"

    rss_before_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    rows, cols = convert_csv_to_parquet_duckdb(csv_path, parquet_path)
    profiles = profile_parquet_duckdb(parquet_path)
    rss_after_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS ru_maxrss is in bytes; Linux is KB
    peak_mb = (
        rss_after_bytes / (1024 * 1024)
        if rss_after_bytes > 10_000_000
        else rss_after_bytes / 1024.0
    )
    print(
        f"200MB CSV DuckDB ingest: rows={rows}, cols={cols}, "
        f"peak_rss_mb={peak_mb:.1f} (before={rss_before_kb})"
    )

    assert rows > 4_000_000
    assert cols == 4
    assert len(profiles) == 4
    assert peak_mb < 1024.0


def test_worker_ingest_job_is_idempotent_after_mid_ingest_interruption() -> None:
    email = f"worker-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    signup = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert signup.status_code == 200
    tenant_id = uuid.UUID(signup.json()["tenant_id"])

    try:
        csv_bytes = b"id,segment,mrr\n1,SMB,200\n2,Enterprise,1200\n"
        up = client.post(
            "/files/upload-url",
            json={"name": "retry.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
        )
        assert up.status_code == 200
        file_id = uuid.UUID(up.json()["file_id"])

        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=f"{tenant_id}/uploads/{file_id}/retry.csv",
            Body=csv_bytes,
        )

        # Simulate worker killed mid-ingest (stuck in processing)
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            assert f is not None
            f.status = "processing"
            f.ingest_stage = "converting"
            f.ingest_percent = 25
            db.commit()

        # Worker restarts and re-runs ingest_file_job idempotently
        asyncio.run(ingest_file_job({}, str(file_id), str(tenant_id), "retry.csv"))
        asyncio.run(ingest_file_job({}, str(file_id), str(tenant_id), "retry.csv"))

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            assert f is not None
            assert f.status == "ready"
            assert f.ingest_stage == "ready"
            assert f.ingest_percent == 100
            assert f.row_count == 2
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
