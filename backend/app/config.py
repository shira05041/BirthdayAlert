"""Application settings, read from environment variables or a .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./birthday_alert.db"
    # At least 32 characters. Development only - set a real random value in production.
    secret_key: str = "dev-only-secret-key-change-me-in-production"

    # Login token: lifetime, and whether the cookie is sent over HTTPS only
    access_token_expire_minutes: int = 60 * 24 * 7
    cookie_secure: bool = False

    # Production: send through Resend when this key is set (MAIL_FROM is then required)
    resend_api_key: str = ""

    # Development: send through SMTP (Gmail with an App Password)
    mail_server: str = "smtp.gmail.com"
    mail_port: int = 587
    mail_username: str = ""
    mail_password: str = ""
    mail_from: str = ""
    mail_from_name: str = "BirthdayAlert"

    default_timezone: str = "Asia/Jerusalem"
    default_send_hour: int = 8

    # The built frontend, served by app.site (production only)
    frontend_dir: str = "../frontend/dist"


@lru_cache
def get_settings() -> Settings:
    return Settings()
