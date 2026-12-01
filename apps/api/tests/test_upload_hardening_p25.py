import uuid

from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import File, Tenant
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from sqlalchemy import select


def _signup_and_get_tenant(client: TestClient, email: str) -> tuple[uuid.UUID, uuid.UUID]:
    resp = client.post(
        "/auth/signup",
        json={"email": email, "password": "StrongPassword123!", "tenant_name": "Hardening Org"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return uuid.UUID(data["tenant_id"]), uuid.UUID(data["id"])


def test_renamed_exe_as_csv_is_rejected() -> None:
    email = f"p25-exe-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        _signup_and_get_tenant(client, email)

        exe_bytes = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00"
        up = client.post(
            "/files/upload-url",
            json={"name": "malware.csv", "mime": "text/csv", "bytes": len(exe_bytes)},
        )
        assert up.status_code == 200, up.text
        file_id = up.json()["file_id"]
        key = up.json()["fields"]["key"]

        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(Bucket=settings.s3_bucket, Key=key, Body=exe_bytes)

        comp = client.post(f"/files/{file_id}/complete")
        assert comp.status_code == 400
        assert "Executable" in comp.json()["detail"]


def test_missing_s3_object_rejected_on_complete() -> None:
    email = f"p25-miss-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        _signup_and_get_tenant(client, email)

        up = client.post(
            "/files/upload-url",
            json={"name": "missing.csv", "mime": "text/csv", "bytes": 100},
        )
        assert up.status_code == 200
        file_id = up.json()["file_id"]

        comp = client.post(f"/files/{file_id}/complete")
        assert comp.status_code == 400
        assert "not found in storage" in comp.json()["detail"]


def test_oversized_s3_object_rejected_on_complete() -> None:
    email = f"p25-over-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        _signup_and_get_tenant(client, email)

        up = client.post(
            "/files/upload-url",
            json={"name": "small.csv", "mime": "text/csv", "bytes": 10},
        )
        assert up.status_code == 200
        file_id = up.json()["file_id"]
        key = up.json()["fields"]["key"]

        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=b"col1,col2\n1,2\n3,4\n5,6\n",
        )

        comp = client.post(f"/files/{file_id}/complete")
        assert comp.status_code == 400
        assert "exceeds allowed limit" in comp.json()["detail"]


def test_plan_file_quota_enforced() -> None:
    email = f"p25-quota-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        tenant_id, user_id = _signup_and_get_tenant(client, email)

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            tenant = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
            assert tenant is not None
            assert tenant.plan == "free"
            for idx in range(25):
                db.add(
                    File(
                        tenant_id=tenant_id,
                        name=f"existing_{idx}.csv",
                        mime="text/csv",
                        bytes=100,
                        status="ready",
                        storage_path=f"{tenant_id}/uploads/dummy-{idx}.csv",
                        uploaded_by=user_id,
                    )
                )
            db.commit()

        up = client.post(
            "/files/upload-url",
            json={"name": "one_too_many.csv", "mime": "text/csv", "bytes": 50},
        )
        assert up.status_code == 403
        assert "quota" in up.json()["detail"].lower()
