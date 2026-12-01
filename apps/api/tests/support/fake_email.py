from urllib.parse import parse_qs, urlparse

from esa.email import EmailMessage, get_email_provider
from fastapi.testclient import TestClient


class FakeEmailProvider:
    """In-memory email capture for pytest runs."""

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    def send(self, msg: EmailMessage) -> None:
        self.sent.append(msg)


def verify_last_signup_email(client: TestClient) -> None:
    """Verify the most recently sent verification email via POST /auth/verify-email."""
    provider = get_email_provider()
    sent = getattr(provider, "sent", [])
    assert sent, "Expected a verification email"
    for line in sent[-1].text.splitlines():
        if "token=" in line:
            token = parse_qs(urlparse(line.strip()).query)["token"][0]
            resp = client.post("/auth/verify-email", json={"token": token})
            assert resp.status_code == 200, resp.text
            return
    raise AssertionError("No verification token found in last email")
