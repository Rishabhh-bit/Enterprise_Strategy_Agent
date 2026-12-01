import uuid
from datetime import timedelta
from typing import Annotated

from esa.auth import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    CurrentUser,
    DevPasswordProvider,
    create_access_token,
    require_role,
)
from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Tenant, User
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text

_require_admin = require_role("Owner", "Admin")


@app.get("/_test/admin-only")
def _admin_only(user: Annotated[CurrentUser, Depends(_require_admin)]) -> dict[str, str]:
    return {"role": user.role}


def test_login_signup_and_failure() -> None:
    email = f"owner-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")

    # Login on unknown email returns 401 generic error and creates nothing
    unknown_email = f"unknown-{uuid.uuid4()}@acme.test"
    unknown_resp = client.post(
        "/auth/login", json={"email": unknown_email, "password": "correct-password"}
    )
    assert unknown_resp.status_code == 401
    assert unknown_resp.json()["detail"] == "Invalid email or password"
    with SessionLocal() as db:
        db.execute(text("SELECT set_config('app.login_email', :e, true)"), {"e": unknown_email})
        cnt = db.execute(
            text("SELECT count(*) FROM users WHERE email = :e"), {"e": unknown_email}
        ).scalar()
        assert cnt == 0

    # Signup creates tenant + Owner
    resp = client.post("/auth/signup", json={"email": email, "password": "correct-password"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == email
    assert data["role"] == "Owner"
    tenant_id = uuid.UUID(data["tenant_id"])

    try:
        # Cookie flags check
        set_cookies = resp.headers.get_list("set-cookie")
        assert any(
            ACCESS_COOKIE in c and "HttpOnly" in c and "Secure" in c and "SameSite=lax" in c
            for c in set_cookies
        )
        assert any(
            REFRESH_COOKIE in c and "HttpOnly" in c and "Secure" in c and "SameSite=lax" in c
            for c in set_cookies
        )

        # /me works with cookies
        me_resp = client.get("/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["email"] == email

        # Wrong password fails with 401
        bad_resp = client.post("/auth/login", json={"email": email, "password": "wrong-password"})
        assert bad_resp.status_code == 401

        # Logout clears session
        out_resp = client.post("/auth/logout")
        assert out_resp.status_code == 200
        assert client.get("/me").status_code == 401
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()


def test_role_denial_and_token_expiry() -> None:
    tenant_id = uuid.uuid4()
    viewer_id = uuid.uuid4()
    email = f"viewer-{uuid.uuid4()}@acme.test"
    ph = DevPasswordProvider()

    with SessionLocal() as db:
        db.add(Tenant(id=tenant_id, name="Acme"))
        db.flush()
        set_tenant_context(db, tenant_id)
        db.add(
            User(
                id=viewer_id,
                tenant_id=tenant_id,
                email=email,
                password_hash=ph.hash_password("pw123456"),
                role="Viewer",
            )
        )
        db.commit()

    try:
        client = TestClient(app, base_url="https://testserver")
        login_resp = client.post("/auth/login", json={"email": email, "password": "pw123456"})
        assert login_resp.status_code == 200
        assert login_resp.json()["role"] == "Viewer"

        # Viewer is denied (403) on Owner/Admin route
        denied = client.get("/_test/admin-only")
        assert denied.status_code == 403

        # Expired access token with no refresh token -> 401
        expired_access = create_access_token(
            viewer_id, tenant_id, "Viewer", expires_delta=timedelta(seconds=-5)
        )
        c2 = TestClient(app, base_url="https://testserver")
        c2.cookies.set(ACCESS_COOKIE, expired_access)
        assert c2.get("/me").status_code == 401

        # Expired access token WITH valid refresh token -> rotates and succeeds
        client.cookies.set(ACCESS_COOKIE, expired_access)
        refreshed = client.get("/me")
        assert refreshed.status_code == 200
        assert refreshed.json()["email"] == email
        assert any(ACCESS_COOKIE in c for c in refreshed.headers.get_list("set-cookie"))
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
