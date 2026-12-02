"""Events of the logged-in user, their reminder rules, and the upcoming events list."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import get_current_user
from app.database import get_db
from app.dates import EventDate, next_occurrence, years_since
from app.models import Contact, Event, ReminderRule, User
from app.ownership import get_owned_contact, get_owned_event
from app.schemas import (
    EventCreate,
    EventOut,
    EventUpdate,
    UpcomingEventOut,
    validate_event_fields,
)

router = APIRouter(prefix="/events", tags=["events"])

# Fields that cannot be cleared: an explicit null for them is ignored
_REQUIRED_FIELDS = ("contact_id", "event_type", "calendar", "day", "month")
_DATE_FIELDS = ("event_type", "title", "calendar", "day", "month", "year")


def get_today(user: User = Depends(get_current_user)) -> date:
    """Today's date in the user's time zone (a dependency, so tests can fix the date)."""
    return datetime.now(ZoneInfo(user.timezone)).date()


def _set_reminder_days(event: Event, days: list[int]) -> None:
    """Replace the event's reminder rules: keep the ones still wanted, delete and add the rest."""
    wanted = set(days)
    for rule in list(event.reminder_rules):
        if rule.days_before not in wanted:
            event.reminder_rules.remove(rule)
    existing = {rule.days_before for rule in event.reminder_rules}
    for days_before in sorted(wanted - existing):
        event.reminder_rules.append(ReminderRule(days_before=days_before))


def _user_events(db: Session, user: User, contact_id: int | None = None) -> list[Event]:
    query = (
        select(Event)
        .join(Event.contact)
        .where(Contact.user_id == user.id)
        .options(selectinload(Event.reminder_rules), selectinload(Event.contact))
        .order_by(Event.id)
    )
    if contact_id is not None:
        query = query.where(Event.contact_id == contact_id)
    return list(db.scalars(query))


@router.get("", response_model=list[EventOut])
def list_events(
    contact_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Event]:
    return _user_events(db, user, contact_id)


@router.get("/upcoming", response_model=list[UpcomingEventOut])
def upcoming_events(
    days: int = Query(default=30, ge=0, le=366),
    user: User = Depends(get_current_user),
    today: date = Depends(get_today),
    db: Session = Depends(get_db),
) -> list[UpcomingEventOut]:
    """Events that fall within the next `days` days (today included), nearest first."""
    upcoming = []
    for event in _user_events(db, user):
        event_date = EventDate(event.calendar, event.day, event.month, event.year)
        occurrence = next_occurrence(event_date, today)
        days_until = (occurrence - today).days
        if days_until <= days:
            upcoming.append(
                UpcomingEventOut(
                    event=EventOut.model_validate(event),
                    contact_name=event.contact.name,
                    occurrence_date=occurrence,
                    days_until=days_until,
                    years=years_since(event_date, occurrence),
                )
            )
    upcoming.sort(key=lambda item: (item.occurrence_date, item.contact_name, item.event.id))
    return upcoming


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    data: EventCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Event:
    contact = get_owned_contact(db, user, data.contact_id)
    event = Event(contact_id=contact.id, **data.model_dump(exclude={"contact_id", "reminder_days"}))
    reminder_days = data.reminder_days
    if reminder_days is None:
        reminder_days = user.default_reminder_days
    _set_reminder_days(event, reminder_days)
    db.add(event)
    db.commit()
    return event


@router.get("/{event_id}", response_model=EventOut)
def read_event(
    event_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Event:
    return get_owned_event(db, user, event_id)


@router.patch("/{event_id}", response_model=EventOut)
def update_event(
    event_id: int,
    data: EventUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Event:
    event = get_owned_event(db, user, event_id)
    changes = data.model_dump(exclude_unset=True)
    reminder_days = changes.pop("reminder_days", None)
    for field in _REQUIRED_FIELDS:
        if field in changes and changes[field] is None:
            del changes[field]

    if "contact_id" in changes:
        get_owned_contact(db, user, changes["contact_id"])  # 404 if not the user's

    merged = {field: changes.get(field, getattr(event, field)) for field in _DATE_FIELDS}
    try:
        validate_event_fields(**merged)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from None

    for field, value in changes.items():
        setattr(event, field, value)
    if reminder_days is not None:
        _set_reminder_days(event, reminder_days)
    db.commit()
    return event


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    db.delete(get_owned_event(db, user, event_id))
    db.commit()
