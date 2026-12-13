"""Sending emails.

ResendMailer sends through the Resend HTTP API (in production).
SmtpMailer sends through an SMTP server (Gmail with an App Password during development).
Tests use their own fake mailer: anything with a `send(email)` method works.
"""

import json
import smtplib
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from typing import Protocol

from app.config import Settings


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str


class Mailer(Protocol):
    def send(self, email: Email) -> None: ...


class SmtpMailer:
    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        sender: str,
        sender_name: str = "",
        timeout: float = 30,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.sender = sender
        self.sender_name = sender_name
        self.timeout = timeout

    def build_message(self, email: Email) -> EmailMessage:
        message = EmailMessage()
        message["From"] = formataddr((self.sender_name, self.sender)) if self.sender_name else self.sender
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.text)
        message.add_alternative(email.html, subtype="html")
        return message

    def send(self, email: Email) -> None:
        message = self.build_message(email)
        with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as smtp:
            smtp.starttls()
            smtp.login(self.username, self.password)
            smtp.send_message(message)


class ResendError(Exception):
    pass


class ResendMailer:
    API_URL = "https://api.resend.com/emails"

    def __init__(self, api_key: str, sender: str, sender_name: str = "", timeout: float = 30) -> None:
        self.api_key = api_key
        self.sender = sender
        self.sender_name = sender_name
        self.timeout = timeout

    def build_payload(self, email: Email) -> dict:
        return {
            "from": formataddr((self.sender_name, self.sender)) if self.sender_name else self.sender,
            "to": [email.to],
            "subject": email.subject,
            "text": email.text,
            "html": email.html,
        }

    def send(self, email: Email) -> None:
        request = urllib.request.Request(
            self.API_URL,
            data=json.dumps(self.build_payload(email)).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                # The default Python user agent is sometimes blocked
                "User-Agent": "BirthdayAlert/1.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                response.read()
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            raise ResendError(f"Resend returned {error.code}: {body}") from None


def mailer_from_settings(settings: Settings) -> Mailer | None:
    """The mailer to use: Resend when its key is set, otherwise SMTP.

    None when neither is configured.
    """
    if settings.resend_api_key:
        if not settings.mail_from:
            raise ValueError("MAIL_FROM is required when sending through Resend")
        return ResendMailer(
            api_key=settings.resend_api_key,
            sender=settings.mail_from,
            sender_name=settings.mail_from_name,
        )
    if not (settings.mail_username and settings.mail_password):
        return None
    return SmtpMailer(
        host=settings.mail_server,
        port=settings.mail_port,
        username=settings.mail_username,
        password=settings.mail_password,
        sender=settings.mail_from or settings.mail_username,
        sender_name=settings.mail_from_name,
    )
