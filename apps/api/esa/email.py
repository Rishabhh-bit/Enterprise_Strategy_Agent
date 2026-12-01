from __future__ import annotations

import html
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage as StdEmailMessage
from typing import Protocol

import boto3
import httpx

from esa.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str


class EmailProvider(Protocol):
    def send(self, msg: EmailMessage) -> None: ...


class ConsoleEmailProvider:
    """Dev-only email logger when no external email provider key is configured."""

    def send(self, msg: EmailMessage) -> None:
        logger.info("DEV EMAIL to=%s subject=%s\n%s", msg.to, msg.subject, msg.text)


class ResendEmailProvider:
    def __init__(self, api_key: str, sender: str) -> None:
        self._api_key = api_key
        self._sender = sender

    def send(self, msg: EmailMessage) -> None:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "from": self._sender,
                "to": [msg.to],
                "subject": msg.subject,
                "text": msg.text,
                "html": msg.html,
            },
            timeout=10.0,
        )
        resp.raise_for_status()


class SMTPEmailProvider:
    def __init__(self, host: str, port: int, user: str, password: str, sender: str) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._sender = sender

    def send(self, msg: EmailMessage) -> None:
        mime = StdEmailMessage()
        mime["Subject"] = msg.subject
        mime["From"] = self._sender
        mime["To"] = msg.to
        mime.set_content(msg.text)
        mime.add_alternative(msg.html, subtype="html")
        with smtplib.SMTP(self._host, self._port, timeout=10) as smtp:
            smtp.starttls()
            if self._user:
                smtp.login(self._user, self._password)
            smtp.send_message(mime)


class SESEmailProvider:
    def __init__(self, sender: str, region: str = "us-east-1") -> None:
        self._sender = sender
        self._region = region

    def send(self, msg: EmailMessage) -> None:
        client = boto3.client("ses", region_name=self._region)
        client.send_email(
            Source=self._sender,
            Destination={"ToAddresses": [msg.to]},
            Message={
                "Subject": {"Data": msg.subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": msg.text, "Charset": "UTF-8"},
                    "Html": {"Data": msg.html, "Charset": "UTF-8"},
                },
            },
        )


_test_email_provider: EmailProvider | None = None


def set_test_email_provider(provider: EmailProvider | None) -> None:
    global _test_email_provider
    _test_email_provider = provider


def get_email_provider() -> EmailProvider:
    settings = get_settings()
    if settings.esa_env == "test" and _test_email_provider is not None:
        return _test_email_provider
    if settings.esa_email_provider == "resend" and settings.esa_resend_api_key:
        return ResendEmailProvider(settings.esa_resend_api_key, settings.esa_email_from)
    if settings.esa_email_provider == "smtp" and settings.esa_smtp_host:
        return SMTPEmailProvider(
            settings.esa_smtp_host,
            settings.esa_smtp_port,
            settings.esa_smtp_user,
            settings.esa_smtp_password,
            settings.esa_email_from,
        )
    if settings.esa_email_provider == "ses":
        return SESEmailProvider(settings.esa_email_from)
    if settings.esa_env == "prod":
        raise RuntimeError(
            "ESA_ENV=prod requires a configured email provider (resend, smtp, or ses)."
        )
    return ConsoleEmailProvider()


def _wrap_html(title: str, body_html: str) -> str:
    return (
        "<!doctype html><html><body style='font-family:sans-serif;color:#111;max-width:560px;'>"
        f"<h2 style='font-size:18px;'>{html.escape(title)}</h2>"
        f"{body_html}"
        "<p style='color:#666;font-size:12px;margin-top:24px;'>ESA — Enterprise Strategy Agent</p>"
        "</body></html>"
    )


def render_verify_email(verify_url: str) -> tuple[str, str, str]:
    subject = "Verify your ESA email address"
    text = f"Verify your email address by opening:\n{verify_url}\n\nThis link expires in 24 hours."
    escaped = html.escape(verify_url)
    body = (
        "<p>Verify your email address to run analyses in your workspace.</p>"
        f"<p><a href='{escaped}'>Verify email address</a></p>"
    )
    return subject, text, _wrap_html(subject, body)


def render_reset_email(reset_url: str) -> tuple[str, str, str]:
    subject = "Reset your ESA password"
    text = f"Reset your password using this single-use link (expires in 30 minutes):\n{reset_url}"
    escaped = html.escape(reset_url)
    body = (
        "<p>Use this single-use link to reset your password (valid for 30 minutes):</p>"
        f"<p><a href='{escaped}'>Reset password</a></p>"
    )
    return subject, text, _wrap_html(subject, body)


def render_invite_email(
    workspace_name: str, inviter_email: str, invite_url: str
) -> tuple[str, str, str]:
    subject = f"You are invited to {workspace_name} on ESA"
    text = (
        f"{inviter_email} invited you to join {workspace_name} on ESA.\n"
        f"Accept your invitation:\n{invite_url}"
    )
    body = (
        f"<p>{html.escape(inviter_email)} invited you to join "
        f"<strong>{html.escape(workspace_name)}</strong> on ESA.</p>"
        f"<p><a href='{html.escape(invite_url)}'>Accept invitation</a></p>"
    )
    return subject, text, _wrap_html(subject, body)


def render_watch_alert_email(
    watch_name: str, summary: str, app_url: str
) -> tuple[str, str, str]:
    subject = f"Watch triggered: {watch_name}"
    text = f"Watch '{watch_name}' triggered.\n\n{summary}\n\nOpen workspace: {app_url}"
    body = (
        f"<p>Watch <strong>{html.escape(watch_name)}</strong> triggered.</p>"
        f"<p>{html.escape(summary)}</p>"
        f"<p><a href='{html.escape(app_url)}'>Open in ESA</a></p>"
    )
    return subject, text, _wrap_html(subject, body)


def render_receipt_email(
    plan_name: str, amount_usd: str, invoice_url: str
) -> tuple[str, str, str]:
    subject = f"ESA payment receipt ({plan_name})"
    text = (
        f"Thank you for your payment of {amount_usd} for the {plan_name} plan.\n"
        f"Invoice: {invoice_url}"
    )
    body = (
        f"<p>Payment received: <strong>{html.escape(amount_usd)}</strong> "
        f"for the <strong>{html.escape(plan_name)}</strong> plan.</p>"
        f"<p><a href='{html.escape(invoice_url)}'>View invoice</a></p>"
    )
    return subject, text, _wrap_html(subject, body)
