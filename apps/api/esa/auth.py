import hashlib
import json
import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Protocol

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import desc, select, text, update
from sqlalchemy.orm import Session

from esa.config import get_settings
from esa.db import get_db, set_tenant_context
from esa.models import AuditLog, Tenant, User, UserSession

ACCESS_COOKIE = "esa_access"
REFRESH_COOKIE = "esa_refresh"
ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)


def access_cookie_name() -> str:
    return "__Host-esa_access" if get_settings().esa_env == "prod" else ACCESS_COOKIE


def refresh_cookie_name() -> str:
    return "__Host-esa_refresh" if get_settings().esa_env == "prod" else REFRESH_COOKIE

ROLES = ("Owner", "Admin", "Analyst", "Viewer")

COMMON_PASSWORDS = frozenset(
    {
        "1234567890",
        "123456789012",
        "password12",
        "password123",
        "password1234",
        "qwerty1234",
        "qwertyuiop",
        "letmein123",
        "admin12345",
        "welcome123",
        "changeme12",
        "iloveyou12",
        "0000000000",
        "1111111111",
        "abcdefghij",
    }
)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_raw_token() -> str:
    return secrets.token_urlsafe(32)


def validate_password_strength(password: str) -> None:
    if len(password) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 10 characters.",
        )
    if password.lower() in COMMON_PASSWORDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is too common. Choose a stronger password.",
        )


def create_user_session(
    db: Session,
    request: Request,
    response: Response,
    user: User,
) -> UserSession:
    access = create_access_token(user.id, user.tenant_id, user.role)
    refresh = create_refresh_token(user.id, user.tenant_id, user.role)
    sess = UserSession(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        user_id=user.id,
        refresh_token_hash=hash_token(refresh),
        user_agent=(request.headers.get("user-agent") or "")[:512],
        ip_address=(request.client.host if request.client else "")[:64],
    )
    db.add(sess)
    set_auth_cookies(response, access, refresh)
    return sess


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    tenant_id: uuid.UUID
    email: str
    role: str


class AuthProvider(Protocol):
    def hash_password(self, password: str) -> str: ...
    def verify_password(self, password_hash: str, password: str) -> bool: ...


class DevPasswordProvider:
    def __init__(self) -> None:
        self._ph = PasswordHasher()

    def hash_password(self, password: str) -> str:
        return self._ph.hash(password)

    def verify_password(self, password_hash: str, password: str) -> bool:
        try:
            return self._ph.verify(password_hash, password)
        except VerifyMismatchError:
            return False


class OIDCProvider:
    """Stub for production OIDC integration."""

    def authenticate(self, id_token: str) -> CurrentUser:
        raise NotImplementedError("OIDCProvider is not configured")


def create_access_token(
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    role: str,
    expires_delta: timedelta = ACCESS_TTL,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "role": role,
        "typ": "access",
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.esa_jwt_secret, algorithm="HS256")


def create_refresh_token(
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    role: str,
    expires_delta: timedelta = REFRESH_TTL,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "role": role,
        "typ": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.esa_jwt_secret, algorithm="HS256")


def decode_token(token: str, expected_type: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload: dict[str, Any] = jwt.decode(
            token, settings.esa_jwt_secret, algorithms=["HS256"]
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc
    if payload.get("typ") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    return payload


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    secure = get_settings().esa_cookie_secure
    response.set_cookie(
        key=access_cookie_name(),
        value=access_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=int(ACCESS_TTL.total_seconds()),
        path="/",
    )
    response.set_cookie(
        key=refresh_cookie_name(),
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=int(REFRESH_TTL.total_seconds()),
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    secure = get_settings().esa_cookie_secure
    response.delete_cookie(
        key=access_cookie_name(), path="/", httponly=True, secure=secure, samesite="lax"
    )
    response.delete_cookie(
        key=refresh_cookie_name(), path="/", httponly=True, secure=secure, samesite="lax"
    )


def append_audit_log(
    db: Session,
    tenant_id: uuid.UUID,
    actor: str,
    action: str,
    target: str,
) -> None:
    set_tenant_context(db, tenant_id)
    last = db.scalars(
        select(AuditLog)
        .where(AuditLog.tenant_id == tenant_id)
        .order_by(desc(AuditLog.at), desc(AuditLog.id))
        .limit(1)
    ).first()
    prev_hash = last.hash if last else "0" * 64
    now = datetime.now(UTC)
    row_id = uuid.uuid4()
    canonical = json.dumps(
        {
            "id": str(row_id),
            "tenant_id": str(tenant_id),
            "actor": actor,
            "action": action,
            "target": target,
            "at": now.isoformat(),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(f"{prev_hash}{canonical}".encode()).hexdigest()
    db.add(
        AuditLog(
            id=row_id,
            tenant_id=tenant_id,
            actor=actor,
            action=action,
            target=target,
            at=now,
            prev_hash=prev_hash,
            hash=digest,
        )
    )


def get_current_user(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> CurrentUser:
    access_token = request.cookies.get(access_cookie_name())
    refresh_token = request.cookies.get(refresh_cookie_name())

    payload: dict[str, Any] | None = None
    rotated = False

    if access_token:
        try:
            payload = decode_token(access_token, "access")
        except HTTPException:
            payload = None

    if payload is None and refresh_token:
        payload = decode_token(refresh_token, "refresh")
        rotated = True

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    user_id = uuid.UUID(str(payload["sub"]))
    tenant_id = uuid.UUID(str(payload["tid"]))
    set_tenant_context(db, tenant_id)

    user = db.scalars(select(User).where(User.id == user_id)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if rotated:
        assert refresh_token is not None
        rhash = hash_token(refresh_token)
        sess = db.scalars(
            select(UserSession).where(UserSession.refresh_token_hash == rhash)
        ).first()
        if sess is not None and sess.revoked_at is not None:
            # Refresh token reuse detected: revoke all sessions for this user.
            now = datetime.now(UTC)
            db.execute(
                update(UserSession)
                .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            db.commit()
            clear_auth_cookies(response)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session revoked due to token reuse",
            )
        new_access = create_access_token(user.id, user.tenant_id, user.role)
        new_refresh = create_refresh_token(user.id, user.tenant_id, user.role)
        if sess is not None:
            sess.refresh_token_hash = hash_token(new_refresh)
            sess.last_used_at = datetime.now(UTC)
            db.commit()
        set_auth_cookies(response, new_access, new_refresh)

    return CurrentUser(
        id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        role=user.role,
    )


def require_role(*allowed_roles: str) -> Callable[[CurrentUser], CurrentUser]:
    def _checker(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return _checker


def get_dev_provider() -> DevPasswordProvider:
    return DevPasswordProvider()


def authenticate_dev_user(db: Session, email: str, password: str) -> User:
    provider = get_dev_provider()
    db.execute(text("SELECT set_config('app.login_email', :email, true)"), {"email": email})
    existing = db.scalars(select(User).where(User.email == email)).first()
    if (
        existing is None
        or not existing.password_hash
        or not provider.verify_password(existing.password_hash, password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    set_tenant_context(db, existing.tenant_id)
    return existing


def signup_dev_user(
    db: Session,
    email: str,
    password: str,
    tenant_name: str | None = None,
) -> User | None:
    validate_password_strength(password)
    provider = get_dev_provider()
    db.execute(text("SELECT set_config('app.login_email', :email, true)"), {"email": email})
    existing = db.scalars(select(User).where(User.email == email)).first()
    if existing is not None:
        return None

    tenant = Tenant(
        id=uuid.uuid4(),
        name=tenant_name.strip() if tenant_name and tenant_name.strip() else email.split("@")[-1],
    )
    db.add(tenant)
    db.flush()
    set_tenant_context(db, tenant.id)

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=email,
        password_hash=provider.hash_password(password),
        role="Owner",
    )
    db.add(user)
    db.flush()
    return user
