import uuid
from unittest.mock import MagicMock, patch

import pytest
from esa.auth import access_cookie_name, refresh_cookie_name
from esa.config import get_settings
from esa.main import app
from esa.security import clear_memory_rate_limits
from fastapi.testclient import TestClient


def test_p45_login_and_reset_throttling() -> None:
    clear_memory_rate_limits()
    email = f"p45-{uuid.uuid4().hex[:8]}@acme.test"
    ip = f"192.0.2.{uuid.uuid4().int % 200 + 1}"
    with TestClient(app, base_url="https://testserver") as client:
        for i in range(5):
            r = client.post(
                "/auth/login",
                json={"email": email, "password": "WrongPassword99!"},
                headers={"X-Forwarded-For": ip},
            )
            assert r.status_code == 401, f"attempt {i} got {r.status_code}"

        r6 = client.post(
            "/auth/login",
            json={"email": email, "password": "WrongPassword99!"},
            headers={"X-Forwarded-For": ip},
        )
        assert r6.status_code == 429
        assert "retry-after" in {k.lower(): v for k, v in r6.headers.items()}

        # Reset throttling per email
        email2 = f"p45-reset-{uuid.uuid4().hex[:8]}@acme.test"
        for i in range(5):
            rr = client.post(
                "/auth/forgot-password",
                json={"email": email2},
                headers={"X-Forwarded-For": f"198.51.100.{i + 1}"},
            )
            assert rr.status_code == 200
        rr6 = client.post(
            "/auth/forgot-password",
            json={"email": email2},
            headers={"X-Forwarded-For": "198.51.100.99"},
        )
        assert rr6.status_code == 429


def test_p45_turnstile_verification(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ESA_TURNSTILE_SECRET", "turnstile-test-secret")
    get_settings.cache_clear()
    try:
        email = f"p45-ts-{uuid.uuid4().hex[:8]}@acme.test"
        with TestClient(app, base_url="https://testserver") as client:
            r_missing = client.post(
                "/auth/signup",
                json={"email": email, "password": "VeryStrongPassword99!"},
            )
            assert r_missing.status_code == 400
            assert "captcha" in r_missing.json()["detail"].lower()

            ok_resp = MagicMock()
            ok_resp.json.return_value = {"success": True}
            with patch("esa.security.httpx.post", return_value=ok_resp):
                r_ok = client.post(
                    "/auth/signup",
                    json={
                        "email": email,
                        "password": "VeryStrongPassword99!",
                        "turnstile_token": "valid-tok",
                    },
                )
                assert r_ok.status_code == 200
    finally:
        monkeypatch.delenv("ESA_TURNSTILE_SECRET", raising=False)
        get_settings.cache_clear()


def test_p46_csrf_origin_check_and_host_cookie_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with TestClient(app, base_url="https://testserver") as client:
        r_bad = client.post(
            "/threads",
            json={"title": "CSRF attempt"},
            headers={"Origin": "https://evil.example"},
        )
        assert r_bad.status_code == 403
        assert "csrf" in r_bad.json()["detail"].lower()

        # Allowed origin passes CSRF middleware (reaches 401 auth check)
        r_ok = client.post(
            "/threads",
            json={"title": "Legit origin"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert r_ok.status_code == 401

    monkeypatch.setenv("ESA_ENV", "prod")
    monkeypatch.setenv("ESA_JWT_SECRET", "prod-secret-at-least-32-bytes-long-key!")
    monkeypatch.setenv("S3_ACCESS_KEY", "prod-access")
    monkeypatch.setenv("S3_SECRET_KEY", "prod-secret")
    monkeypatch.setenv("ESA_LLM_API_KEY", "prod-llm-key")
    monkeypatch.setenv("ESA_COOKIE_SECURE", "true")
    monkeypatch.setenv("ESA_CORS_ORIGINS", "https://app.esa.example")
    get_settings.cache_clear()
    try:
        assert access_cookie_name() == "__Host-esa_access"
        assert refresh_cookie_name() == "__Host-esa_refresh"
    finally:
        get_settings.cache_clear()
