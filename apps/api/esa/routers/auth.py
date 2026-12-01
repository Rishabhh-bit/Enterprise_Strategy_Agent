from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from esa.auth import (
    CurrentUser,
    append_audit_log,
    authenticate_dev_user,
    clear_auth_cookies,
    create_access_token,
    create_refresh_token,
    get_current_user,
    set_auth_cookies,
    signup_dev_user,
)
from esa.db import get_db
from esa.models import Tenant

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


class SignupRequest(BaseModel):
    email: str
    password: str
    tenant_name: str | None = None


class UserResponse(BaseModel):
    id: str
    tenant_id: str
    tenant_name: str | None = None
    email: str
    role: str


@router.post("/auth/login", response_model=UserResponse)
def login(
    body: LoginRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    user = authenticate_dev_user(
        db=db,
        email=body.email.strip().lower(),
        password=body.password,
    )
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="auth.login",
        target=f"user:{user.id}",
    )
    db.commit()

    access = create_access_token(user.id, user.tenant_id, user.role)
    refresh = create_refresh_token(user.id, user.tenant_id, user.role)
    set_auth_cookies(response, access, refresh)

    tenant = db.get(Tenant, user.tenant_id)
    return UserResponse(
        id=str(user.id),
        tenant_id=str(user.tenant_id),
        tenant_name=tenant.name if tenant else None,
        email=user.email,
        role=user.role,
    )


@router.post("/auth/signup", response_model=UserResponse)
def signup(
    body: SignupRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    user = signup_dev_user(
        db=db,
        email=body.email.strip().lower(),
        password=body.password,
        tenant_name=body.tenant_name,
    )
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="auth.signup",
        target=f"user:{user.id}",
    )
    db.commit()

    access = create_access_token(user.id, user.tenant_id, user.role)
    refresh = create_refresh_token(user.id, user.tenant_id, user.role)
    set_auth_cookies(response, access, refresh)

    tenant = db.get(Tenant, user.tenant_id)
    return UserResponse(
        id=str(user.id),
        tenant_id=str(user.tenant_id),
        tenant_name=tenant.name if tenant else None,
        email=user.email,
        role=user.role,
    )


@router.post("/auth/logout")
def logout(response: Response) -> dict[str, bool]:
    clear_auth_cookies(response)
    return {"ok": True}


@router.get("/me", response_model=UserResponse)
def me(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    tenant = db.get(Tenant, current_user.tenant_id)
    return UserResponse(
        id=str(current_user.id),
        tenant_id=str(current_user.tenant_id),
        tenant_name=tenant.name if tenant else None,
        email=current_user.email,
        role=current_user.role,
    )
