"""Production pieces: PostgreSQL URLs, the Resend mailer, the combined site and quiet runs."""

import io
import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app import reminders
from app.config import Settings
from app.database import get_db, normalize_url
from app.mailer import Email, ResendError, ResendMailer, SmtpMailer, mailer_from_settings
from app.main import app as api
from app.site import create_site
from tests.helpers import signup
from tests.test_reminders import FakeMailer, add_event, add_user

EMAIL = Email(to="dana@example.com", subject="תזכורת", text="שלום", html="<p>שלום</p>")


# ---------------------------------------------------------------- database URL


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql://u:p@host/db?sslmode=require", "postgresql+psycopg://u:p@host/db?sslmode=require"),
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite:///./birthday_alert.db", "sqlite:///./birthday_alert.db"),
    ],
)
def test_normalize_url(url, expected):
    assert normalize_url(url) == expected


# ---------------------------------------------------------------- Resend


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def read(self):
        return b'{"id": "123"}'


def test_resend_mailer_posts_the_email(monkeypatch):
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request)
        return FakeResponse()

    monkeypatch.setattr("app.mailer.urllib.request.urlopen", fake_urlopen)
    ResendMailer("re_key", "alerts@example.com", "BirthdayAlert").send(EMAIL)

    request = requests[0]
    assert request.full_url == "https://api.resend.com/emails"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Bearer re_key"
    assert json.loads(request.data) == {
        "from": "BirthdayAlert <alerts@example.com>",
        "to": ["dana@example.com"],
        "subject": "תזכורת",
        "text": "שלום",
        "html": "<p>שלום</p>",
    }


def test_resend_mailer_reports_errors(monkeypatch):
    def fake_urlopen(request, timeout):
        body = io.BytesIO(b'{"message": "domain is not verified"}')
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, body)

    monkeypatch.setattr("app.mailer.urllib.request.urlopen", fake_urlopen)
    with pytest.raises(ResendError, match="403.*domain is not verified"):
        ResendMailer("re_key", "alerts@example.com").send(EMAIL)


def test_mailer_from_settings_prefers_resend():
    settings = Settings(
        resend_api_key="re_key", mail_from="alerts@example.com", mail_username="me", mail_password="pw"
    )
    mailer = mailer_from_settings(settings)
    assert isinstance(mailer, ResendMailer)
    assert mailer.sender == "alerts@example.com"

    assert isinstance(mailer_from_settings(Settings(mail_username="me", mail_password="pw")), SmtpMailer)


def test_resend_needs_a_sender():
    with pytest.raises(ValueError, match="MAIL_FROM"):
        mailer_from_settings(Settings(resend_api_key="re_key", mail_from=""))


# ---------------------------------------------------------------- the combined site


@pytest.fixture
def site_client(engine, tmp_path, outbox):
    (tmp_path / "index.html").write_text("<!doctype html><title>app</title>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "main.js").write_text("console.log(1)", encoding="utf-8")

    from sqlalchemy.orm import sessionmaker

    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with TestSession() as session:
            yield session

    api.dependency_overrides[get_db] = override_get_db
    with TestClient(create_site(tmp_path)) as client:
        client.outbox = outbox
        yield client
    api.dependency_overrides.pop(get_db, None)


def test_site_serves_the_api_under_api(site_client):
    assert site_client.get("/api/health").json() == {"status": "ok"}
    signup(site_client, {"email": "dana@example.com", "password": "secret123", "name": "Dana"}, prefix="/api")
    assert site_client.get("/api/users/me").json()["email"] == "dana@example.com"


def test_site_serves_the_frontend(site_client):
    home = site_client.get("/")
    assert home.status_code == 200
    assert "<title>app</title>" in home.text
    assert home.headers["cache-control"] == "no-cache"
    assert site_client.get("/assets/main.js").text == "console.log(1)"


def test_frontend_routes_get_index_html(site_client):
    """Reloading the browser on /contacts/3/edit must load the app, not a 404."""
    for path in ("/contacts", "/contacts/3/edit", "/settings"):
        response = site_client.get(path)
        assert response.status_code == 200
        assert "<title>app</title>" in response.text


def test_missing_asset_is_404(site_client):
    assert site_client.get("/assets/missing.js").status_code == 404


# ---------------------------------------------------------------- quiet run


def test_quiet_run_hides_addresses(db, engine, capsys):
    from sqlalchemy.orm import sessionmaker

    add_event(db, add_user(db))
    add_event(db, add_user(db, email="bad@example.com"))
    mailer = FakeMailer(fail_for={"bad@example.com"})

    code = reminders.main(
        ["--quiet", "--date", "2026-12-02"],
        session_factory=sessionmaker(bind=engine, expire_on_commit=False),
        mailer=mailer,
    )

    out = capsys.readouterr().out
    assert code == 1
    assert "Sent 1, already sent before 0, failed 1" in out
    assert "FAILED: SMTP server unavailable" in out
    assert "@example.com" not in out


# ---------------------------------------------------------------- empty variables


def test_empty_environment_variables_keep_defaults(monkeypatch):
    # GitHub Actions passes a secret that is not set as an empty string
    monkeypatch.setenv("MAIL_PORT", "")
    monkeypatch.setenv("MAIL_SERVER", "")
    monkeypatch.setenv("RESEND_API_KEY", "")
    settings = Settings(_env_file=None)
    assert settings.mail_port == 587
    assert settings.mail_server == "smtp.gmail.com"
    assert settings.resend_api_key == ""
