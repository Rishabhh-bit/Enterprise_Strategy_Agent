import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from esa.db import SessionLocal, set_tenant_context
from esa.email import get_email_provider
from esa.main import app
from esa.models import AuthToken, User
from fastapi.testclient import TestClient
from sqlalchemy import select


def _extract_last_token() -> str:
    provider = get_email_provider()
    sent = getattr(provider, "sent", [])
    assert sent, "Expected at least one sent email"
    last_text = sent[-1].text
    for line in last_text.splitlines():
        if "token=" in line:
            parsed = urlparse(line.strip())
            return parse_qs(parsed.query)["token"][0]
    raise AssertionError(f"No token= found in email: {last_text}")


def test_p42_signup_rules_and_email_verification_gate() -> None:
    email = f"p42-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        # Short password rejected
        r_short = client.post("/auth/signup", json={"email": email, "password": "short"})
        assert r_short.status_code == 400

        # Common password rejected
        r_common = client.post("/auth/signup", json={"email": email, "password": "password123"})
        assert r_common.status_code == 400

        # Valid signup sends verification email and returns generic inbox message
        r_ok = client.post(
            "/auth/signup",
            json={"email": email, "password": "VeryStrongPassword99!"},
        )
        assert r_ok.status_code == 200
        assert "check your inbox" in r_ok.json()["message"].lower()
        assert r_ok.json()["email_verified"] is False
        token1 = _extract_last_token()

        # Duplicate signup returns same generic message without enumeration
        with TestClient(app, base_url="https://testserver") as anon:
            r_dup = anon.post(
                "/auth/signup",
                json={"email": email, "password": "VeryStrongPassword99!"},
            )
            assert r_dup.status_code == 200
            assert "check your inbox" in r_dup.json()["message"].lower()
            assert r_dup.json()["id"] is None

        # Browsing allowed before verification
        assert client.get("/threads").status_code == 200
        t_resp = client.post("/threads", json={"title": "Unverified"})
        assert t_resp.status_code == 201
        tid = t_resp.json()["id"]

        # Running analyses blocked until verified
        m_blocked = client.post(f"/threads/{tid}/messages", json={"text": "hello"})
        assert m_blocked.status_code == 403
        assert "verify your email" in m_blocked.json()["detail"].lower()

        # Resend + verify
        r_resend = client.post("/auth/resend-verification")
        assert r_resend.status_code == 200
        token2 = _extract_last_token()
        assert token2 != token1

        v_resp = client.post("/auth/verify-email", json={"token": token2})
        assert v_resp.status_code == 200

        # Now analysis is allowed
        m_ok = client.post(f"/threads/{tid}/messages", json={"text": "hello"})
        assert m_ok.status_code == 200

        # Bad credentials generic message
        bad1 = client.post("/auth/login", json={"email": email, "password": "WrongPassword99!"})
        bad2 = client.post(
            "/auth/login",
            json={"email": "nonexistent@acme.test", "password": "WrongPassword99!"},
        )
        assert bad1.status_code == 401
        assert bad2.status_code == 401
        assert bad1.json()["detail"] == bad2.json()["detail"]


def test_p43_password_reset_single_use_and_expiry() -> None:
    email = f"p43-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        client.post("/auth/signup", json={"email": email, "password": "InitialStrongPassword99!"})
        # Generic 200 for unknown email too
        f_unk = client.post("/auth/forgot-password", json={"email": "nobody@acme.test"})
        assert f_unk.status_code == 200

        f_ok = client.post("/auth/forgot-password", json={"email": email})
        assert f_ok.status_code == 200
        assert f_ok.json()["message"] == f_unk.json()["message"]
        reset_tok = _extract_last_token()

        # Reset password succeeds
        r_reset = client.post(
            "/auth/reset-password",
            json={"token": reset_tok, "new_password": "BrandNewStrongPassword99!"},
        )
        assert r_reset.status_code == 200

        # Single-use: second attempt fails
        r_reuse = client.post(
            "/auth/reset-password",
            json={"token": reset_tok, "new_password": "AnotherStrongPassword99!"},
        )
        assert r_reuse.status_code == 400

        # Login with new password succeeds
        r_login = client.post(
            "/auth/login",
            json={"email": email, "password": "BrandNewStrongPassword99!"},
        )
        assert r_login.status_code == 200

        # Expired token rejected
        client.post("/auth/forgot-password", json={"email": email})
        exp_tok = _extract_last_token()
        with SessionLocal() as db:
            from esa.auth import hash_token

            th = hash_token(exp_tok)
            db.execute(
                select(User)  # noop to keep import clean
            )
            tenant_id = uuid.UUID(r_login.json()["tenant_id"])
            set_tenant_context(db, tenant_id)
            row = db.scalars(select(AuthToken).where(AuthToken.token_hash == th)).first()
            assert row is not None
            row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
            db.commit()

        r_exp = client.post(
            "/auth/reset-password",
            json={"token": exp_tok, "new_password": "ExpiredTestPassword99!"},
        )
        assert r_exp.status_code == 400


def test_p44_sessions_rotation_reuse_and_logout_all() -> None:
    email = f"p44-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        client.post("/auth/signup", json={"email": email, "password": "SessionStrongPassword99!"})
        sessions = client.get("/auth/sessions")
        assert sessions.status_code == 200
        assert len(sessions.json()) == 1

        # Capture old refresh cookie, then logout-all
        old_refresh = client.cookies.get("esa_refresh")
        assert old_refresh
        out_all = client.post("/auth/logout-all")
        assert out_all.status_code == 200

        # Attempting to reuse revoked refresh cookie triggers reuse rejection
        with TestClient(app, base_url="https://testserver") as replay:
            replay.cookies.set("esa_refresh", old_refresh)
            me_resp = replay.get("/me")
            assert me_resp.status_code == 401
