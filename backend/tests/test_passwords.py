"""Forgotten password, password change, account deletion and attempt limits."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.auth import COOKIE_NAME
from app.models import Contact, User, UserToken
from app.rate_limit import RateLimiter
from tests.helpers import signup

DANA = {"email": "dana@example.com", "password": "secret-pass-1", "name": "Dana"}
NEW_PASSWORD = "brand-new-pass-2"


def login(client, password=DANA["password"], email=DANA["email"]):
    return client.post("/auth/login", json={"email": email, "password": password})


# ---------------------------------------------------------------- forgotten password


def test_forgot_password_sends_a_link_and_reset_works(client, outbox):
    signup(client, DANA)
    other_device = client.cookies.get(COOKIE_NAME)
    client.cookies.clear()

    response = client.post("/auth/forgot-password", json={"email": "DANA@example.com"})
    assert response.status_code == 202
    email = outbox.to("dana@example.com")[-1]
    assert email.subject == "איפוס סיסמה"
    assert "/reset-password?token=" in email.text
    token = outbox.last_token("dana@example.com")

    response = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert response.status_code == 200
    assert client.get("/users/me").status_code == 200  # logged in here

    # The old password and the other device stop working; the link works once
    client.cookies.clear()
    assert login(client).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, other_device)
    assert client.get("/users/me").status_code == 401
    assert client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}).status_code == 400


def test_forgot_password_for_unknown_email_looks_the_same(client, outbox):
    signup(client, DANA)
    known = client.post("/auth/forgot-password", json={"email": "dana@example.com"})
    unknown = client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert outbox.to("nobody@example.com") == []


def test_reset_link_expires(client, db, outbox):
    signup(client, DANA)
    client.post("/auth/forgot-password", json={"email": "dana@example.com"})
    token = outbox.last_token("dana@example.com")
    row = db.scalars(select(UserToken).where(UserToken.purpose == "reset_password")).one()
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}).status_code == 400


def test_verify_link_cannot_reset_a_password(client, outbox):
    client.post("/auth/register", json=DANA)
    verify_token = outbox.last_token("dana@example.com")
    response = client.post("/auth/reset-password", json={"token": verify_token, "password": NEW_PASSWORD})
    assert response.status_code == 400


def test_reset_also_verifies_the_email(client, db, outbox):
    client.post("/auth/register", json=DANA)
    client.post("/auth/forgot-password", json={"email": "dana@example.com"})
    token = outbox.last_token("dana@example.com")
    response = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert response.json()["email_verified"] is True


def test_reset_password_validation(client):
    assert client.post("/auth/reset-password", json={"token": "x", "password": "short"}).status_code == 422


# ---------------------------------------------------------------- password change


def test_change_password(client):
    signup(client, DANA)
    other_device = client.cookies.get(COOKIE_NAME)

    wrong = client.post("/users/me/password", json={"current_password": "nope-nope", "new_password": NEW_PASSWORD})
    assert wrong.status_code == 400

    response = client.post(
        "/users/me/password", json={"current_password": DANA["password"], "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 204
    assert client.get("/users/me").status_code == 200  # this device stays logged in

    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, other_device)
    assert client.get("/users/me").status_code == 401
    client.cookies.clear()
    assert login(client).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200


def test_change_password_needs_login(client):
    response = client.post("/users/me/password", json={"current_password": "a", "new_password": NEW_PASSWORD})
    assert response.status_code == 401


# ---------------------------------------------------------------- account deletion


def test_delete_account_needs_the_password(client, db):
    signup(client, DANA)
    client.post("/contacts", json={"name": "Noa"})

    assert client.request("DELETE", "/users/me", json={"password": "wrong-pass"}).status_code == 400
    assert db.scalar(select(func.count()).select_from(User)) == 1

    response = client.request("DELETE", "/users/me", json={"password": DANA["password"]})
    assert response.status_code == 204
    assert COOKIE_NAME not in client.cookies
    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.scalar(select(func.count()).select_from(Contact)) == 0
    assert db.scalar(select(func.count()).select_from(UserToken)) == 0


# ---------------------------------------------------------------- attempt limits


def test_rate_limiter_window(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("app.rate_limit.time.monotonic", lambda: now[0])
    limiter = RateLimiter(limit=2, window=60)
    assert limiter.hit("a") and limiter.hit("a")
    assert not limiter.hit("a")
    assert limiter.hit("b")  # keys are separate
    now[0] += 61
    assert limiter.hit("a")


def test_failed_logins_are_limited_per_email(client):
    signup(client, DANA)
    client.cookies.clear()
    for _ in range(5):
        assert login(client, "wrong-pass-1").status_code == 401
    # Even the right password is refused for now
    response = login(client)
    assert response.status_code == 429
    # Other accounts are not affected
    assert login(client, email="other@example.com").status_code == 401


def test_successful_logins_are_not_counted(client):
    signup(client, DANA)
    for _ in range(8):
        assert login(client).status_code == 200


def test_failed_logins_are_limited_per_address(client):
    for i in range(20):
        assert login(client, email=f"user{i}@example.com").status_code == 401
    assert login(client, email="another@example.com").status_code == 429


def test_emails_are_limited(client, outbox):
    for i in range(5):
        assert client.post("/auth/forgot-password", json={"email": f"x{i}@example.com"}).status_code == 202
    assert client.post("/auth/forgot-password", json={"email": "y@example.com"}).status_code == 429
    # Each route has its own count
    assert client.post("/auth/register", json=DANA).status_code == 202
