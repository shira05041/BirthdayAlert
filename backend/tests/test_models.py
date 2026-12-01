from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import (
    CalendarType,
    Contact,
    Event,
    EventType,
    HebrewMonth,
    ReminderRule,
    ReminderSent,
    User,
)


def make_user(db, email="dana@example.com") -> User:
    user = User(email=email, password_hash="x", name="Dana")
    db.add(user)
    db.commit()
    return user


def make_event(db, user: User) -> Event:
    contact = Contact(user=user, name="Noa", relation="friend")
    event = Event(
        contact=contact,
        event_type=EventType.BIRTHDAY,
        calendar=CalendarType.HEBREW,
        day=14,
        month=HebrewMonth.ADAR,
        year=5750,
    )
    db.add(event)
    db.commit()
    return event


def test_user_defaults(db):
    user = make_user(db)
    assert user.send_hour == 8
    assert user.timezone == "Asia/Jerusalem"
    assert user.default_reminder_days == [1, 7]
    assert user.created_at is not None


def test_email_must_be_unique(db):
    make_user(db)
    db.add(User(email="dana@example.com", password_hash="y", name="Other"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_event_with_reminder_rules(db):
    event = make_event(db, make_user(db))
    event.reminder_rules = [ReminderRule(days_before=0), ReminderRule(days_before=7)]
    db.commit()

    loaded = db.scalars(select(Event)).one()
    assert loaded.calendar is CalendarType.HEBREW
    assert loaded.event_type is EventType.BIRTHDAY
    assert sorted(rule.days_before for rule in loaded.reminder_rules) == [0, 7]
    assert loaded.contact.user.email == "dana@example.com"


def test_same_reminder_cannot_be_logged_twice(db):
    event = make_event(db, make_user(db))
    db.add(ReminderSent(event=event, occurrence_date=date(2027, 3, 23), days_before=1))
    db.commit()

    db.add(ReminderSent(event=event, occurrence_date=date(2027, 3, 23), days_before=1))
    with pytest.raises(IntegrityError):
        db.commit()


def test_invalid_month_rejected(db):
    user = make_user(db)
    db.add(
        Event(
            contact=Contact(user=user, name="X"),
            event_type=EventType.BIRTHDAY,
            calendar=CalendarType.GREGORIAN,
            day=1,
            month=15,
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_deleting_user_deletes_everything(db):
    user = make_user(db)
    event = make_event(db, user)
    event.reminder_rules = [ReminderRule(days_before=1)]
    db.add(ReminderSent(event=event, occurrence_date=date(2027, 1, 1), days_before=1))
    db.commit()

    db.delete(user)
    db.commit()

    for model in (Contact, Event, ReminderRule, ReminderSent):
        assert db.scalars(select(model)).all() == []
