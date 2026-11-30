import uuid

from esa.billing import StubBillingProvider


def test_stub_billing_provider() -> None:
    provider = StubBillingProvider()
    tid = uuid.uuid4()
    session = provider.create_checkout(tid, "pro", "http://localhost:5173/settings")
    assert session.session_id.startswith("stub_cs_")
    assert "pro" in session.url
    assert provider.handle_webhook(b"{}", "sig") is None
