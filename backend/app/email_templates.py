"""The reminder email, in Hebrew (right to left).

The wording avoids grammatical gender, because we do not know the contact's gender:
"יום ההולדת ה־30 של דנה" rather than "דנה חוגגת 30".
"""

from dataclasses import dataclass
from datetime import date
from html import escape

from pyluach import dates as hdates

from app.mailer import Email
from app.models import CalendarType, EventType

_WEEKDAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]  # date.weekday() order


@dataclass(frozen=True)
class ReminderDetails:
    user_name: str
    user_email: str
    contact_name: str
    event_type: EventType
    title: str | None
    calendar: CalendarType
    occurrence_date: date
    days_before: int
    years: int | None


def event_description(details: ReminderDetails) -> str:
    """E.g. "יום ההולדת ה־30 של דנה", "היארצייט של סבא משה (שנתיים)"."""
    name = details.contact_name
    years = details.years
    match details.event_type:
        case EventType.BIRTHDAY:
            return f"יום ההולדת ה־{years} של {name}" if years else f"יום ההולדת של {name}"
        case EventType.ANNIVERSARY:
            return f"יום הנישואין ה־{years} של {name}" if years else f"יום הנישואין של {name}"
        case EventType.YAHRZEIT:
            base = f"היארצייט של {name}"
        case _:
            base = f"{details.title or 'אירוע'} של {name}"
    return f"{base} ({years_text(years)})" if years else base


def years_text(years: int) -> str:
    if years == 1:
        return "שנה"
    if years == 2:
        return "שנתיים"
    return f"{years} שנים"


def when_text(days_before: int) -> str:
    if days_before == 0:
        return "היום"
    if days_before == 1:
        return "מחר"
    if days_before == 2:
        return "מחרתיים"
    if days_before == 7:
        return "בעוד שבוע"
    if days_before == 14:
        return "בעוד שבועיים"
    return f"בעוד {days_before} ימים"


def date_text(details: ReminderDetails) -> str:
    """E.g. "יום רביעי, 2.12.2026", plus the Hebrew date for events in the Hebrew calendar."""
    day = details.occurrence_date
    text = f"יום {_WEEKDAYS[day.weekday()]}, {day.day}.{day.month}.{day.year}"
    if details.calendar == CalendarType.HEBREW:
        text += f" ({hdates.HebrewDate.from_pydate(day).hebrew_date_string()})"
    return text


def reminder_email(details: ReminderDetails) -> Email:
    description = event_description(details)
    when = when_text(details.days_before)
    headline = f"{when} {description}"
    date_line = f"בתאריך: {date_text(details)}"
    greeting = f"שלום {details.user_name},"
    footer = "המייל נשלח מ־BirthdayAlert, לפי הגדרות התזכורת שלך."

    text = "\n\n".join([greeting, headline, date_line, footer]) + "\n"
    html = f"""<!doctype html>
<html lang="he" dir="rtl">
<body style="direction: rtl; text-align: right; font-family: Arial, sans-serif; color: #222;">
  <p>{escape(greeting)}</p>
  <h2 style="margin: 16px 0;">{escape(headline)}</h2>
  <p>{escape(date_line)}</p>
  <p style="color: #777; font-size: 12px; margin-top: 24px;">{escape(footer)}</p>
</body>
</html>
"""
    return Email(to=details.user_email, subject=f"תזכורת: {headline}", text=text, html=html)
