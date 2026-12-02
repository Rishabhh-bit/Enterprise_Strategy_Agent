import uuid

from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Message, Run, Tenant, Thread
from fastapi.testclient import TestClient
from sqlalchemy import select


def test_p53_feature_gating_free_vs_pro() -> None:
    email = f"p53-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        s_resp = client.post(
            "/auth/signup",
            json={"email": email, "password": "GatingStrongPassword99!", "tenant_name": "Gate Org"},
        )
        assert s_resp.status_code == 200
        tenant_id = uuid.UUID(s_resp.json()["tenant_id"])

        # Seed a brief message for export gating test
        msg_id = uuid.uuid4()
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            th = Thread(tenant_id=tenant_id, user_id=uuid.UUID(s_resp.json()["id"]), title="T")
            db.add(th)
            db.flush()
            db.add(
                Message(
                    id=msg_id,
                    tenant_id=tenant_id,
                    thread_id=th.id,
                    role="assistant",
                    blocks=[{"type": "answer", "text": "ok", "cites": []}],
                    citations={},
                )
            )
            db.commit()

        # Free plan blocks watches, pdf export, invitations/roles, audit_log
        assert client.post("/watches", json={"question": "churn?"}).status_code == 403
        assert client.post(f"/briefs/{msg_id}/export?format=pdf").status_code == 403
        assert (
            client.post(
                "/admin/invitations",
                json={"email": "new@acme.test", "role": "Analyst"},
            ).status_code
            == 403
        )
        assert client.get("/admin/audit").status_code == 403

        # Upgrade to Pro -> immediately usable
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            t = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
            assert t is not None
            t.plan = "pro"
            t.subscription_status = "active"
            db.commit()

        assert client.post("/watches", json={"question": "churn?"}).status_code == 201
        assert client.post(f"/briefs/{msg_id}/export?format=pdf").status_code == 200
        assert (
            client.post(
                "/admin/invitations",
                json={"email": f"inv-{uuid.uuid4().hex[:6]}@acme.test", "role": "Analyst"},
            ).status_code
            == 201
        )
        assert client.get("/admin/audit").status_code == 200


def test_p54_billing_usage_and_alert_thresholds() -> None:
    email = f"p54-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        s_resp = client.post(
            "/auth/signup",
            json={"email": email, "password": "UsageStrongPassword99!", "tenant_name": "Usage Org"},
        )
        assert s_resp.status_code == 200
        tenant_id = uuid.UUID(s_resp.json()["tenant_id"])

        u1 = client.get("/billing/usage")
        assert u1.status_code == 200
        assert u1.json()["plan_id"] == "free"
        assert u1.json()["alert_level"] is None

        # Push spend to 80% of free $5.00 monthly budget ($4.00)
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            th = Thread(tenant_id=tenant_id, user_id=uuid.UUID(s_resp.json()["id"]), title="U")
            db.add(th)
            db.flush()
            msg = Message(
                tenant_id=tenant_id,
                thread_id=th.id,
                role="user",
                blocks=[{"type": "answer", "text": "x", "cites": []}],
                citations={},
            )
            db.add(msg)
            db.flush()
            db.add(
                Run(
                    tenant_id=tenant_id,
                    user_id=uuid.UUID(s_resp.json()["id"]),
                    message_id=msg.id,
                    route={},
                    status="done",
                    cost_usd=4.1,
                )
            )
            db.commit()

        u2 = client.get("/billing/usage")
        assert u2.status_code == 200
        assert u2.json()["alert_level"] == "80%"
