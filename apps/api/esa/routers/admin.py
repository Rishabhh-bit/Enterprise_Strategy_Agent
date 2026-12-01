import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from esa.auth import (
    CurrentUser,
    DevPasswordProvider,
    append_audit_log,
    get_current_user,
    require_role,
)
from esa.db import get_db, set_tenant_context
from esa.models import AuditLog, Tenant, User

router = APIRouter(tags=["admin"])

_require_admin = require_role("Owner", "Admin")
_require_owner = require_role("Owner")


class InviteRequest(BaseModel):
    email: str
    password: str
    role: Literal["Admin", "Analyst", "Viewer"] = "Analyst"


class RoleChangeRequest(BaseModel):
    role: Literal["Admin", "Analyst", "Viewer"]


class WorkspacePatch(BaseModel):
    name: str | None = None
    workspace_context: str | None = Field(default=None, max_length=500)


@router.get("/admin/audit")
def get_audit_log(
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, str]]:
    set_tenant_context(db, user.tenant_id)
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


@router.post("/admin/invitations", status_code=status.HTTP_201_CREATED)
def invite_user(
    body: InviteRequest,
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
    email = body.email.strip().lower()
    existing = db.scalars(select(User).where(User.email == email)).first()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    ph = DevPasswordProvider()
    invited = User(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        email=email,
        password_hash=ph.hash_password(body.password),
        role=body.role,
    )
    db.add(invited)
    db.flush()
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="user.invite",
        target=f"user:{invited.id}",
    )
    db.commit()
    return {"id": str(invited.id), "email": invited.email, "role": invited.role}


@router.patch("/admin/users/{target_user_id}/role")
def change_user_role(
    target_user_id: uuid.UUID,
    body: RoleChangeRequest,
    user: Annotated[CurrentUser, Depends(_require_owner)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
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


@router.get("/workspace")
def get_workspace(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "plan": tenant.plan,
        "workspace_context": tenant.workspace_context or "",
    }


@router.patch("/workspace")
def update_workspace(
    body: WorkspacePatch,
    user: Annotated[CurrentUser, Depends(_require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    tenant = db.scalars(select(Tenant).where(Tenant.id == user.tenant_id)).first()
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    if body.name is not None and body.name.strip():
        tenant.name = body.name.strip()
    if body.workspace_context is not None:
        tenant.workspace_context = body.workspace_context.strip()[:500]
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
    }
