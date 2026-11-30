import time
import uuid
from pathlib import Path

import openpyxl
import pytest
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.ingest.tabular import (
    IngestionError,
    ingest_tabular_file,
    profile_arrow_table,
    read_tabular_to_arrow,
)
from esa.models import File, Tenant
from esa.storage import ensure_bucket, get_s3_client
from sqlalchemy import select, text


def test_malformed_json_reports_line(tmp_path: Path) -> None:
    bad_json = tmp_path / "export.json"
    bad_json.write_text('[\n  {"a": 1},\n  {"a": }\n]\n', encoding="utf-8")

    with pytest.raises(IngestionError) as exc_info:
        read_tabular_to_arrow(bad_json, "export.json")
    assert "export.json" in str(exc_info.value)
    assert "line 3" in str(exc_info.value)


def test_xlsx_and_pii_detection(tmp_path: Path) -> None:
    xlsx_path = tmp_path / "accounts.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["account_id", "contact_email", "mrr"])
    ws.append(["a1", "alice@acme.com", 1200])
    ws.append(["a2", "bob@beta.io", 2400])
    wb.save(xlsx_path)

    table = read_tabular_to_arrow(xlsx_path, "accounts.xlsx")
    profiles = {p["column_name"]: p for p in profile_arrow_table(table)}
    assert profiles["contact_email"]["is_pii"] is True
    assert profiles["mrr"]["is_pii"] is False
    assert profiles["mrr"]["distinct_count"] == 2


def test_ingest_error_persisted_for_malformed_json(tmp_path: Path) -> None:
    tenant_id = uuid.uuid4()
    file_id = uuid.uuid4()
    key = f"{tenant_id}/uploads/{file_id}/bad.json"

    bad = tmp_path / "bad.json"
    bad.write_text('{"a": 1}\n{not valid json}\n', encoding="utf-8")

    settings = get_settings()
    ensure_bucket()
    s3 = get_s3_client()
    s3.upload_file(str(bad), settings.s3_bucket, key)

    with SessionLocal() as db:
        db.add(Tenant(id=tenant_id, name="Test"))
        db.flush()
        set_tenant_context(db, tenant_id)
        db.add(
            File(
                id=file_id,
                tenant_id=tenant_id,
                name="bad.json",
                mime="application/json",
                bytes=bad.stat().st_size,
                status="processing",
                storage_path=key,
            )
        )
        db.commit()

    try:
        ingest_tabular_file(file_id, tenant_id)
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            assert f is not None
            assert f.status == "error"
            assert f.error is not None
            assert "line 2" in f.error
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()


def test_one_million_row_csv_under_10s(tmp_path: Path) -> None:
    csv_path = tmp_path / "million.csv"
    header = "id,segment,mrr\n"
    chunk = "1,Enterprise,1200\n2,Mid-Market,450\n3,SMB,99\n4,Enterprise,2400\n" * 2500
    with csv_path.open("w", encoding="utf-8") as fp:
        fp.write(header)
        for _ in range(100):  # 100 * 10,000 = 1,000,000 rows
            fp.write(chunk)

    t0 = time.perf_counter()
    table = read_tabular_to_arrow(csv_path, "million.csv")
    profiles = profile_arrow_table(table)
    elapsed = time.perf_counter() - t0

    assert table.num_rows == 1_000_000
    assert len(profiles) == 3
    assert elapsed < 10.0, f"1M-row CSV ingestion took {elapsed:.2f}s (limit 10s)"
