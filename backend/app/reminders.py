"""The daily reminder job: find the reminders due today, email them, and log them.

The job is meant to run every hour (at first, once a day at 08:00 Israel time is enough).
For each user it uses the user's own time zone:
- "today" is the user's local date;
- nothing is sent before the user's send hour. From that hour on, any run sends,
  so a run that comes late (or once a day) still sends that day's reminders.

No double sending: before an email is sent, a row is written to reminders_sent
(unique per event, occurrence date and days before). A second run, even a parallel one,
finds the row and skips. If sending fails, the row is removed so a later run retries.

Manual run (from the backend folder):
    python -m app.reminders                    # a real run, now
    python -m app.reminders --dry-run          # only show what would be sent
    python -m app.reminders --date 2026-12-25  # treat this date as today, ignore send hours
    python -m app.reminders --quiet            # print only counts, no email addresses
"""

import argparse
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.dates import EventDate, due_reminders
from app.email_templates import ReminderDetails, reminder_email
from app.mailer import Email, Mailer, mailer_from_settings
from app.models import Contact, Event, ReminderSent, User

logger = logging.getLogger(__name__)


@dataclass
class RunResult:
    sent: list[Email] = field(default_factory=list)
    # Due today but already sent by an earlier run
    already_sent: int = 0
    # (email, error message)
    failed: list[tuple[Email, str]] = field(default_factory=list)


def send_due_reminders(
    db: Session,
    mailer: Mailer | None,
    *,
    now: datetime | None = None,
    today: date | None = None,
    dry_run: bool = False,
) -> RunResult:
    """Send every reminder that is due and was not sent yet.

    mailer:  may be None only in a dry run.
    now:     the current time (timezone-aware). Defaults to the real time.
    today:   use this date as "today" for every user and ignore send hours (manual runs).
    dry_run: do not send and do not log; `sent` lists what would have been sent.
    """
    if mailer is None and not dry_run:
        raise ValueError("a mailer is required unless dry_run is set")
    now = now or datetime.now(UTC)
    result = RunResult()

    # Only users who confirmed their email and are not blocked
    recipients = select(User).where(User.email_verified_at.is_not(None), User.is_active).order_by(User.id)
    for user in list(db.scalars(recipients)):
        user_today = today
        if user_today is None:
            local_now = now.astimezone(_user_zone(user))
            if local_now.hour < user.send_hour:
                continue
            user_today = local_now.date()

        for event in _user_events(db, user):
            event_date = EventDate(event.calendar, event.day, event.month, event.year)
            for due in due_reminders(event_date, event.reminder_days, user_today):
                email = reminder_email(
                    ReminderDetails(
                        user_name=user.name,
                        user_email=user.email,
                        contact_name=event.contact.name,
                        contact_email=event.contact.email,
                        event_type=event.event_type,
                        title=event.title,
                        calendar=event.calendar,
                        occurrence_date=due.occurrence_date,
                        days_before=due.days_before,
                        years=due.years,
                    )
                )
                if _was_sent(db, event.id, due.occurrence_date, due.days_before):
                    result.already_sent += 1
                elif dry_run:
                    result.sent.append(email)
                else:
                    _claim_and_send(db, mailer, event.id, due.occurrence_date, due.days_before, email, result)

    return result


def _user_zone(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(get_settings().default_timezone)


def _user_events(db: Session, user: User) -> list[Event]:
    query = (
        select(Event)
        .join(Event.contact)
        .where(Contact.user_id == user.id)
        .options(selectinload(Event.reminder_rules), selectinload(Event.contact))
        .order_by(Event.id)
    )
    return list(db.scalars(query))


def _was_sent(db: Session, event_id: int, occurrence_date: date, days_before: int) -> bool:
    query = select(ReminderSent.id).where(
        ReminderSent.event_id == event_id,
        ReminderSent.occurrence_date == occurrence_date,
        ReminderSent.days_before == days_before,
    )
    return db.scalar(query) is not None


def _claim_and_send(
    db: Session,
    mailer: Mailer,
    event_id: int,
    occurrence_date: date,
    days_before: int,
    email: Email,
    result: RunResult,
) -> None:
    # Claim first: the unique key stops a parallel run from sending the same reminder
    claim = ReminderSent(event_id=event_id, occurrence_date=occurrence_date, days_before=days_before)
    db.add(claim)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        result.already_sent += 1
        return

    try:
        mailer.send(email)
    except Exception as error:  # noqa: BLE001 - one failed email must not stop the others
        # The event id, not the address: the job's log may be public (GitHub Actions)
        logger.exception("Failed to send the reminder for event %s", event_id)
        db.delete(claim)
        db.commit()
        result.failed.append((email, str(error) or type(error).__name__))
        return
    result.sent.append(email)


# ---------------------------------------------------------------- command line


def main(
    argv: list[str] | None = None,
    *,
    session_factory: Callable[[], Session] | None = None,
    mailer: Mailer | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Send the reminder emails that are due.")
    parser.add_argument("--dry-run", action="store_true", help="only show what would be sent")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        help="treat this date (YYYY-MM-DD) as today for every user, and ignore send hours",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="print only the counts and errors, without email addresses or subjects",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Hebrew on the Windows console
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if mailer is None and not args.dry_run:
        mailer = mailer_from_settings(get_settings())
        if mailer is None:
            print(
                "Mail is not configured: set RESEND_API_KEY and MAIL_FROM,"
                " or MAIL_USERNAME and MAIL_PASSWORD, or use --dry-run"
            )
            return 2
    if session_factory is None:
        from app.database import SessionLocal

        session_factory = SessionLocal

    with session_factory() as db:
        result = send_due_reminders(db, mailer, today=args.date, dry_run=args.dry_run)

    verb = "Would send" if args.dry_run else "Sent"
    for email in result.sent:
        if not args.quiet:
            print(f"{verb}: {email.to} | {email.subject}")
    for email, error in result.failed:
        print(f"FAILED: {error}" if args.quiet else f"FAILED: {email.to} | {email.subject} | {error}")
    print(
        f"{verb} {len(result.sent)}, already sent before {result.already_sent},"
        f" failed {len(result.failed)}"
    )
    return 1 if result.failed else 0


if __name__ == "__main__":
    sys.exit(main())
