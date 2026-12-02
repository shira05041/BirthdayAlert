"""Request and response schemas for the API."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

MAX_REMINDER_DAYS_BEFORE = 365
MAX_REMINDER_RULES = 10


def _normalize_email(value: str) -> str:
    return value.strip().lower()


def _clean_reminder_days(days: list[int]) -> list[int]:
    for day in days:
        if not 0 <= day <= MAX_REMINDER_DAYS_BEFORE:
            raise ValueError(f"reminder days must be between 0 and {MAX_REMINDER_DAYS_BEFORE}")
    return sorted(set(days))


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=100)

    _email = field_validator("email")(_normalize_email)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)

    _email = field_validator("email")(_normalize_email)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    send_hour: int
    timezone: str
    default_reminder_days: list[int]


class UserSettingsUpdate(BaseModel):
    """Partial update: only the fields that were sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    send_hour: int | None = Field(default=None, ge=0, le=23)
    timezone: str | None = None
    default_reminder_days: list[int] | None = Field(default=None, max_length=MAX_REMINDER_RULES)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value

    @field_validator("timezone")
    @classmethod
    def _check_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown time zone") from None
        return value

    @field_validator("default_reminder_days")
    @classmethod
    def _check_reminder_days(cls, value: list[int] | None) -> list[int] | None:
        return None if value is None else _clean_reminder_days(value)
