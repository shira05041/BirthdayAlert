"""Application settings, read from environment variables or a .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./birthday_alert.db"
    secret_key: str = "dev-secret-change-me"

    mail_server: str = "smtp.gmail.com"
    mail_port: int = 587
    mail_username: str = ""
    mail_password: str = ""
    mail_from: str = ""

    default_timezone: str = "Asia/Jerusalem"
    default_send_hour: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
