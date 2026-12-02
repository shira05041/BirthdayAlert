"""Fetch a contact or event only if it belongs to the given user.

Anything that belongs to another user is reported as 404, exactly like
something that does not exist, so ids of other users' data are not revealed.
"""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Contact, Event, User


def get_owned_contact(db: Session, user: User, contact_id: int) -> Contact:
    contact = db.scalars(
        select(Contact)
        .where(Contact.id == contact_id, Contact.user_id == user.id)
        .options(selectinload(Contact.events).selectinload(Event.reminder_rules))
    ).one_or_none()
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")
    return contact


def get_owned_event(db: Session, user: User, event_id: int) -> Event:
    event = db.scalars(
        select(Event)
        .join(Event.contact)
        .where(Event.id == event_id, Contact.user_id == user.id)
        .options(selectinload(Event.reminder_rules))
    ).one_or_none()
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return event
