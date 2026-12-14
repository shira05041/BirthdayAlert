"""Application settings, read from environment variables or a .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET_KEY = "dev-only-secret-key-change-me-in-production"


class Settings(BaseSettings):
    # env_ignore_empty: an empty variable keeps the default (GitHub Actions passes
    # a secret that is not set as an empty string)
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    # production: turns off the API docs and refuses to start with a weak SECRET_KEY
    environment: Literal["development", "production"] = "development"

    database_url: str = "sqlite:///./birthday_alert.db"
    # At least 32 characters. Development only - set a real random value in production.
    secret_key: str = DEV_SECRET_KEY

    # Login token: lifetime, and whether the cookie is sent over HTTPS only
    access_token_expire_minutes: int = 60 * 24 * 7
    cookie_secure: bool = False

    # Send through Resend when this key is set (MAIL_FROM is then required)
    resend_api_key: str = ""

    # Otherwise send through SMTP: Gmail with an App Password in development,
    # Brevo in production (MAIL_FROM must be a sender verified in Brevo)
    mail_server: str = "smtp.gmail.com"
    mail_port: int = 587
    mail_username: str = ""
    mail_password: str = ""
    mail_from: str = ""
    mail_from_name: str = "BirthdayAlert"

    # The site's address, for links in emails (verify the email, reset the password).
    # On Render it comes from RENDER_EXTERNAL_URL, which Render sets by itself.
    app_url: str = Field(
        default="http://localhost:5173", validation_alias=AliasChoices("APP_URL", "RENDER_EXTERNAL_URL")
    )

    # Admins, by email, separated by commas. An admin must also have verified the email.
    admin_emails: str = ""

    default_timezone: str = "Asia/Jerusalem"
    default_send_hour: int = 8

    # The built frontend, served by app.site (production only)
    frontend_dir: str = "../frontend/dist"

    @property
    def admin_email_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.admin_emails.split(",") if e.strip())

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _check_production_secret(self) -> "Settings":
        if self.is_production and (self.secret_key == DEV_SECRET_KEY or len(self.secret_key) < 32):
            raise ValueError("In production SECRET_KEY must be a random string of at least 32 characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
