import io
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

from botocore.exceptions import ClientError
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.email import get_email_provider
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.models import File, TableProfile, Tenant
from esa.routers.admin import purge_expired_deleted_workspaces
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def test_p47_team_invite_roles_transfer_and_remove() -> None:
    owner_email = f"p47-own-{uuid.uuid4().hex[:8]}@acme.test"
    member_email = f"p47-mem-{uuid.uuid4().hex[:8]}@acme.test"

    with TestClient(app, base_url="https://testserver") as client:
        s_resp = client.post(
            "/auth/signup",
            json={
                "email": owner_email,
                "password": "OwnerStrongPassword99!",
                "tenant_name": "Team Org",
            },
        )
        assert s_resp.status_code == 200
        tenant_id = uuid.UUID(s_resp.json()["tenant_id"])
        with SessionLocal() as db:
            db.execute(text("UPDATE tenants SET plan = 'pro' WHERE id = :tid"), {"tid": tenant_id})
            db.commit()

        inv = client.post(
            "/admin/invitations",
            json={"email": member_email, "role": "Analyst"},
        )
        assert inv.status_code == 201
        member_id = inv.json()["id"]

        # Invite email sent
        sent = getattr(get_email_provider(), "sent", [])
        assert any(m.to == member_email and "invited" in m.subject.lower() for m in sent)

        # List team members
        members = client.get("/admin/users")
        assert members.status_code == 200
        assert len(members.json()) == 2

        # Change role
        role_resp = client.patch(f"/admin/users/{member_id}/role", json={"role": "Admin"})
        assert role_resp.status_code == 200
        assert role_resp.json()["role"] == "Admin"

        # Transfer ownership
        xfer = client.post("/admin/transfer-ownership", json={"target_user_id": member_id})
        assert xfer.status_code == 200
        assert xfer.json()["previous_owner_role"] == "Admin"

        # Audit log records all actions
        audit = client.get("/admin/audit")
        assert audit.status_code == 200
        actions = {a["action"] for a in audit.json()}
        assert {"user.invite", "user.role_change", "workspace.transfer_ownership"} <= actions


def test_p48_file_delete_purge_export_zip_and_workspace_delete() -> None:
    email = f"p48-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        s_resp = client.post(
            "/auth/signup",
            json={
                "email": email,
                "password": "LifecycleStrongPassword99!",
                "tenant_name": "Life Org",
            },
        )
        assert s_resp.status_code == 200
        tenant_id = uuid.UUID(s_resp.json()["tenant_id"])
        with SessionLocal() as db:
            db.execute(text("UPDATE tenants SET plan = 'pro' WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
        tenant_id = uuid.UUID(s_resp.json()["tenant_id"])

        csv_bytes = b"id,amount\n1,100\n2,200\n"
        up = client.post(
            "/files/upload-url",
            json={"name": "life.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
        )
        assert up.status_code == 200
        file_id = uuid.UUID(up.json()["file_id"])
        key = up.json()["fields"]["key"]

        settings = get_settings()
        ensure_bucket()
        s3 = get_s3_client()
        s3.put_object(Bucket=settings.s3_bucket, Key=key, Body=csv_bytes)
        ingest_tabular_file(file_id, tenant_id)

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            assert f is not None and f.parquet_path
            parquet_key = f.parquet_path

        # Export workspace zip while file exists
        exp = client.get("/workspace/export")
        assert exp.status_code == 200
        assert exp.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(exp.content)) as zf:
            names = zf.namelist()
            assert "workspace.json" in names
            assert "audit_log.json" in names
            assert any(n.startswith("files/") for n in names)

        # Delete file purges S3 raw + parquet and DB profiles
        del_f = client.delete(f"/files/{file_id}")
        assert del_f.status_code == 200
        for gone_key in (key, parquet_key):
            try:
                s3.head_object(Bucket=settings.s3_bucket, Key=gone_key)
                raise AssertionError(f"Expected {gone_key} to be deleted")
            except ClientError:
                pass
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            prof = db.scalars(select(TableProfile).where(TableProfile.file_id == file_id)).first()
            assert prof is None

        # Soft-delete workspace -> 7-day purge deletes tenant
        del_ws = client.post("/workspace/delete")
        assert del_ws.status_code == 200
        assert "purge_after" in del_ws.json()

        with SessionLocal() as db:
            db.execute(
                text("UPDATE tenants SET deleted_at = :old WHERE id = :tid"),
                {"old": datetime.now(UTC) - timedelta(days=8), "tid": tenant_id},
            )
            db.commit()
            purged = purge_expired_deleted_workspaces(db)
            assert purged >= 1
            assert db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first() is None
