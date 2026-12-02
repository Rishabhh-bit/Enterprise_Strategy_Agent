from unittest.mock import MagicMock, patch

from esa.email import (
    EmailMessage,
    ResendEmailProvider,
    get_email_provider,
    render_invite_email,
    render_receipt_email,
    render_reset_email,
    render_verify_email,
    render_watch_alert_email,
)


def test_all_five_email_templates_render_and_send() -> None:
    provider = get_email_provider()
    templates = [
        render_verify_email("https://esa.example/verify?token=abc"),
        render_reset_email("https://esa.example/reset?token=xyz"),
        render_invite_email("Acme Corp", "owner@acme.test", "https://esa.example/invite?t=1"),
        render_watch_alert_email("Churn spike", "Q3 churn rose to 4.2%", "https://esa.example/w/1"),
        render_receipt_email("Pro", "$49.00", "https://esa.example/inv/1"),
    ]
    for subject, text, html_body in templates:
        assert subject
        assert text
        assert "<html" in html_body.lower()
        provider.send(EmailMessage(to="user@acme.test", subject=subject, text=text, html=html_body))

    sent = getattr(provider, "sent", [])
    assert len(sent) >= 5


def test_resend_provider_posts_expected_payload() -> None:
    mock_resp = MagicMock()
    with patch("esa.email.httpx.post", return_value=mock_resp) as post_mock:
        p = ResendEmailProvider(api_key="re_test_key", sender="noreply@esa.example")
        p.send(
            EmailMessage(
                to="alice@acme.test",
                subject="Verify",
                text="Verify link",
                html="<p>Verify</p>",
            )
        )
    post_mock.assert_called_once()
    _, kwargs = post_mock.call_args
    assert kwargs["headers"]["Authorization"] == "Bearer re_test_key"
    assert kwargs["json"]["to"] == ["alice@acme.test"]
    mock_resp.raise_for_status.assert_called_once()
