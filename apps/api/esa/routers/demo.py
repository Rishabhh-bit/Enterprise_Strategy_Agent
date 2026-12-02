from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from esa.auth import (
    DevPasswordProvider,
    create_user_session,
    generate_raw_token,
)
from esa.config import get_settings
from esa.db import get_db, set_tenant_context
from esa.ingest.tabular import ingest_tabular_file
from esa.models import File, Tenant, User
from esa.routers.auth import UserResponse
from esa.security import check_auth_rate_limit, verify_turnstile_token
from esa.storage import ensure_bucket, get_s3_client

router = APIRouter(tags=["demo"])

SAMPLE_ACCOUNTS_CSV = (
    b"account_id,company_name,segment,plan,mrr,seats,status\n"
    b"acct_0001,Northstar Cloud,Enterprise,Enterprise,4200,85,active\n"
    b"acct_0002,Harbor Logistics,Mid-Market,Pro,980,18,active\n"
    b"acct_0003,Beacon Retail,SMB,Starter,149,4,churned\n"
    b"acct_0004,Summit Health,Enterprise,Enterprise,5100,110,active\n"
    b"acct_0005,Cedar Analytics,Mid-Market,Pro,1250,22,churned\n"
)

SAMPLE_PRICING_CSV = (
    b"plan,price_monthly_usd,included_runs_day,included_seats\n"
    b"Starter,49,20,10\n"
    b"Pro,199,250,50\n"
    b"Enterprise,799,2500,250\n"
)


class DemoStartRequest(BaseModel):
    turnstile_token: str | None = None


@router.post("/demo/start", response_model=UserResponse)
def start_demo_workspace(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    body: DemoStartRequest | None = None,
) -> UserResponse:
    fwd = request.headers.get("x-forwarded-for")
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")
    if not (get_settings().esa_env == "test" and ip in ("", "testclient", "127.0.0.1", "::1")):
        check_auth_rate_limit("demo", f"ip:{ip or 'unknown'}", limit=1, window_seconds=86400)
    verify_turnstile_token(body.turnstile_token if body else None, ip)

    now = datetime.now(UTC)
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    demo_email = f"demo-{uuid.uuid4().hex[:10]}@demo.esa.local"

    tenant = Tenant(
        id=tenant_id,
        name="Sample Workspace",
        plan="free",
        demo_expires_at=now + timedelta(hours=24),
    )
    db.add(tenant)
    db.flush()
    set_tenant_context(db, tenant_id)

    user = User(
        id=user_id,
        tenant_id=tenant_id,
        email=demo_email,
        password_hash=DevPasswordProvider().hash_password(generate_raw_token()),
        role="Owner",
        email_verified=True,
    )
    db.add(user)
    db.flush()

    settings = get_settings()
    ensure_bucket()
    s3 = get_s3_client()
    seeded_files: list[uuid.UUID] = []
    for fname, raw in [("accounts.csv", SAMPLE_ACCOUNTS_CSV), ("pricing.csv", SAMPLE_PRICING_CSV)]:
        fid = uuid.uuid4()
        key = f"{tenant_id}/uploads/{fid}/{fname}"
        s3.put_object(Bucket=settings.s3_bucket, Key=key, Body=raw)
        db.add(
            File(
                id=fid,
                tenant_id=tenant_id,
                name=fname,
                mime="text/csv",
                bytes=len(raw),
                status="processing",
                storage_path=key,
                uploaded_by=user_id,
            )
        )
        seeded_files.append(fid)

    create_user_session(db, request, response, user)
    db.commit()

    for fid in seeded_files:
        ingest_tabular_file(fid, tenant_id)

    return UserResponse(
        id=str(user.id),
        tenant_id=str(tenant.id),
        tenant_name=tenant.name,
        email=user.email,
        role=user.role,
        email_verified=True,
    )


def purge_expired_demo_tenants(db: Session) -> int:
    """Purge ephemeral demo tenants past their 24h TTL along with S3 objects."""
    now = datetime.now(UTC)
    expired = db.scalars(
        select(Tenant).where(Tenant.demo_expires_at.is_not(None), Tenant.demo_expires_at <= now)
    ).all()
    if not expired:
        return 0
    settings = get_settings()
    s3 = get_s3_client()
    purged = 0
    for tenant in expired:
        try:
            paginator = s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=settings.s3_bucket, Prefix=f"{tenant.id}/"):
                objs = [{"Key": o["Key"]} for o in page.get("Contents", [])]
                if objs:
                    s3.delete_objects(Bucket=settings.s3_bucket, Delete={"Objects": objs})
        except Exception:
            pass
        db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant.id})
        purged += 1
    db.commit()
    return purged
