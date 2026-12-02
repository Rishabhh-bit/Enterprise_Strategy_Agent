from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, append_audit_log, require_role
from esa.config import get_settings
from esa.db import get_db, set_tenant_context
from esa.models import StripeEvent, Tenant
from esa.plans import PLANS, PlanSpec

router = APIRouter(tags=["billing"])

_require_owner = require_role("Owner")


class CheckoutRequest(BaseModel):
    plan: Literal["pro", "enterprise"]


@router.get("/plans", response_model=list[PlanSpec])
def list_plans() -> list[PlanSpec]:
    return [PLANS["free"], PLANS["pro"], PLANS["enterprise"]]


@router.post("/billing/checkout")
def create_checkout_session(
    body: CheckoutRequest,
    user: Annotated[CurrentUser, Depends(_require_owner)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    settings = get_settings()
    if not settings.stripe_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stripe billing is not configured.",
        )

    price_id = (
        settings.stripe_price_pro
        if body.plan == "pro"
        else settings.stripe_price_enterprise
    ) or f"price_{body.plan}_monthly"

    set_tenant_context(db, user.tenant_id)
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    form: dict[str, str] = {
        "mode": "subscription",
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "client_reference_id": str(user.tenant_id),
        "metadata[tenant_id]": str(user.tenant_id),
        "metadata[plan]": body.plan,
        "success_url": f"{settings.esa_app_base_url}/settings?checkout=success",
        "cancel_url": f"{settings.esa_app_base_url}/settings?checkout=cancel",
    }
    if tenant and tenant.stripe_customer_id:
        form["customer"] = tenant.stripe_customer_id
    else:
        form["customer_email"] = user.email

    resp = httpx.post(
        "https://api.stripe.com/v1/checkout/sessions",
        auth=(settings.stripe_secret_key, ""),
        data=form,
        timeout=10.0,
    )
    resp.raise_for_status()
    data = resp.json()
    return {"url": str(data["url"]), "session_id": str(data["id"])}


@router.post("/billing/portal")
def create_portal_session(
    user: Annotated[CurrentUser, Depends(_require_owner)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    settings = get_settings()
    if not settings.stripe_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stripe billing is not configured.",
        )
    set_tenant_context(db, user.tenant_id)
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    if tenant is None or not tenant.stripe_customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Stripe customer for this workspace.",
        )
    resp = httpx.post(
        "https://api.stripe.com/v1/billing_portal/sessions",
        auth=(settings.stripe_secret_key, ""),
        data={
            "customer": tenant.stripe_customer_id,
            "return_url": f"{settings.esa_app_base_url}/settings",
        },
        timeout=10.0,
    )
    resp.raise_for_status()
    data = resp.json()
    return {"url": str(data["url"])}


def verify_stripe_signature(payload: bytes, sig_header: str, secret: str) -> None:
    if not sig_header or not secret:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing signature")
    parts: dict[str, str] = {}
    for item in sig_header.split(","):
        if "=" in item:
            k, v = item.strip().split("=", 1)
            parts[k] = v
    ts = parts.get("t", "")
    v1 = parts.get("v1", "")
    if not ts or not v1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature")
    signed_payload = f"{ts}.".encode() + payload
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, v1):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Signature mismatch")


@router.post("/stripe/webhook")
async def stripe_webhook(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    settings = get_settings()
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    verify_stripe_signature(payload, sig, settings.stripe_webhook_secret)

    event: dict[str, Any] = json.loads(payload.decode("utf-8"))
    event_id = str(event.get("id", ""))
    event_type = str(event.get("type", ""))
    if not event_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing event id")

    existing = db.scalars(select(StripeEvent).where(StripeEvent.id == event_id)).first()
    if existing is not None:
        return {"ok": True, "duplicate": True}

    obj = dict(event.get("data", {}).get("object", {}))
    metadata = dict(obj.get("metadata", {}))
    customer_id = str(obj.get("customer", "")) if obj.get("customer") else ""
    tenant_id_str = str(metadata.get("tenant_id") or obj.get("client_reference_id") or "")

    tenant: Tenant | None = None
    if tenant_id_str:
        try:
            tid = uuid.UUID(tenant_id_str)
            set_tenant_context(db, tid)
            tenant = db.scalars(select(Tenant).where(Tenant.id == tid)).first()
        except ValueError:
            tenant = None
    if tenant is None and customer_id:
        tenant = db.scalars(select(Tenant).where(Tenant.stripe_customer_id == customer_id)).first()

    if tenant is not None:
        set_tenant_context(db, tenant.id)
        if event_type == "checkout.session.completed":
            new_plan = str(metadata.get("plan", "pro"))
            if new_plan in PLANS:
                tenant.plan = new_plan
            if customer_id:
                tenant.stripe_customer_id = customer_id
            tenant.subscription_status = "active"
            tenant.grace_period_ends_at = None
            append_audit_log(
                db=db,
                tenant_id=tenant.id,
                actor="stripe:webhook",
                action="billing.checkout_completed",
                target=f"plan:{tenant.plan}",
            )
        elif event_type == "customer.subscription.updated":
            sub_status = str(obj.get("status", "active"))
            tenant.subscription_status = sub_status
            if sub_status in ("active", "trialing"):
                tenant.grace_period_ends_at = None
        elif event_type == "invoice.payment_failed":
            tenant.subscription_status = "past_due"
            if tenant.grace_period_ends_at is None:
                tenant.grace_period_ends_at = datetime.now(UTC) + timedelta(days=7)
            append_audit_log(
                db=db,
                tenant_id=tenant.id,
                actor="stripe:webhook",
                action="billing.payment_failed",
                target=f"tenant:{tenant.id}",
            )
        elif event_type == "customer.subscription.deleted":
            tenant.subscription_status = "canceled"
            tenant.plan = "free"
            tenant.grace_period_ends_at = None
            append_audit_log(
                db=db,
                tenant_id=tenant.id,
                actor="stripe:webhook",
                action="billing.subscription_deleted",
                target=f"tenant:{tenant.id}",
            )

    db.add(StripeEvent(id=event_id, event_type=event_type))
    db.commit()
    return {"ok": True}
