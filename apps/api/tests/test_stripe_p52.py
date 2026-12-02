import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Tenant
from esa.plans import effective_plan_id
from fastapi.testclient import TestClient
from sqlalchemy import select


def _sign_stripe_payload(payload: bytes, secret: str) -> str:
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode("utf-8"), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def test_stripe_checkout_webhook_idempotency_and_grace_period(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_123")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_123")
    get_settings.cache_clear()

    try:
        email = f"p52-{uuid.uuid4().hex[:8]}@acme.test"
        with TestClient(app, base_url="https://testserver") as client:
            s_resp = client.post(
                "/auth/signup",
                json={
                    "email": email,
                    "password": "StripeStrongPassword99!",
                    "tenant_name": "Stripe Org",
                },
            )
            assert s_resp.status_code == 200
            tenant_id = uuid.UUID(s_resp.json()["tenant_id"])

            # 1. Checkout creates Stripe session
            mock_resp = MagicMock()
            mock_resp.json.return_value = {
                "id": "cs_test_1",
                "url": "https://checkout.stripe.com/pay/cs_test_1",
            }
            with patch("esa.routers.billing.httpx.post", return_value=mock_resp):
                chk = client.post("/billing/checkout", json={"plan": "pro"})
                assert chk.status_code == 200
                assert chk.json()["url"].startswith("https://checkout.stripe.com/")

            # 2. Invalid webhook signature rejected
            bad_wh = client.post(
                "/stripe/webhook",
                content=b"{}",
                headers={"Stripe-Signature": "t=123,v1=bad"},
            )
            assert bad_wh.status_code == 400

            # 3. Signed checkout.session.completed upgrades tenant immediately
            evt1 = json.dumps(
                {
                    "id": f"evt_chk_{uuid.uuid4().hex[:8]}",
                    "type": "checkout.session.completed",
                    "data": {
                        "object": {
                            "customer": f"cus_{uuid.uuid4().hex[:8]}",
                            "client_reference_id": str(tenant_id),
                            "metadata": {"tenant_id": str(tenant_id), "plan": "pro"},
                        }
                    },
                }
            ).encode("utf-8")
            sig1 = _sign_stripe_payload(evt1, "whsec_test_123")
            wh1 = client.post("/stripe/webhook", content=evt1, headers={"Stripe-Signature": sig1})
            assert wh1.status_code == 200
            assert wh1.json() == {"ok": True}

            # Duplicate event is idempotent
            wh1_dup = client.post(
                "/stripe/webhook", content=evt1, headers={"Stripe-Signature": sig1}
            )
            assert wh1_dup.status_code == 200
            assert wh1_dup.json() == {"ok": True, "duplicate": True}

            with SessionLocal() as db:
                set_tenant_context(db, tenant_id)
                t = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
                assert t is not None
                assert t.plan == "pro"
                assert t.subscription_status == "active"
                customer_id = t.stripe_customer_id
                assert customer_id

            # 4. Payment failed sets 7-day grace period; still effective pro during grace
            evt2 = json.dumps(
                {
                    "id": f"evt_fail_{uuid.uuid4().hex[:8]}",
                    "type": "invoice.payment_failed",
                    "data": {"object": {"customer": customer_id}},
                }
            ).encode("utf-8")
            sig2 = _sign_stripe_payload(evt2, "whsec_test_123")
            wh2 = client.post("/stripe/webhook", content=evt2, headers={"Stripe-Signature": sig2})
            assert wh2.status_code == 200

            with SessionLocal() as db:
                set_tenant_context(db, tenant_id)
                t = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
                assert t is not None
                assert t.subscription_status == "past_due"
                assert t.grace_period_ends_at is not None
                assert (
                    effective_plan_id(t.plan, t.subscription_status, t.grace_period_ends_at)
                    == "pro"
                )
                expired = datetime.now(UTC) - timedelta(seconds=1)
                assert effective_plan_id(t.plan, t.subscription_status, expired) == "free"

            # 5. Subscription deleted downgrades to free
            evt3 = json.dumps(
                {
                    "id": f"evt_del_{uuid.uuid4().hex[:8]}",
                    "type": "customer.subscription.deleted",
                    "data": {"object": {"customer": customer_id}},
                }
            ).encode("utf-8")
            sig3 = _sign_stripe_payload(evt3, "whsec_test_123")
            wh3 = client.post("/stripe/webhook", content=evt3, headers={"Stripe-Signature": sig3})
            assert wh3.status_code == 200

            with SessionLocal() as db:
                set_tenant_context(db, tenant_id)
                t = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
                assert t is not None
                assert t.plan == "free"
                assert t.subscription_status == "canceled"
    finally:
        get_settings.cache_clear()
