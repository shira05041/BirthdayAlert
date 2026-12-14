"""Request and response schemas for the API."""

from datetime import date, datetime
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from pyluach import dates as hdates

from app.dates import EventDate, validate_event_date
from app.models import CalendarType, EventType

MAX_REMINDER_DAYS_BEFORE = 365
MAX_REMINDER_RULES = 10
MIN_GREGORIAN_YEAR = 1900
MIN_HEBREW_YEAR = 5660  # 1899/1900


def _normalize_email(value: str) -> str:
    return value.strip().lower()


def _strip_or_none(value: str | None) -> str | None:
    """Strip spaces; an empty string becomes None."""
    if value is None:
        return None
    value = value.strip()
    return value or None


def _blank_email_to_none(value: object) -> object:
    """Runs before the email check: an empty or blank field means "no email"."""
    if isinstance(value, str):
        return value.strip() or None
    return value


def validate_event_fields(
    event_type: EventType,
    title: str | None,
    calendar: CalendarType,
    day: int,
    month: int,
    year: int | None,
) -> None:
    """Raise ValueError if the event's fields do not make sense together."""
    if event_type == EventType.OTHER and not title:
        raise ValueError("an event of type 'other' needs a title")
    if year is not None:
        if calendar == CalendarType.GREGORIAN:
            min_year, this_year = MIN_GREGORIAN_YEAR, date.today().year
        else:
            min_year, this_year = MIN_HEBREW_YEAR, hdates.HebrewDate.today().year
        if not min_year <= year <= this_year:
            raise ValueError(f"year must be between {min_year} and {this_year}")
    validate_event_date(EventDate(calendar, day, month, year))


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


class Message(BaseModel):
    detail: str


class TokenIn(BaseModel):
    """A one-time token from a link in an email."""

    token: str = Field(min_length=1, max_length=200)


class EmailIn(BaseModel):
    email: EmailStr

    _email = field_validator("email")(_normalize_email)


class PasswordReset(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordConfirm(BaseModel):
    """The user's password, to confirm a dangerous action."""

    password: str = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    email_verified: bool
    is_admin: bool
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


# ---------------------------------------------------------------- contacts


class ContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    relation: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    notes: str | None = Field(default=None, max_length=2000)

    _clean_optional = field_validator("relation", "notes")(_strip_or_none)
    _clean_email = field_validator("email", mode="before")(_blank_email_to_none)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value


class ContactUpdate(BaseModel):
    """Partial update. An explicit null clears relation / email / notes, and is ignored for name."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    relation: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    notes: str | None = Field(default=None, max_length=2000)

    _clean_optional = field_validator("relation", "notes")(_strip_or_none)
    _clean_email = field_validator("email", mode="before")(_blank_email_to_none)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value


# ---------------------------------------------------------------- events


class EventCreate(BaseModel):
    contact_id: int
    event_type: EventType
    title: str | None = Field(default=None, max_length=100)
    calendar: CalendarType
    day: int
    month: int
    year: int | None = None
    # None = use the user's default reminder days
    reminder_days: list[int] | None = Field(default=None, max_length=MAX_REMINDER_RULES)

    _clean_title = field_validator("title")(_strip_or_none)

    @field_validator("reminder_days")
    @classmethod
    def _check_reminder_days(cls, value: list[int] | None) -> list[int] | None:
        return None if value is None else _clean_reminder_days(value)

    @model_validator(mode="after")
    def _check_event(self) -> Self:
        validate_event_fields(
            self.event_type, self.title, self.calendar, self.day, self.month, self.year
        )
        return self


class EventUpdate(BaseModel):
    """Partial update. The full event is validated after merging with the stored values.

    An explicit null clears title / year, and is ignored for the other fields.
    """

    contact_id: int | None = None
    event_type: EventType | None = None
    title: str | None = Field(default=None, max_length=100)
    calendar: CalendarType | None = None
    day: int | None = None
    month: int | None = None
    year: int | None = None
    reminder_days: list[int] | None = Field(default=None, max_length=MAX_REMINDER_RULES)

    _clean_title = field_validator("title")(_strip_or_none)

    @field_validator("reminder_days")
    @classmethod
    def _check_reminder_days(cls, value: list[int] | None) -> list[int] | None:
        return None if value is None else _clean_reminder_days(value)


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_id: int
    event_type: EventType
    title: str | None
    calendar: CalendarType
    day: int
    month: int
    year: int | None
    reminder_days: list[int]


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    relation: str | None
    email: str | None
    notes: str | None
    events: list[EventOut]


class UpcomingEventOut(BaseModel):
    event: EventOut
    contact_name: str
    occurrence_date: date  # the Gregorian date of the next occurrence
    days_until: int
    years: int | None  # age / years married on that date, when the year is known


# ---------------------------------------------------------------- admin


class AdminUserOut(BaseModel):
    """A user as the admin sees them: account details and counts, never the contacts themselves."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    email_verified: bool
    is_active: bool
    is_admin: bool
    created_at: datetime
    last_login_at: datetime | None
    contact_count: int = 0
    event_count: int = 0


class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int


class AdminStats(BaseModel):
    users: int
    verified: int
    unverified: int
    blocked: int
    contacts: int
    events: int
    reminders_sent_30_days: int


class AdminDeleteUser(BaseModel):
    """The user's email, typed again to confirm the deletion."""

    confirm_email: str = Field(max_length=255)

    _email = field_validator("confirm_email")(_normalize_email)


class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    admin_email: str
    action: str
    target_email: str | None


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    total: int
