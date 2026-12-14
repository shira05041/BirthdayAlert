"""Database models.

Event dates are stored as separate day / month / year columns (year is optional),
because a Hebrew date cannot be stored in a regular DATE column.

Month numbering:
- Gregorian: 1 = January ... 12 = December
- Hebrew:    1 = Nisan ... 11 = Shevat, 12 = Adar (a regular, non-leap year),
             13 = Adar II, 14 = Adar I
  Adar, Adar I and Adar II get separate numbers so that the date engine
  can decide correctly when the event falls in leap and non-leap years.
"""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.database import Base


class EventType(StrEnum):
    BIRTHDAY = "birthday"
    ANNIVERSARY = "anniversary"
    YAHRZEIT = "yahrzeit"
    OTHER = "other"


class CalendarType(StrEnum):
    GREGORIAN = "gregorian"
    HEBREW = "hebrew"


class HebrewMonth:
    """Month numbers for Hebrew dates (see module docstring)."""

    NISAN = 1
    IYAR = 2
    SIVAN = 3
    TAMMUZ = 4
    AV = 5
    ELUL = 6
    TISHREI = 7
    CHESHVAN = 8
    KISLEV = 9
    TEVET = 10
    SHEVAT = 11
    ADAR = 12
    ADAR_II = 13
    ADAR_I = 14


def _enum_column(enum_cls: type[StrEnum], name: str) -> Enum:
    """Store enums as plain strings (portable between SQLite and PostgreSQL)."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        values_callable=lambda e: [member.value for member in e],
        length=20,
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    send_hour: Mapped[int] = mapped_column(Integer, default=8)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Jerusalem")
    # Reminder days used for new events, e.g. [0, 1, 7] = on the day, a day before, a week before
    default_reminder_days: Mapped[list[int]] = mapped_column(JSON, default=lambda: [1, 7])
    # Part of every login token. Raising it logs the user out on every device.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Reminders go only to users who confirmed their email and are not blocked
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    contacts: Mapped[list["Contact"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (CheckConstraint("send_hour BETWEEN 0 AND 23", name="ck_users_send_hour"),)

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def is_admin(self) -> bool:
        """Admins are listed in ADMIN_EMAILS, and must have verified the email.

        Without the verification, anyone could register with the admin's address first.
        Not stored: removing an address from ADMIN_EMAILS takes effect at once.
        """
        return self.email_verified and self.email in get_settings().admin_email_set


class Contact(Base):
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    relation: Mapped[str | None] = mapped_column(String(50))
    # Optional. Used for the "send a greeting" link in the reminder email.
    email: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="contacts")
    events: Mapped[list["Event"]] = relationship(
        back_populates="contact",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Event.id",
    )


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[EventType] = mapped_column(_enum_column(EventType, "event_type"))
    # Free text title, mainly for events of type "other"
    title: Mapped[str | None] = mapped_column(String(100))
    calendar: Mapped[CalendarType] = mapped_column(_enum_column(CalendarType, "calendar_type"))
    day: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    year: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    contact: Mapped[Contact] = relationship(back_populates="events")
    reminder_rules: Mapped[list["ReminderRule"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ReminderRule.days_before",
    )
    reminders_sent: Mapped[list["ReminderSent"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("day BETWEEN 1 AND 31", name="ck_events_day"),
        CheckConstraint("month BETWEEN 1 AND 14", name="ck_events_month"),
    )

    @property
    def reminder_days(self) -> list[int]:
        return sorted(rule.days_before for rule in self.reminder_rules)


class ReminderRule(Base):
    """When to send a reminder for an event: how many days before it (0 = on the day)."""

    __tablename__ = "reminder_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    days_before: Mapped[int] = mapped_column(Integer)

    event: Mapped[Event] = relationship(back_populates="reminder_rules")

    __table_args__ = (
        UniqueConstraint("event_id", "days_before", name="uq_reminder_rules_event_days"),
        CheckConstraint("days_before >= 0", name="ck_reminder_rules_days_before"),
    )


class ReminderSent(Base):
    """Log of reminders already sent, so the same reminder is never sent twice."""

    __tablename__ = "reminders_sent"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    # The Gregorian date of the event occurrence this reminder was about
    occurrence_date: Mapped[date] = mapped_column(Date)
    days_before: Mapped[int] = mapped_column(Integer)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    event: Mapped[Event] = relationship(back_populates="reminders_sent")

    __table_args__ = (
        UniqueConstraint(
            "event_id", "occurrence_date", "days_before", name="uq_reminders_sent_occurrence"
        ),
    )


class TokenPurpose(StrEnum):
    VERIFY_EMAIL = "verify_email"
    RESET_PASSWORD = "reset_password"


class UserToken(Base):
    """A one-time link sent by email (verify the address, reset the password).

    Only a SHA-256 hash of the token is stored, so a leaked database gives no working links.
    """

    __tablename__ = "user_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[TokenPurpose] = mapped_column(_enum_column(TokenPurpose, "token_purpose"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship()


class AdminAuditLog(Base):
    """What admins did to user accounts. Emails are kept as text, so entries outlive deleted users."""

    __tablename__ = "admin_audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    admin_email: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(40))
    target_user_id: Mapped[int | None] = mapped_column(Integer)
    target_email: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
