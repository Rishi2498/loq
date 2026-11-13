"""Email sending utilities for password reset and email verification.

SMTP configuration comes from environment variables via
``config.settings``. When SMTP is not configured, emails are logged
instead of sent (development-friendly mode). Credentials are never
hardcoded and are never logged.
"""

from __future__ import annotations

import logging
import os
from email.message import EmailMessage
from typing import Optional

from config.settings import settings

logger = logging.getLogger("LoqAI.Auth.Email")


def _smtp_configured() -> bool:
    """Return ``True`` when SMTP host and credentials are configured."""
    return bool(
        settings.SMTP_HOST
        and settings.SMTP_USER
        and settings.SMTP_PASSWORD
    )


def send_email(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
) -> bool:
    """Send an email to ``to_email``.

    Returns ``True`` when the email was sent (or logged in dev mode).
    Returns ``False`` on failure.

    When SMTP is not configured, the email contents are logged at INFO
    level instead of being sent, so local development works without an
    SMTP server. The body is logged but the subject and recipient are
    not treated as secrets.
    """
    message = EmailMessage()
    message["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    message["To"] = to_email
    message["Subject"] = subject

    message.set_content(body_text)
    if body_html:
        message.add_alternative(body_html, subtype="html")

    if not _smtp_configured():
        # Development-friendly mode: log instead of sending.
        logger.info(
            "SMTP not configured — email would be sent to %s with subject "
            "%r. Body: %s",
            to_email,
            subject,
            body_text,
        )
        return True

    try:
        import smtplib

        context = None
        if settings.SMTP_USE_TLS:
            import ssl

            context = ssl.create_default_context()

        with smtplib.SMTP(
            settings.SMTP_HOST, settings.SMTP_PORT, timeout=10
        ) as server:
            if settings.SMTP_USE_TLS and context:
                server.starttls(context=context)
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(message)
        logger.info("Email sent to %s with subject %r", to_email, subject)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to send email to %s: %s", to_email, exc)
        return False


def build_verification_email(
    to_email: str,
    username: str,
    verification_url: str,
) -> tuple[str, str, str]:
    """Build email verification email content.

    Returns ``(subject, body_text, body_html)``.
    """
    subject = "Verify your LOQ account"
    body_text = (
        f"Hi {username},\n\n"
        f"Please verify your email address by clicking the link below:\n\n"
        f"{verification_url}\n\n"
        f"This link expires in {settings.EMAIL_VERIFICATION_EXPIRY_MINUTES} minutes.\n\n"
        f"If you didn't create an account, you can ignore this email.\n"
    )
    body_html = (
        f"<p>Hi {username},</p>"
        f"<p>Please verify your email address by clicking the button below:</p>"
        f"<p><a href=\"{verification_url}\" "
        f"style=\"background:#0066cc;color:#ffffff;padding:10px 20px;"
        f"text-decoration:none;border-radius:4px;\">Verify email</a></p>"
        f"<p>This link expires in {settings.EMAIL_VERIFICATION_EXPIRY_MINUTES} minutes.</p>"
        f"<p>If you didn't create an account, you can ignore this email.</p>"
    )
    return subject, body_text, body_html


def build_password_reset_email(
    to_email: str,
    username: str,
    reset_url: str,
) -> tuple[str, str, str]:
    """Build password reset email content.

    Returns ``(subject, body_text, body_html)``.
    """
    subject = "Reset your LOQ password"
    body_text = (
        f"Hi {username},\n\n"
        f"You requested a password reset. Click the link below to set a "
        f"new password:\n\n"
        f"{reset_url}\n\n"
        f"This link expires in {settings.PASSWORD_RESET_EXPIRY_MINUTES} minutes.\n\n"
        f"If you didn't request this reset, you can ignore this email.\n"
    )
    body_html = (
        f"<p>Hi {username},</p>"
        f"<p>You requested a password reset. Click the button below to set "
        f"a new password:</p>"
        f"<p><a href=\"{reset_url}\" "
        f"style=\"background:#0066cc;color:#ffffff;padding:10px 20px;"
        f"text-decoration:none;border-radius:4px;\">Reset password</a></p>"
        f"<p>This link expires in {settings.PASSWORD_RESET_EXPIRY_MINUTES} minutes.</p>"
        f"<p>If you didn't request this reset, you can ignore this email.</p>"
    )
    return subject, body_text, body_html
