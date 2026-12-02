import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select, text, update
from sqlalchemy.orm import Session

from esa.auth import (
    CurrentUser,
    DevPasswordProvider,
    append_audit_log,
    clear_auth_cookies,
    generate_raw_token,
    get_current_user,
    hash_token,
    require_role,
)
from esa.config import get_settings
from esa.db import get_db, set_tenant_context
from esa.email import EmailMessage, get_email_provider, render_invite_email
from esa.limits import assert_feature_enabled, check_seat_limit
from esa.models import (
    AuditLog,
    AuthToken,
    Dataset,
    File,
    Message,
    Tenant,
    Thread,
    User,
    UserSession,
    Watch,
)
from esa.storage import get_s3_client

router = APIRouter(tags=["admin"])

_require_admin = require_role("Owner", "Admin")
_require_owner = require_role("Owner")


class InviteRequest(BaseModel):
    email: str
    password: str | None = None
    role: Literal["Admin", "Analyst", "Viewer"] = "Analyst"


class RoleChangeRequest(BaseModel):
    role: Literal["Admin", "Analyst", "Viewer"]


class TransferOwnershipRequest(BaseModel):
    target_user_id: uuid.UUID


class WorkspacePatch(BaseModel):
    name: str | None = None
    workspace_context: str | None = Field(default=None, max_length=500)
    disable_external_research: bool | None = None


@router.get("/admin/audit")
def get_audit_log(
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, str]]:
    set_tenant_context(db, user.tenant_id)
    assert_feature_enabled(db, user.tenant_id, "audit_log")
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="admin.audit_read",
        target=f"tenant:{user.tenant_id}",
    )
    db.commit()

    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.tenant_id == user.tenant_id)
        .order_by(desc(AuditLog.at), desc(AuditLog.id))
        .limit(200)
    ).all()
    return [
        {
            "id": str(r.id),
            "actor": r.actor,
            "action": r.action,
            "target": r.target,
            "at": r.at.isoformat(),
            "prev_hash": r.prev_hash,
            "hash": r.hash,
        }
        for r in rows
    ]


@router.get("/admin/users")
def list_team_members(
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    set_tenant_context(db, user.tenant_id)
    members = db.scalars(
        select(User).where(User.tenant_id == user.tenant_id).order_by(User.created_at)
    ).all()
    return [
        {
            "id": str(m.id),
            "email": m.email,
            "role": m.role,
            "email_verified": m.email_verified,
            "created_at": m.created_at.isoformat(),
        }
        for m in members
    ]


@router.post("/admin/invitations", status_code=status.HTTP_201_CREATED)
def invite_user(
    body: InviteRequest,
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
    assert_feature_enabled(db, user.tenant_id, "roles")
    check_seat_limit(db, user.tenant_id)
    email = body.email.strip().lower()
    existing = db.scalars(select(User).where(User.email == email)).first()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    ph = DevPasswordProvider()
    raw_password = body.password if body.password else generate_raw_token()
    invited = User(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        email=email,
        password_hash=ph.hash_password(raw_password),
        role=body.role,
        email_verified=bool(body.password),
    )
    db.add(invited)
    db.flush()

    raw_reset = generate_raw_token()
    db.add(
        AuthToken(
            tenant_id=user.tenant_id,
            user_id=invited.id,
            kind="reset",
            token_hash=hash_token(raw_reset),
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="user.invite",
        target=f"user:{invited.id}",
    )
    tenant = db.get(Tenant, user.tenant_id)
    db.commit()

    invite_url = f"{get_settings().esa_app_base_url}/reset-password?token={raw_reset}"
    subject, text_body, html_body = render_invite_email(
        tenant.name if tenant else "ESA Workspace",
        user.email,
        invite_url,
    )
    get_email_provider().send(
        EmailMessage(to=invited.email, subject=subject, text=text_body, html=html_body)
    )
    return {"id": str(invited.id), "email": invited.email, "role": invited.role}


@router.patch("/admin/users/{target_user_id}/role")
def change_user_role(
    target_user_id: uuid.UUID,
    body: RoleChangeRequest,
    user: Annotated[CurrentUser, Depends(_require_owner)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
    assert_feature_enabled(db, user.tenant_id, "roles")
    target = db.scalars(
        select(User).where(User.id == target_user_id, User.tenant_id == user.tenant_id)
    ).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    target.role = body.role
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="user.role_change",
        target=f"user:{target.id}:{body.role}",
    )
    db.commit()
    return {"id": str(target.id), "role": target.role}


@router.delete("/admin/users/{target_user_id}")
def remove_team_member(
    target_user_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, user.tenant_id)
    if target_user_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove yourself from the workspace",
        )
    target = db.scalars(
        select(User).where(User.id == target_user_id, User.tenant_id == user.tenant_id)
    ).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.role == "Owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove workspace Owner; transfer ownership first",
        )
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="user.remove",
        target=f"user:{target.id}",
    )
    db.delete(target)
    db.commit()
    return {"ok": True}


@router.post("/admin/transfer-ownership")
def transfer_ownership(
    body: TransferOwnershipRequest,
    user: Annotated[CurrentUser, Depends(_require_owner)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
    target = db.scalars(
        select(User).where(User.id == body.target_user_id, User.tenant_id == user.tenant_id)
    ).first()
    current = db.scalars(
        select(User).where(User.id == user.id, User.tenant_id == user.tenant_id)
    ).first()
    if target is None or current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    target.role = "Owner"
    current.role = "Admin"
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="workspace.transfer_ownership",
        target=f"user:{target.id}",
    )
    db.commit()
    return {"new_owner_id": str(target.id), "previous_owner_role": current.role}


@router.get("/workspace")
def get_workspace(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "plan": tenant.plan,
        "workspace_context": tenant.workspace_context or "",
        "disable_external_research": bool(tenant.disable_external_research),
    }


@router.patch("/workspace")
def update_workspace(
    body: WorkspacePatch,
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    if body.name is not None and body.name.strip():
        tenant.name = body.name.strip()
    if body.workspace_context is not None:
        tenant.workspace_context = body.workspace_context.strip()[:500]
    if body.disable_external_research is not None:
        tenant.disable_external_research = body.disable_external_research
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="workspace.update",
        target=f"tenant:{tenant.id}",
    )
    db.commit()
    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "plan": tenant.plan,
        "workspace_context": tenant.workspace_context or "",
        "disable_external_research": bool(tenant.disable_external_research),
    }


@router.get("/workspace/export")
def export_workspace_data(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    set_tenant_context(db, user.tenant_id)
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    threads = db.scalars(select(Thread).where(Thread.tenant_id == user.tenant_id)).all()
    messages = db.scalars(select(Message).where(Message.tenant_id == user.tenant_id)).all()
    datasets = db.scalars(select(Dataset).where(Dataset.tenant_id == user.tenant_id)).all()
    files = db.scalars(select(File).where(File.tenant_id == user.tenant_id)).all()
    watches = db.scalars(select(Watch).where(Watch.tenant_id == user.tenant_id)).all()
    audits = db.scalars(
        select(AuditLog).where(AuditLog.tenant_id == user.tenant_id).order_by(AuditLog.at)
    ).all()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "workspace.json",
            json.dumps(
                {
                    "tenant": {
                        "id": str(tenant.id) if tenant else str(user.tenant_id),
                        "name": tenant.name if tenant else "",
                        "plan": tenant.plan if tenant else "free",
                    },
                    "threads": [
                        {"id": str(t.id), "title": t.title, "created_at": t.created_at.isoformat()}
                        for t in threads
                    ],
                    "messages": [
                        {
                            "id": str(m.id),
                            "thread_id": str(m.thread_id),
                            "role": m.role,
                            "blocks": m.blocks,
                            "created_at": m.created_at.isoformat(),
                        }
                        for m in messages
                    ],
                    "datasets": [
                        {"id": str(d.id), "alias": d.alias, "display_name": d.display_name}
                        for d in datasets
                    ],
                    "watches": [
                        {"id": str(w.id), "question": w.question, "schedule": w.schedule}
                        for w in watches
                    ],
                },
                indent=2,
            ),
        )
        zf.writestr(
            "audit_log.json",
            json.dumps(
                [
                    {
                        "id": str(a.id),
                        "actor": a.actor,
                        "action": a.action,
                        "target": a.target,
                        "at": a.at.isoformat(),
                    }
                    for a in audits
                ],
                indent=2,
            ),
        )
        settings = get_settings()
        s3 = get_s3_client()
        for f in files:
            try:
                obj = s3.get_object(Bucket=settings.s3_bucket, Key=f.storage_path)
                zf.writestr(f"files/{f.id}_{f.name}", obj["Body"].read())
            except Exception:
                continue

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="esa-export.zip"'},
    )


@router.post("/workspace/delete")
def soft_delete_workspace(
    response: Response,
    user: Annotated[CurrentUser, Depends(_require_owner)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    set_tenant_context(db, user.tenant_id)
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    now = datetime.now(UTC)
    tenant.deleted_at = now
    db.execute(
        update(UserSession)
        .where(UserSession.tenant_id == user.tenant_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="workspace.soft_delete",
        target=f"tenant:{tenant.id}",
    )
    db.commit()
    clear_auth_cookies(response)
    return {"ok": True, "purge_after": (now + timedelta(days=7)).isoformat()}


def purge_expired_deleted_workspaces(db: Session) -> int:
    """Purge tenants soft-deleted more than 7 days ago along with all S3 objects."""
    cutoff = datetime.now(UTC) - timedelta(days=7)
    expired = db.scalars(
        select(Tenant).where(Tenant.deleted_at.is_not(None), Tenant.deleted_at <= cutoff)
    ).all()
    if not expired:
        return 0
    settings = get_settings()
    s3 = get_s3_client()
    purged = 0
    for tenant in expired:
        prefix = f"{tenant.id}/"
        try:
            paginator = s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=settings.s3_bucket, Prefix=prefix):
                objs = [{"Key": o["Key"]} for o in page.get("Contents", [])]
                if objs:
                    s3.delete_objects(Bucket=settings.s3_bucket, Delete={"Objects": objs})
        except Exception:
            pass
        db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant.id})
        purged += 1
    db.commit()
    return purged
