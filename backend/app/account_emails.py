"""Account emails, in Hebrew: verify the email, "you already have an account", reset the password."""

from html import escape
from urllib.parse import urlencode

from app.config import get_settings
from app.mailer import Email


def app_link(path: str, **query: str) -> str:
    base = get_settings().app_url.rstrip("/")
    return f"{base}{path}?{urlencode(query)}" if query else f"{base}{path}"


def _html(lines: list[str], link: str, button: str, footer: str) -> str:
    paragraphs = "\n".join(f"  <p>{escape(line)}</p>" for line in lines)
    return f"""<!doctype html>
<html lang="he" dir="rtl">
<body style="direction: rtl; text-align: right; font-family: Arial, sans-serif; color: #222;">
{paragraphs}
  <p style="margin: 20px 0;"><a href="{escape(link)}" style="display: inline-block; background: #e11d48; color: #fff; padding: 10px 18px; border-radius: 8px; text-decoration: none;">{escape(button)}</a></p>
  <p style="color: #777; font-size: 12px; margin-top: 24px;">{escape(footer)}</p>
</body>
</html>
"""


def _email(to: str, subject: str, lines: list[str], link: str, button: str, footer: str) -> Email:
    text = "\n\n".join([*lines, f"{button}: {link}", footer])
    return Email(to=to, subject=subject, text=text, html=_html(lines, link, button, footer))


def verification_email(to: str, name: str, token: str) -> Email:
    return _email(
        to,
        "אימות כתובת המייל",
        [f"שלום {name},", "כדי לקבל תזכורות, צריך לאשר שכתובת המייל הזאת שלך."],
        app_link("/verify-email", token=token),
        "אימות המייל",
        "הקישור תקף ל־48 שעות. לא נרשמת? אפשר להתעלם מהמייל הזה.",
    )


def already_registered_email(to: str, name: str) -> Email:
    return _email(
        to,
        "כבר יש לך חשבון",
        [f"שלום {name},", "מישהו ניסה להירשם עם כתובת המייל הזאת, אבל כבר יש לה חשבון."],
        app_link("/login"),
        "כניסה לחשבון",
        "לא ניסית להירשם? אפשר להתעלם מהמייל הזה. החשבון שלך לא השתנה.",
    )


def reset_password_email(to: str, name: str, token: str) -> Email:
    return _email(
        to,
        "איפוס סיסמה",
        [f"שלום {name},", "התקבלה בקשה לאיפוס הסיסמה לחשבון שלך."],
        app_link("/reset-password", token=token),
        "בחירת סיסמה חדשה",
        "הקישור תקף לשעה אחת. לא ביקשת? אפשר להתעלם מהמייל הזה. הסיסמה לא תשתנה.",
    )
