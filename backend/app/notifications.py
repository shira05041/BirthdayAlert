"""Sending account emails (verification, password reset) after the response is sent."""

import logging

from fastapi import BackgroundTasks

from app.config import get_settings
from app.mailer import Email, Mailer, mailer_from_settings

logger = logging.getLogger(__name__)


def get_mailer() -> Mailer | None:
    """FastAPI dependency: the configured mailer. Tests replace it with a fake one."""
    return mailer_from_settings(get_settings())


def _deliver(mailer: Mailer | None, email: Email) -> None:
    if mailer is None:
        # Development without mail settings: the link is in the server log
        logger.warning("No mailer configured. Email not sent:\n%s", email.text)
        return
    try:
        mailer.send(email)
    except Exception:
        # Do not log the address or the link
        logger.exception("Sending an account email failed")


def send_later(background: BackgroundTasks, mailer: Mailer | None, email: Email) -> None:
    """Send after the response, so a slow mail server does not slow down the request."""
    background.add_task(_deliver, mailer, email)
