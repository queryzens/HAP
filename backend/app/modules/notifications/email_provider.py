"""Pluggable email provider abstraction (Console for dev/tests, SMTP for production)."""

from __future__ import annotations

import logging
import smtplib
import uuid
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmailProvider(Protocol):
    """Protocol for sending outbound emails."""

    def send(self, *, to_email: str, subject: str, body: str) -> str:
        """Send an email and return a provider message ID."""


class ConsoleEmailProvider:
    """Development/test email provider that logs outbound emails without network calls."""

    def send(self, *, to_email: str, subject: str, body: str) -> str:
        msg_id = f"console-{uuid.uuid4()}"
        logger.info(
            "ConsoleEmailProvider send to=%s subject=%r msg_id=%s",
            to_email,
            subject,
            msg_id,
        )
        return msg_id


class SMTPEmailProvider:
    """Standard SMTP email provider."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send(self, *, to_email: str, subject: str, body: str) -> str:
        msg = EmailMessage()
        msg["From"] = self._settings.smtp_from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)
        msg_id = f"smtp-{uuid.uuid4()}"
        msg["Message-ID"] = f"<{msg_id}@hap.local>"

        with smtplib.SMTP(self._settings.smtp_host or "localhost", self._settings.smtp_port) as s:
            if self._settings.smtp_use_tls:
                s.starttls()
            if self._settings.smtp_user and self._settings.smtp_password:
                s.login(self._settings.smtp_user, self._settings.smtp_password)
            s.send_message(msg)
        return msg_id


def get_email_provider() -> EmailProvider:
    """Return SMTP provider when configured, otherwise Console provider."""
    settings = get_settings()
    if settings.smtp_host:
        return SMTPEmailProvider(settings)
    return ConsoleEmailProvider()
