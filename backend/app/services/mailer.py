"""Outgoing email.

With ``SMTP_HOST`` set, mail goes out over SMTP (STARTTLS by default), which works
with any provider: Gmail app passwords, Brevo, Mailgun, Amazon SES and so on.

Without it (local development), the message is written to the server log so the
developer can copy the link. That fallback is refused in production, because a
real user would wait for an email that never comes.
"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.logging import log_event

log = logging.getLogger("sentinel.mail")

# Tests read sent mail from here instead of talking to an SMTP server.
outbox: list[EmailMessage] = []


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    if s.environment == "test":
        outbox.append(msg)
        return
    if not s.smtp_host:
        if s.environment == "production":
            log_event(log, "mail_not_configured", subject=subject)
            return
        # Development only: show the email in the log so the link can be used.
        log.warning("EMAIL (SMTP not configured, development only)\nTo: %s\nSubject: %s\n\n%s", to, subject, body)
        return
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password or "")
            smtp.send_message(msg)
        log_event(log, "mail_sent", subject=subject)
    except (smtplib.SMTPException, OSError) as exc:
        # Never surface mail failures to the caller (it would reveal which emails exist).
        log_event(log, "mail_failed", subject=subject, error=type(exc).__name__)
