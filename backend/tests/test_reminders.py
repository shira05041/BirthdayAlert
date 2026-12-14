from datetime import UTC, date, datetime
from html import escape
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from pyluach import dates as hdates
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app import reminders
from app.config import Settings
from app.email_templates import (
    ReminderDetails,
    event_description,
    greeting,
    reminder_email,
    when_text,
)
from app.mailer import Email, SmtpMailer, mailer_from_settings
from app.models import CalendarType, Contact, Event, EventType, ReminderRule, ReminderSent, User
from app.reminders import send_due_reminders

# Wednesday. Israel is UTC+2 in December, so 06:00 UTC is 08:00 in Israel.
TODAY = date(2026, 12, 2)
AT_8_ISRAEL = datetime(2026, 12, 2, 6, 0, tzinfo=UTC)
AT_7_ISRAEL = datetime(2026, 12, 2, 5, 0, tzinfo=UTC)


class FakeMailer:
    def __init__(self, fail_for: set[str] | None = None) -> None:
        self.sent: list[Email] = []
        self.fail_for = fail_for or set()

    def send(self, email: Email) -> None:
        if email.to in self.fail_for:
            raise ConnectionError("SMTP server unavailable")
        self.sent.append(email)


def add_user(db, email="dana@example.com", name="Dana", **fields) -> User:
    fields.setdefault("email_verified_at", datetime(2026, 1, 1, tzinfo=UTC))
    user = User(email=email, password_hash="x", name=name, **fields)
    db.add(user)
    db.commit()
    return user


def add_event(db, user, contact_name="Noa", days=(1,), contact_email=None, **fields) -> Event:
    contact = Contact(user_id=user.id, name=contact_name, email=contact_email)
    values = {
        "event_type": EventType.BIRTHDAY,
        "calendar": CalendarType.GREGORIAN,
        "day": 3,
        "month": 12,
        "year": 1996,
        **fields,
    }
    event = Event(**values, reminder_rules=[ReminderRule(days_before=d) for d in days])
    contact.events.append(event)
    db.add(contact)
    db.commit()
    return event


def details(**overrides) -> ReminderDetails:
    values = {
        "user_name": "Dana",
        "user_email": "dana@example.com",
        "contact_name": "נועה",
        "event_type": EventType.BIRTHDAY,
        "title": None,
        "calendar": CalendarType.GREGORIAN,
        "occurrence_date": date(2026, 12, 3),
        "days_before": 1,
        "years": 30,
        **overrides,
    }
    return ReminderDetails(**values)


def sent_count(db) -> int:
    return db.scalar(select(func.count()).select_from(ReminderSent))


# ---------------------------------------------------------------- email template


def test_event_descriptions():
    assert event_description(details()) == "יום ההולדת ה־30 של נועה"
    assert event_description(details(years=None)) == "יום ההולדת של נועה"
    assert (
        event_description(details(event_type=EventType.ANNIVERSARY, years=10))
        == "יום הנישואין ה־10 של נועה"
    )
    assert event_description(details(event_type=EventType.YAHRZEIT, years=2)) == "היארצייט של נועה (שנתיים)"
    assert event_description(details(event_type=EventType.YAHRZEIT, years=None)) == "היארצייט של נועה"
    assert (
        event_description(details(event_type=EventType.OTHER, title="יום העלייה", years=1))
        == "יום העלייה של נועה (שנה)"
    )
    assert event_description(details(event_type=EventType.OTHER, years=None)) == "אירוע של נועה"


def test_when_text():
    assert [when_text(d) for d in (0, 1, 2, 3, 7, 14)] == [
        "היום",
        "מחר",
        "מחרתיים",
        "בעוד 3 ימים",
        "בעוד שבוע",
        "בעוד שבועיים",
    ]


def test_reminder_email_content():
    email = reminder_email(details())
    assert email.to == "dana@example.com"
    assert email.subject == "תזכורת: מחר יום ההולדת ה־30 של נועה"
    assert "שלום Dana," in email.text
    assert "יום חמישי, 3.12.2026" in email.text
    assert 'dir="rtl"' in email.html
    assert "יום ההולדת ה־30 של נועה" in email.html


def test_reminder_email_shows_only_the_event_calendar_date():
    hebrew = hdates.HebrewDate.from_pydate(date(2026, 12, 3)).hebrew_date_string()

    email = reminder_email(details(calendar=CalendarType.HEBREW))
    assert f"בתאריך: יום חמישי, {hebrew}" in email.text
    assert "3.12.2026" not in email.text

    email = reminder_email(details(calendar=CalendarType.GREGORIAN))
    assert "בתאריך: יום חמישי, 3.12.2026" in email.text
    assert hebrew not in email.text


def test_reminder_email_escapes_html():
    email = reminder_email(details(contact_name="<b>Noa</b>"))
    assert "<b>Noa</b>" not in email.html
    assert "&lt;b&gt;Noa&lt;/b&gt;" in email.html
    assert "<b>Noa</b>" in email.text  # plain text stays as is


# ---------------------------------------------------------------- greeting link


def mailto_parts(link: str) -> tuple[str, dict[str, str]]:
    parsed = urlsplit(link)
    assert parsed.scheme == "mailto"
    return unquote(parsed.path), {key: value[0] for key, value in parse_qs(parsed.query).items()}


def test_birthday_greeting():
    ready = greeting(details(contact_email="noa@example.com"))
    assert ready.to == "noa@example.com"
    assert ready.subject == "מזל טוב ליום ההולדת!"
    assert ready.body.startswith("נועה, מזל טוב ליום ההולדת!\n")
    assert ready.body.endswith("\n\nDana")


def test_anniversary_greeting():
    ready = greeting(details(event_type=EventType.ANNIVERSARY, contact_email="noa@example.com"))
    assert ready.subject == "מזל טוב ליום הנישואין!"


@pytest.mark.parametrize(
    "overrides",
    [
        {"contact_email": None},
        {"contact_email": "noa@example.com", "event_type": EventType.YAHRZEIT},
        {"contact_email": "noa@example.com", "event_type": EventType.OTHER, "title": "יום העלייה"},
    ],
)
def test_no_greeting(overrides):
    assert greeting(details(**overrides)) is None


def test_mailto_link_round_trips():
    ready = greeting(details(contact_name="נועה & שי", contact_email="noa+x@example.com"))
    to, query = mailto_parts(ready.mailto())
    assert to == "noa+x@example.com"
    assert query["subject"] == ready.subject
    assert query["body"] == ready.body.replace("\n", "\r\n")
    assert " " not in ready.mailto()  # every space and line break is encoded


def test_reminder_email_with_greeting_link():
    email = reminder_email(details(contact_email="noa@example.com"))
    link = greeting(details(contact_email="noa@example.com")).mailto()
    assert "שליחת ברכה ל־נועה" in email.html
    assert f'href="{escape(link)}"' in email.html
    assert link in email.text


def test_reminder_email_without_greeting_link():
    email = reminder_email(details())
    assert "mailto:" not in email.html
    assert "שליחת ברכה" not in email.text


def test_job_adds_greeting_link_from_contact_email(db):
    user = add_user(db)
    add_event(db, user, contact_email="noa@example.com")
    mailer = FakeMailer()

    send_due_reminders(db, mailer, now=AT_8_ISRAEL)

    assert "mailto:noa@example.com?" in mailer.sent[0].html


# ---------------------------------------------------------------- daily job


def test_sends_due_reminder_and_logs_it(db):
    user = add_user(db)
    event = add_event(db, user, days=(0, 1, 7))
    mailer = FakeMailer()

    result = send_due_reminders(db, mailer, now=AT_8_ISRAEL)

    assert [e.subject for e in mailer.sent] == ["תזכורת: מחר יום ההולדת ה־30 של Noa"]
    assert mailer.sent[0].to == "dana@example.com"
    assert result.sent == mailer.sent
    log = db.scalars(select(ReminderSent)).one()
    assert (log.event_id, log.occurrence_date, log.days_before) == (event.id, date(2026, 12, 3), 1)


def test_no_reminders_for_unverified_or_blocked_users(db):
    add_event(db, add_user(db, email="unverified@example.com", email_verified_at=None))
    add_event(db, add_user(db, email="blocked@example.com", is_active=False))
    add_event(db, add_user(db, email="ok@example.com"))
    mailer = FakeMailer()

    send_due_reminders(db, mailer, now=AT_8_ISRAEL)

    assert [e.to for e in mailer.sent] == ["ok@example.com"]


def test_second_run_does_not_send_again(db):
    add_event(db, add_user(db))
    mailer = FakeMailer()

    send_due_reminders(db, mailer, now=AT_8_ISRAEL)
    result = send_due_reminders(db, mailer, now=AT_8_ISRAEL.replace(hour=9))

    assert len(mailer.sent) == 1
    assert result.sent == []
    assert result.already_sent == 1
    assert sent_count(db) == 1


def test_nothing_sent_before_send_hour(db):
    add_event(db, add_user(db))
    mailer = FakeMailer()

    assert send_due_reminders(db, mailer, now=AT_7_ISRAEL).sent == []
    assert mailer.sent == []
    assert sent_count(db) == 0


def test_late_run_still_sends(db):
    """A run after the send hour (e.g. once a day, or after a missed hour) still sends."""
    add_event(db, add_user(db, send_hour=6))
    mailer = FakeMailer()
    send_due_reminders(db, mailer, now=AT_8_ISRAEL)
    assert len(mailer.sent) == 1


def test_uses_user_time_zone(db):
    # 23:30 UTC on Dec 1 is already Dec 2 in Israel, but still Dec 1 in New York
    late_night = datetime(2026, 12, 1, 23, 30, tzinfo=UTC)
    israel = add_user(db, send_hour=0)
    new_york = add_user(db, email="ny@example.com", send_hour=0, timezone="America/New_York")
    add_event(db, israel)  # Dec 3, one day before
    add_event(db, new_york)
    mailer = FakeMailer()

    send_due_reminders(db, mailer, now=late_night)

    assert [e.to for e in mailer.sent] == ["dana@example.com"]


def test_each_user_gets_only_own_reminders(db):
    dana = add_user(db)
    yossi = add_user(db, email="yossi@example.com", name="Yossi")
    add_event(db, dana, contact_name="Noa")
    add_event(db, yossi, contact_name="Avi")
    add_event(db, yossi, contact_name="Not today", day=20)
    mailer = FakeMailer()

    send_due_reminders(db, mailer, now=AT_8_ISRAEL)

    by_user = {e.to: e.subject for e in mailer.sent}
    assert len(mailer.sent) == 2
    assert by_user["dana@example.com"].endswith("של Noa")
    assert by_user["yossi@example.com"].endswith("של Avi")
    assert "שלום Yossi," in [e for e in mailer.sent if e.to == "yossi@example.com"][0].text


def test_failed_send_is_retried_next_run(db):
    add_event(db, add_user(db))
    add_event(db, add_user(db, email="ok@example.com"))
    failing = FakeMailer(fail_for={"dana@example.com"})

    result = send_due_reminders(db, failing, now=AT_8_ISRAEL)

    assert [e.to for e in failing.sent] == ["ok@example.com"]  # the failure did not stop the rest
    assert [e.to for e, _ in result.failed] == ["dana@example.com"]
    assert "SMTP server unavailable" in result.failed[0][1]
    assert sent_count(db) == 1  # only the successful one is logged

    working = FakeMailer()
    send_due_reminders(db, working, now=AT_8_ISRAEL.replace(hour=7))
    assert [e.to for e in working.sent] == ["dana@example.com"]
    assert sent_count(db) == 2


def test_hebrew_event_with_several_rules(db):
    occurrence = date(2026, 12, 9)
    hebrew = hdates.HebrewDate.from_pydate(occurrence)
    user = add_user(db)
    add_event(
        db,
        user,
        days=(0, 7),
        event_type=EventType.YAHRZEIT,
        calendar=CalendarType.HEBREW,
        day=hebrew.day,
        month=hebrew.month,
        year=hebrew.year - 5,
    )
    mailer = FakeMailer()

    send_due_reminders(db, mailer, now=AT_8_ISRAEL)  # Dec 2: one week before
    send_due_reminders(db, mailer, now=datetime(2026, 12, 9, 6, 0, tzinfo=UTC))  # the day itself

    assert [e.subject for e in mailer.sent] == [
        "תזכורת: בעוד שבוע היארצייט של Noa (5 שנים)",
        "תזכורת: היום היארצייט של Noa (5 שנים)",
    ]


def test_dry_run_sends_and_logs_nothing(db):
    add_event(db, add_user(db))

    result = send_due_reminders(db, None, now=AT_8_ISRAEL, dry_run=True)

    assert len(result.sent) == 1
    assert sent_count(db) == 0


def test_mailer_required_for_real_run(db):
    with pytest.raises(ValueError):
        send_due_reminders(db, None, now=AT_8_ISRAEL)


def test_given_date_ignores_send_hour(db):
    add_event(db, add_user(db, send_hour=23))
    mailer = FakeMailer()
    send_due_reminders(db, mailer, now=AT_7_ISRAEL, today=date(2026, 12, 2))
    assert len(mailer.sent) == 1


def test_already_logged_by_parallel_run(db, monkeypatch):
    """If another run logged the reminder after our check, we do not send it."""
    event = add_event(db, add_user(db))
    db.add(ReminderSent(event_id=event.id, occurrence_date=date(2026, 12, 3), days_before=1))
    db.commit()
    monkeypatch.setattr(reminders, "_was_sent", lambda *args: False)
    mailer = FakeMailer()

    result = send_due_reminders(db, mailer, now=AT_8_ISRAEL)

    assert mailer.sent == []
    assert result.already_sent == 1


# ---------------------------------------------------------------- command line


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_command_line_dry_run(db, session_factory, capsys):
    add_event(db, add_user(db))

    code = reminders.main(["--dry-run", "--date", "2026-12-02"], session_factory=session_factory)

    out = capsys.readouterr().out
    assert code == 0
    assert "Would send: dana@example.com | תזכורת: מחר יום ההולדת ה־30 של Noa" in out
    assert "Would send 1, already sent before 0, failed 0" in out
    assert sent_count(db) == 0


def test_command_line_real_run(db, session_factory, capsys):
    add_event(db, add_user(db))
    add_event(db, add_user(db, email="bad@example.com"))
    mailer = FakeMailer(fail_for={"bad@example.com"})

    code = reminders.main(["--date", "2026-12-02"], session_factory=session_factory, mailer=mailer)

    out = capsys.readouterr().out
    assert code == 1
    assert "Sent 1, already sent before 0, failed 1" in out
    assert "FAILED: bad@example.com" in out


def test_command_line_without_mail_settings(monkeypatch, session_factory, capsys):
    monkeypatch.setattr(reminders, "mailer_from_settings", lambda settings: None)
    assert reminders.main([], session_factory=session_factory) == 2
    assert "use --dry-run" in capsys.readouterr().out


# ---------------------------------------------------------------- SMTP mailer


def test_mailer_from_settings():
    assert mailer_from_settings(Settings(mail_username="", mail_password="")) is None
    mailer = mailer_from_settings(
        Settings(mail_username="me@gmail.com", mail_password="app-pass", mail_from="")
    )
    assert isinstance(mailer, SmtpMailer)
    assert mailer.sender == "me@gmail.com"


def test_smtp_mailer_sends_with_starttls(monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            calls.append(("quit",))

        def starttls(self):
            calls.append(("starttls",))

        def login(self, username, password):
            calls.append(("login", username, password))

        def send_message(self, message):
            calls.append(("send", message))

    monkeypatch.setattr("app.mailer.smtplib.SMTP", FakeSMTP)
    mailer = SmtpMailer("smtp.gmail.com", 587, "me@gmail.com", "app-pass", "me@gmail.com", "BirthdayAlert")

    mailer.send(reminder_email(details()))

    assert [c[0] for c in calls] == ["connect", "starttls", "login", "send", "quit"]
    assert calls[2] == ("login", "me@gmail.com", "app-pass")
    message = calls[3][1]
    assert message["To"] == "dana@example.com"
    assert message["From"] == "BirthdayAlert <me@gmail.com>"
    assert message["Subject"] == "תזכורת: מחר יום ההולדת ה־30 של נועה"
    assert message.get_body(("plain",)).get_content().startswith("שלום Dana,")
    assert 'dir="rtl"' in message.get_body(("html",)).get_content()
