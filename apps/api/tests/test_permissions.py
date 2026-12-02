import uuid

from esa.cli import verify_audit_chain
from esa.db import SessionLocal
from esa.main import app
from fastapi.testclient import TestClient
from sqlalchemy import text


def test_permission_matrix_and_audit_chain() -> None:
    owner_email = f"owner-{uuid.uuid4()}@acme.test"
    viewer_email = f"viewer-{uuid.uuid4()}@acme.test"
    analyst_email = f"analyst-{uuid.uuid4()}@acme.test"

    owner = TestClient(app, base_url="https://testserver")
    res = owner.post("/auth/signup", json={"email": owner_email, "password": "pw1234567890"})
    assert res.status_code == 200
    tenant_id = uuid.UUID(res.json()["tenant_id"])

    with SessionLocal() as db:
        db.execute(text("UPDATE tenants SET plan = 'pro' WHERE id = :tid"), {"tid": tenant_id})
        db.commit()

    try:
        # Owner invites Viewer and Analyst
        v_inv = owner.post(
            "/admin/invitations",
            json={"email": viewer_email, "password": "pw123456", "role": "Viewer"},
        )
        assert v_inv.status_code == 201
        viewer_id = v_inv.json()["id"]

        a_inv = owner.post(
            "/admin/invitations",
            json={"email": analyst_email, "password": "pw123456", "role": "Analyst"},
        )
        assert a_inv.status_code == 201

        viewer = TestClient(app, base_url="https://testserver")
        assert viewer.post(
            "/auth/login", json={"email": viewer_email, "password": "pw123456"}
        ).status_code == 200

        analyst = TestClient(app, base_url="https://testserver")
        assert analyst.post(
            "/auth/login", json={"email": analyst_email, "password": "pw123456"}
        ).status_code == 200

        # Viewer denied upload, export, invite, role change, audit read, workspace update
        assert viewer.post(
            "/files/upload-url", json={"name": "a.csv", "mime": "text/csv", "bytes": 10}
        ).status_code == 403
        assert viewer.post(f"/briefs/{uuid.uuid4()}/export?format=pdf").status_code == 403
        assert viewer.get("/admin/audit").status_code == 403
        assert viewer.patch("/workspace", json={"name": "New"}).status_code == 403

        # Analyst denied admin audit & role change, allowed workspace read
        assert analyst.get("/admin/audit").status_code == 403
        assert analyst.patch(
            f"/admin/users/{viewer_id}/role", json={"role": "Analyst"}
        ).status_code == 403
        assert analyst.get("/workspace").status_code == 200

        # Owner allowed role change, workspace update, and audit read
        assert owner.patch(
            f"/admin/users/{viewer_id}/role", json={"role": "Analyst"}
        ).status_code == 200
        assert owner.patch("/workspace", json={"name": "Acme Corp"}).status_code == 200
        audit_res = owner.get("/admin/audit")
        assert audit_res.status_code == 200
        assert len(audit_res.json()) >= 4

        # Audit hash chain verifies cleanly
        ok, count = verify_audit_chain(tenant_id)
        assert ok is True
        assert count >= 4
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
