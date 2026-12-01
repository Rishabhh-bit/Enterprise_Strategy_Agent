from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import desc, select, text, update
from sqlalchemy.orm import Session

from esa.auth import (
    CurrentUser,
    append_audit_log,
    authenticate_dev_user,
    clear_auth_cookies,
    create_user_session,
    generate_raw_token,
    get_current_user,
    get_dev_provider,
    hash_token,
    refresh_cookie_name,
    signup_dev_user,
    validate_password_strength,
)
from esa.config import get_settings
from esa.db import get_db, set_tenant_context
from esa.email import EmailMessage, get_email_provider, render_reset_email, render_verify_email
from esa.models import AuthToken, Tenant, User, UserSession
from esa.security import check_auth_rate_limit, verify_turnstile_token

router = APIRouter(tags=["auth"])

VERIFY_TOKEN_TTL = timedelta(hours=24)
RESET_TOKEN_TTL = timedelta(minutes=30)


class LoginRequest(BaseModel):
    email: str
    password: str


class SignupRequest(BaseModel):
    email: str
    password: str
    tenant_name: str | None = None
    turnstile_token: str | None = None


class VerifyEmailRequest(BaseModel):
    token: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class UserResponse(BaseModel):
    id: str | None = None
    tenant_id: str | None = None
    tenant_name: str | None = None
    email: str
    role: str = "Owner"
    email_verified: bool = False
    message: str | None = None


def _issue_auth_token(
    db: Session, user: User, kind: str, ttl: timedelta
) -> str:
    raw = generate_raw_token()
    db.add(
        AuthToken(
            tenant_id=user.tenant_id,
            user_id=user.id,
            kind=kind,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + ttl,
        )
    )
    return raw


def _client_ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    host = request.client.host if request.client else ""
    if get_settings().esa_env == "test" and host in ("", "testclient"):
        return None
    return host or "unknown"


@router.post("/auth/login", response_model=UserResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    normalized_email = body.email.strip().lower()
    ip = _client_ip(request)
    if ip:
        check_auth_rate_limit("login", f"ip:{ip}")
    check_auth_rate_limit("login", f"email:{normalized_email}")
    user = authenticate_dev_user(
        db=db,
        email=normalized_email,
        password=body.password,
    )
    create_user_session(db, request, response, user)
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="auth.login",
        target=f"user:{user.id}",
    )
    db.commit()

    tenant = db.get(Tenant, user.tenant_id)
    return UserResponse(
        id=str(user.id),
        tenant_id=str(user.tenant_id),
        tenant_name=tenant.name if tenant else None,
        email=user.email,
        role=user.role,
        email_verified=user.email_verified,
    )


@router.post("/auth/signup", response_model=UserResponse)
def signup(
    body: SignupRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    normalized_email = body.email.strip().lower()
    ip = _client_ip(request)
    if ip:
        check_auth_rate_limit("signup", f"ip:{ip}")
    check_auth_rate_limit("signup", f"email:{normalized_email}")
    verify_turnstile_token(body.turnstile_token, ip or "")
    user = signup_dev_user(
        db=db,
        email=normalized_email,
        password=body.password,
        tenant_name=body.tenant_name,
    )
    msg = "Check your inbox to verify your email."
    if user is None:
        return UserResponse(
            email=normalized_email,
            email_verified=False,
            message=msg,
        )

    raw_verify = _issue_auth_token(db, user, "verify", VERIFY_TOKEN_TTL)
    settings = get_settings()
    if settings.esa_env == "test" and settings.esa_e2e_auto_verify:
        user.email_verified = True
    create_user_session(db, request, response, user)
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="auth.signup",
        target=f"user:{user.id}",
    )
    db.commit()

    verify_url = f"{get_settings().esa_app_base_url}/verify-email?token={raw_verify}"
    subject, text_body, html_body = render_verify_email(verify_url)
    get_email_provider().send(
        EmailMessage(to=user.email, subject=subject, text=text_body, html=html_body)
    )

    tenant = db.get(Tenant, user.tenant_id)
    return UserResponse(
        id=str(user.id),
        tenant_id=str(user.tenant_id),
        tenant_name=tenant.name if tenant else None,
        email=user.email,
        role=user.role,
        email_verified=user.email_verified,
        message=msg,
    )


def _consume_verify_token(db: Session, raw_token: str) -> None:
    thash = hash_token(raw_token)
    db.execute(text("SELECT set_config('app.token_hash', :th, true)"), {"th": thash})
    tok = db.scalars(
        select(AuthToken).where(
            AuthToken.token_hash == thash,
            AuthToken.kind == "verify",
        )
    ).first()
    now = datetime.now(UTC)
    if tok is None or tok.used_at is not None or tok.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token",
        )
    set_tenant_context(db, tok.tenant_id)
    tok.used_at = now
    user = db.scalars(select(User).where(User.id == tok.user_id)).first()
    if user is not None:
        user.email_verified = True
    db.commit()


@router.post("/auth/verify-email")
def verify_email_post(
    body: VerifyEmailRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    _consume_verify_token(db, body.token)
    return {"ok": True}


@router.get("/auth/verify-email")
def verify_email_get(
    token: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    _consume_verify_token(db, token)
    return {"ok": True}


@router.post("/auth/resend-verification")
def resend_verification(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    set_tenant_context(db, current_user.tenant_id)
    user = db.scalars(select(User).where(User.id == current_user.id)).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.email_verified:
        return {"ok": True, "message": "Email is already verified."}
    raw_verify = _issue_auth_token(db, user, "verify", VERIFY_TOKEN_TTL)
    db.commit()
    verify_url = f"{get_settings().esa_app_base_url}/verify-email?token={raw_verify}"
    subject, text_body, html_body = render_verify_email(verify_url)
    get_email_provider().send(
        EmailMessage(to=user.email, subject=subject, text=text_body, html=html_body)
    )
    return {"ok": True, "message": "Check your inbox to verify your email."}


@router.post("/auth/forgot-password")
def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    email = body.email.strip().lower()
    ip = _client_ip(request)
    if ip:
        check_auth_rate_limit("reset", f"ip:{ip}")
    check_auth_rate_limit("reset", f"email:{email}")
    db.execute(text("SELECT set_config('app.login_email', :email, true)"), {"email": email})
    user = db.scalars(select(User).where(User.email == email)).first()
    if user is not None:
        set_tenant_context(db, user.tenant_id)
        raw_reset = _issue_auth_token(db, user, "reset", RESET_TOKEN_TTL)
        db.commit()
        reset_url = f"{get_settings().esa_app_base_url}/reset-password?token={raw_reset}"
        subject, text_body, html_body = render_reset_email(reset_url)
        get_email_provider().send(
            EmailMessage(to=user.email, subject=subject, text=text_body, html=html_body)
        )
    return {
        "ok": True,
        "message": "If an account exists for that email, a reset link has been sent.",
    }


@router.post("/auth/reset-password")
def reset_password(
    body: ResetPasswordRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    validate_password_strength(body.new_password)
    thash = hash_token(body.token)
    db.execute(text("SELECT set_config('app.token_hash', :th, true)"), {"th": thash})
    tok = db.scalars(
        select(AuthToken).where(
            AuthToken.token_hash == thash,
            AuthToken.kind == "reset",
        )
    ).first()
    now = datetime.now(UTC)
    if tok is None or tok.used_at is not None or tok.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )
    set_tenant_context(db, tok.tenant_id)
    tok.used_at = now
    user = db.scalars(select(User).where(User.id == tok.user_id)).first()
    if user is not None:
        user.password_hash = get_dev_provider().hash_password(body.new_password)
        db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    db.commit()
    return {"ok": True}


@router.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    refresh = request.cookies.get(refresh_cookie_name())
    if refresh:
        try:
            from esa.auth import decode_token

            payload = decode_token(refresh, "refresh")
            set_tenant_context(db, __import__("uuid").UUID(str(payload["tid"])))
            rhash = hash_token(refresh)
            db.execute(
                update(UserSession)
                .where(UserSession.refresh_token_hash == rhash, UserSession.revoked_at.is_(None))
                .values(revoked_at=datetime.now(UTC))
            )
            db.commit()
        except Exception:
            pass
    clear_auth_cookies(response)
    return {"ok": True}


@router.post("/auth/logout-all")
def logout_all(
    response: Response,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, current_user.tenant_id)
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    db.commit()
    clear_auth_cookies(response)
    return {"ok": True}


@router.get("/auth/sessions")
def list_sessions(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    set_tenant_context(db, current_user.tenant_id)
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
        .order_by(desc(UserSession.last_used_at))
    ).all()
    return [
        {
            "id": str(s.id),
            "user_agent": s.user_agent,
            "ip_address": s.ip_address,
            "created_at": s.created_at.isoformat(),
            "last_used_at": s.last_used_at.isoformat(),
        }
        for s in rows
    ]


@router.get("/me", response_model=UserResponse)
def me(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    set_tenant_context(db, current_user.tenant_id)
    tenant = db.get(Tenant, current_user.tenant_id)
    user = db.scalars(select(User).where(User.id == current_user.id)).first()
    return UserResponse(
        id=str(current_user.id),
        tenant_id=str(current_user.tenant_id),
        tenant_name=tenant.name if tenant else None,
        email=current_user.email,
        role=current_user.role,
        email_verified=user.email_verified if user is not None else False,
    )
