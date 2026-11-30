import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CheckoutSession:
    session_id: str
    url: str


class BillingProvider(Protocol):
    name: str

    def create_checkout(
        self, tenant_id: uuid.UUID, plan: str, return_url: str
    ) -> CheckoutSession: ...
    def handle_webhook(self, payload: bytes, signature: str) -> tuple[uuid.UUID, str] | None: ...


class StubBillingProvider:
    name = "stub"

    def create_checkout(
        self, tenant_id: uuid.UUID, plan: str, return_url: str
    ) -> CheckoutSession:
        sid = f"stub_cs_{tenant_id}_{plan}"
        return CheckoutSession(session_id=sid, url=f"{return_url}?checkout={sid}")

    def handle_webhook(self, payload: bytes, signature: str) -> tuple[uuid.UUID, str] | None:
        return None


class StripeBillingProvider:
    """Stripe billing adapter; requires STRIPE_API_KEY and STRIPE_WEBHOOK_SECRET."""

    name = "stripe"

    def __init__(self, api_key: str, webhook_secret: str) -> None:
        self._api_key = api_key
        self._webhook_secret = webhook_secret

    def create_checkout(
        self, tenant_id: uuid.UUID, plan: str, return_url: str
    ) -> CheckoutSession:
        raise NotImplementedError("Configure STRIPE_API_KEY and stripe SDK for live billing")

    def handle_webhook(self, payload: bytes, signature: str) -> tuple[uuid.UUID, str] | None:
        raise NotImplementedError("Configure STRIPE_WEBHOOK_SECRET for live billing")
