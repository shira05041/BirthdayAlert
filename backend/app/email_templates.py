"""The reminder email, in Hebrew (right to left).

The wording avoids grammatical gender, because we do not know the contact's gender:
"יום ההולדת ה־30 של דנה" rather than "דנה חוגגת 30".

When the contact has an email address, birthday and anniversary reminders also carry
a link that opens a ready greeting to the contact in the user's mail app (mailto).
"""

from dataclasses import dataclass
from datetime import date
from html import escape
from urllib.parse import quote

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
    contact_email: str | None = None


@dataclass(frozen=True)
class Greeting:
    to: str
    subject: str
    body: str

    def mailto(self) -> str:
        """A mailto link that opens this greeting, ready to send. Line breaks as CRLF (RFC 6068)."""
        subject = quote(self.subject, safe="")
        body = quote(self.body.replace("\n", "\r\n"), safe="")
        return f"mailto:{quote(self.to, safe='@')}?subject={subject}&body={body}"


def greeting(details: ReminderDetails) -> Greeting | None:
    """A ready greeting to the contact, for birthdays and anniversaries.

    None when the contact has no email, and for a yahrzeit or another event,
    where a fixed congratulation does not fit.
    """
    if not details.contact_email:
        return None
    name = details.contact_name
    match details.event_type:
        case EventType.BIRTHDAY:
            subject = "מזל טוב ליום ההולדת!"
            wish = "שתהיה שנה טובה ומבורכת, מלאה בבריאות, בשמחה ובהצלחה."
        case EventType.ANNIVERSARY:
            subject = "מזל טוב ליום הנישואין!"
            wish = "שתזכו להמשיך יחד באהבה ובשמחה, לאורך ימים ושנים טובות."
        case _:
            return None
    body = f"{name}, {subject}\n{wish}\n\n{details.user_name}"
    return Greeting(to=details.contact_email, subject=subject, body=body)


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
    """The date in the event's own calendar only.

    E.g. "יום רביעי, 2.12.2026" for a Gregorian event, "יום רביעי, י"ב כסלו תשפ"ז" for a Hebrew one.
    """
    day = details.occurrence_date
    weekday = f"יום {_WEEKDAYS[day.weekday()]}"
    if details.calendar == CalendarType.HEBREW:
        return f"{weekday}, {hdates.HebrewDate.from_pydate(day).hebrew_date_string()}"
    return f"{weekday}, {day.day}.{day.month}.{day.year}"


def reminder_email(details: ReminderDetails) -> Email:
    description = event_description(details)
    when = when_text(details.days_before)
    headline = f"{when} {description}"
    date_line = f"בתאריך: {date_text(details)}"
    opening = f"שלום {details.user_name},"
    footer = "המייל נשלח מ־BirthdayAlert, לפי הגדרות התזכורת שלך."

    ready_greeting = greeting(details)
    greeting_html = ""
    text_parts = [opening, headline, date_line]
    if ready_greeting:
        label = f"שליחת ברכה ל־{details.contact_name}"
        link = ready_greeting.mailto()
        text_parts.append(f"{label}:\n{link}")
        greeting_html = (
            f'\n  <p style="margin: 20px 0;"><a href="{escape(link)}" style="display: inline-block;'
            " background: #4f46e5; color: #fff; text-decoration: none; padding: 10px 18px;"
            f' border-radius: 8px; font-weight: bold;">{escape(label)}</a></p>'
            '\n  <p style="color: #777; font-size: 12px;">'
            "הקישור פותח מייל ברכה מוכן. אפשר לשנות אותו לפני השליחה.</p>"
        )
    text_parts.append(footer)

    text = "\n\n".join(text_parts) + "\n"
    html = f"""<!doctype html>
<html lang="he" dir="rtl">
<body style="direction: rtl; text-align: right; font-family: Arial, sans-serif; color: #222;">
  <p>{escape(opening)}</p>
  <h2 style="margin: 16px 0;">{escape(headline)}</h2>
  <p>{escape(date_line)}</p>{greeting_html}
  <p style="color: #777; font-size: 12px; margin-top: 24px;">{escape(footer)}</p>
</body>
</html>
"""
    return Email(to=details.user_email, subject=f"תזכורת: {headline}", text=text, html=html)
