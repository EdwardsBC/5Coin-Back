from __future__ import annotations

import smtplib
from email.message import EmailMessage

from app.config import settings


def send_smtp_email(to: str, subject: str, body: str, *, html_body: str | None = None) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_email
    msg["To"] = to
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP(settings.smtp_server, settings.smtp_port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_email, settings.smtp_password)
        smtp.send_message(msg)
