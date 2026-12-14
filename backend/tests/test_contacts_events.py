from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Event, HebrewMonth, ReminderRule
from app.routers.events import get_today

DANA = {"email": "dana@example.com", "password": "secret-pass-1", "name": "Dana"}
YOSSI = {"email": "yossi@example.com", "password": "secret-pass-2", "name": "Yossi"}


@pytest.fixture
def dana(client):
    assert client.post("/auth/register", json=DANA).status_code == 201
    return client


@pytest.fixture
def yossi(client):
    """A second logged-in user, with its own cookies (shares the test database)."""
    with TestClient(app) as other:
        assert other.post("/auth/register", json=YOSSI).status_code == 201
        yield other


@pytest.fixture
def fixed_today():
    """Fix 'today' for the upcoming events list."""

    def set_today(day: date) -> None:
        app.dependency_overrides[get_today] = lambda: day

    yield set_today
    app.dependency_overrides.pop(get_today, None)


def add_contact(client, **overrides) -> dict:
    response = client.post("/contacts", json={"name": "Noa", **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def event_payload(contact_id: int, **overrides) -> dict:
    return {
        "contact_id": contact_id,
        "event_type": "birthday",
        "calendar": "gregorian",
        "day": 15,
        "month": 3,
        "year": 1990,
        **overrides,
    }


def add_event(client, contact_id: int, **overrides) -> dict:
    response = client.post("/events", json=event_payload(contact_id, **overrides))
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------- contacts


def test_contact_crud(dana):
    contact = add_contact(dana, name="  Noa  ", relation="family", notes="")
    assert contact["name"] == "Noa"
    assert contact["relation"] == "family"
    assert contact["notes"] is None  # empty text is stored as nothing
    assert contact["events"] == []

    assert dana.get(f"/contacts/{contact['id']}").json() == contact

    response = dana.patch(f"/contacts/{contact['id']}", json={"notes": "likes books"})
    assert response.status_code == 200
    assert response.json()["notes"] == "likes books"
    assert response.json()["relation"] == "family"  # untouched

    response = dana.patch(f"/contacts/{contact['id']}", json={"relation": None, "name": None})
    assert response.json()["relation"] is None  # null clears an optional field
    assert response.json()["name"] == "Noa"  # but not the name

    assert dana.delete(f"/contacts/{contact['id']}").status_code == 204
    assert dana.get(f"/contacts/{contact['id']}").status_code == 404


def test_list_contacts_sorted_by_name_with_events(dana):
    noa = add_contact(dana, name="Noa")
    add_contact(dana, name="Avi")
    add_event(dana, noa["id"])

    contacts = dana.get("/contacts").json()
    assert [c["name"] for c in contacts] == ["Avi", "Noa"]
    assert len(contacts[1]["events"]) == 1


def test_contact_validation(dana):
    assert dana.post("/contacts", json={"name": "   "}).status_code == 422
    assert dana.post("/contacts", json={"name": "x" * 101}).status_code == 422
    contact = add_contact(dana)
    assert dana.patch(f"/contacts/{contact['id']}", json={"name": ""}).status_code == 422


def test_contact_email(dana):
    contact = add_contact(dana, email="  noa@example.com ")
    assert contact["email"] == "noa@example.com"
    assert add_contact(dana, name="Avi")["email"] is None  # not required
    assert add_contact(dana, name="Shai", email="  ")["email"] is None  # blank = no email

    url = f"/contacts/{contact['id']}"
    assert dana.patch(url, json={"email": "noa@work.example.com"}).json()["email"] == "noa@work.example.com"
    assert dana.patch(url, json={"email": ""}).json()["email"] is None  # an empty field clears it

    assert dana.post("/contacts", json={"name": "Bad", "email": "not-an-email"}).status_code == 422
    assert dana.post("/contacts", json={"name": "Bad", "email": 5}).status_code == 422
    assert dana.patch(url, json={"email": "not-an-email"}).status_code == 422


def test_delete_contact_deletes_its_events(dana, db):
    contact = add_contact(dana)
    add_event(dana, contact["id"])
    dana.delete(f"/contacts/{contact['id']}")
    assert db.scalar(select(func.count()).select_from(Event)) == 0
    assert db.scalar(select(func.count()).select_from(ReminderRule)) == 0


# ---------------------------------------------------------------- events


def test_event_crud(dana):
    contact = add_contact(dana)
    event = add_event(dana, contact["id"])
    assert event["contact_id"] == contact["id"]
    assert event["day"] == 15 and event["month"] == 3 and event["year"] == 1990
    assert event["reminder_days"] == [1, 7]  # the user's default

    assert dana.get(f"/events/{event['id']}").json() == event
    assert dana.get("/events").json() == [event]
    assert dana.get(f"/contacts/{contact['id']}").json()["events"] == [event]

    response = dana.patch(f"/events/{event['id']}", json={"year": None, "day": 20})
    assert response.status_code == 200
    assert response.json()["year"] is None
    assert response.json()["day"] == 20

    assert dana.delete(f"/events/{event['id']}").status_code == 204
    assert dana.get(f"/events/{event['id']}").status_code == 404


def test_hebrew_event(dana):
    contact = add_contact(dana)
    event = add_event(
        dana, contact["id"], calendar="hebrew", day=30, month=HebrewMonth.CHESHVAN, year=None
    )
    assert event["calendar"] == "hebrew"
    assert (event["day"], event["month"]) == (30, HebrewMonth.CHESHVAN)


def test_event_date_validation(dana):
    contact_id = add_contact(dana)["id"]

    def status_of(**overrides) -> int:
        return dana.post("/events", json=event_payload(contact_id, **overrides)).status_code

    assert status_of(day=31, month=4) == 422  # April has 30 days
    assert status_of(day=29, month=2, year=2023) == 422  # not a leap year
    assert status_of(day=29, month=2, year=None) == 201  # without a year it is fine
    assert status_of(month=13) == 422
    assert status_of(year=1800) == 422
    assert status_of(year=date.today().year + 1) == 422  # in the future
    # Hebrew: Adar in a leap year, Adar I in a regular year, 30 Tevet
    assert status_of(calendar="hebrew", day=1, month=HebrewMonth.ADAR, year=5784) == 422
    assert status_of(calendar="hebrew", day=1, month=HebrewMonth.ADAR_I, year=5783) == 422
    assert status_of(calendar="hebrew", day=30, month=HebrewMonth.TEVET, year=None) == 422
    assert status_of(calendar="hebrew", day=1, month=1, year=2000) == 422  # not a Hebrew year
    # An "other" event needs a title
    assert status_of(event_type="other") == 422
    assert status_of(event_type="other", title="  ") == 422
    assert status_of(event_type="other", title="Aliyah day") == 201


def test_event_update_is_validated_after_merge(dana):
    contact_id = add_contact(dana)["id"]
    event = add_event(dana, contact_id, day=31, month=1, year=None)

    # Moving only the month to February makes Jan 31 into Feb 31
    response = dana.patch(f"/events/{event['id']}", json={"month": 2})
    assert response.status_code == 422
    # Changing only the calendar to Hebrew fails: Hebrew months have at most 30 days
    assert dana.patch(f"/events/{event['id']}", json={"calendar": "hebrew"}).status_code == 422
    # Changing several fields together works
    response = dana.patch(
        f"/events/{event['id']}", json={"calendar": "hebrew", "day": 10, "month": 7}
    )
    assert response.status_code == 200
    # Explicit null for a required field is ignored
    response = dana.patch(f"/events/{event['id']}", json={"calendar": None, "day": None})
    assert response.status_code == 200
    assert response.json()["calendar"] == "hebrew" and response.json()["day"] == 10

    assert dana.get(f"/events/{event['id']}").json()["calendar"] == "hebrew"


def test_move_event_to_another_contact(dana):
    noa = add_contact(dana, name="Noa")
    avi = add_contact(dana, name="Avi")
    event = add_event(dana, noa["id"])
    response = dana.patch(f"/events/{event['id']}", json={"contact_id": avi["id"]})
    assert response.status_code == 200
    assert dana.get("/events", params={"contact_id": avi["id"]}).json()[0]["id"] == event["id"]
    assert dana.get("/events", params={"contact_id": noa["id"]}).json() == []


# ---------------------------------------------------------------- reminder rules


def test_reminder_days_on_create(dana):
    contact_id = add_contact(dana)["id"]
    assert add_event(dana, contact_id, reminder_days=[7, 0, 7])["reminder_days"] == [0, 7]
    assert add_event(dana, contact_id, reminder_days=[])["reminder_days"] == []

    dana.patch("/users/me", json={"default_reminder_days": [3]})
    assert add_event(dana, contact_id)["reminder_days"] == [3]


def test_reminder_days_update(dana, db):
    event = add_event(dana, add_contact(dana)["id"], reminder_days=[0, 1, 7])

    response = dana.patch(f"/events/{event['id']}", json={"reminder_days": [7, 14]})
    assert response.json()["reminder_days"] == [7, 14]
    assert dana.get(f"/events/{event['id']}").json()["reminder_days"] == [7, 14]
    rules = db.scalars(select(ReminderRule.days_before).order_by(ReminderRule.days_before))
    assert list(rules) == [7, 14]

    # Not sent = unchanged; null = unchanged; [] = no reminders
    dana.patch(f"/events/{event['id']}", json={"day": 16})
    assert dana.get(f"/events/{event['id']}").json()["reminder_days"] == [7, 14]
    dana.patch(f"/events/{event['id']}", json={"reminder_days": None})
    assert dana.get(f"/events/{event['id']}").json()["reminder_days"] == [7, 14]
    dana.patch(f"/events/{event['id']}", json={"reminder_days": []})
    assert dana.get(f"/events/{event['id']}").json()["reminder_days"] == []


def test_reminder_days_validation(dana):
    contact_id = add_contact(dana)["id"]
    for bad in ([-1], [366], list(range(11))):
        response = dana.post("/events", json=event_payload(contact_id, reminder_days=bad))
        assert response.status_code == 422


# ---------------------------------------------------------------- upcoming


def test_upcoming_events_sorted_with_years(dana, fixed_today):
    fixed_today(date(2026, 12, 2))
    noa = add_contact(dana, name="Noa")
    avi = add_contact(dana, name="Avi")
    add_event(dana, noa["id"], day=25, month=12, year=1990)  # in 23 days, turns 36
    add_event(dana, avi["id"], day=2, month=12, year=None)  # today, no year
    add_event(dana, avi["id"], day=10, month=12, year=2000, event_type="anniversary")
    add_event(dana, noa["id"], day=1, month=12, year=1990)  # was yesterday: next year
    add_event(dana, noa["id"], day=5, month=1, year=1990)  # in 34 days

    upcoming = dana.get("/events/upcoming").json()
    summary = [
        (item["contact_name"], item["occurrence_date"], item["days_until"], item["years"])
        for item in upcoming
    ]
    assert summary == [
        ("Avi", "2026-12-02", 0, None),
        ("Avi", "2026-12-10", 8, 26),
        ("Noa", "2026-12-25", 23, 36),
    ]

    longer = dana.get("/events/upcoming", params={"days": 40}).json()
    assert longer[-1]["occurrence_date"] == "2027-01-05"
    assert longer[-1]["years"] == 37

    full_year = dana.get("/events/upcoming", params={"days": 366}).json()
    assert full_year[-1]["occurrence_date"] == "2027-12-01"


def test_upcoming_hebrew_and_feb_29(dana, fixed_today):
    fixed_today(date(2027, 2, 1))
    contact_id = add_contact(dana)["id"]
    add_event(dana, contact_id, day=29, month=2, year=2000)  # 2027 is not a leap year
    # Born on 1 Adar 5761 (regular year); 5787 is a leap year, so it falls in Adar II
    add_event(dana, contact_id, calendar="hebrew", day=1, month=HebrewMonth.ADAR, year=5761)

    upcoming = dana.get("/events/upcoming", params={"days": 60}).json()
    feb = next(item for item in upcoming if item["event"]["calendar"] == "gregorian")
    assert (feb["occurrence_date"], feb["years"]) == ("2027-02-28", 27)
    hebrew = next(item for item in upcoming if item["event"]["calendar"] == "hebrew")
    assert hebrew["occurrence_date"] == "2027-03-10"  # 1 Adar II 5787
    assert hebrew["years"] == 26


def test_upcoming_days_parameter_validation(dana):
    assert dana.get("/events/upcoming", params={"days": -1}).status_code == 422
    assert dana.get("/events/upcoming", params={"days": 400}).status_code == 422


# ---------------------------------------------------------------- isolation


def test_users_see_only_their_own_data(dana, yossi):
    contact = add_contact(dana)
    event = add_event(dana, contact["id"])

    assert yossi.get("/contacts").json() == []
    assert yossi.get("/events").json() == []
    assert yossi.get("/events", params={"contact_id": contact["id"]}).json() == []
    assert yossi.get("/events/upcoming", params={"days": 366}).json() == []

    assert yossi.get(f"/contacts/{contact['id']}").status_code == 404
    assert yossi.patch(f"/contacts/{contact['id']}", json={"name": "x"}).status_code == 404
    assert yossi.delete(f"/contacts/{contact['id']}").status_code == 404
    assert yossi.get(f"/events/{event['id']}").status_code == 404
    assert yossi.patch(f"/events/{event['id']}", json={"day": 1}).status_code == 404
    assert yossi.delete(f"/events/{event['id']}").status_code == 404
    # Cannot add an event to someone else's contact
    assert yossi.post("/events", json=event_payload(contact["id"])).status_code == 404

    # Cannot move an own event to someone else's contact
    own_event = add_event(yossi, add_contact(yossi)["id"])
    response = yossi.patch(f"/events/{own_event['id']}", json={"contact_id": contact["id"]})
    assert response.status_code == 404

    # Dana's data is untouched
    assert dana.get(f"/contacts/{contact['id']}").json()["name"] == "Noa"
    assert dana.get(f"/events/{event['id']}").json() == event


def test_endpoints_require_login(client):
    assert client.get("/contacts").status_code == 401
    assert client.post("/contacts", json={"name": "Noa"}).status_code == 401
    assert client.get("/events").status_code == 401
    assert client.get("/events/upcoming").status_code == 401
    assert client.post("/events", json=event_payload(1)).status_code == 401
