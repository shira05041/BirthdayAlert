from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select

from app.auth import COOKIE_NAME
from app.config import get_settings
from app.models import User
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

DANA = {"email": "Dana@Example.com", "password": "secret-pass-1", "name": "Dana"}


def register(client, **overrides):
    return client.post("/auth/register", json={**DANA, **overrides})


# --- password hashing and tokens ---


def test_password_hash_is_argon2_and_verifies():
    hashed = hash_password("secret-pass-1")
    assert hashed.startswith("$argon2id$")
    assert "secret-pass-1" not in hashed
    assert verify_password(hashed, "secret-pass-1")
    assert not verify_password(hashed, "wrong-pass")


def test_verify_password_with_broken_hash_returns_false():
    assert not verify_password("not-a-hash", "secret-pass-1")


def test_token_roundtrip():
    claims = decode_access_token(create_access_token(42, 3))
    assert (claims.user_id, claims.version) == (42, 3)


def test_token_without_version_counts_as_version_0():
    """Tokens issued before versions existed keep working."""
    old = jwt.encode(
        {"sub": "42", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        get_settings().secret_key,
        algorithm="HS256",
    )
    assert decode_access_token(old).version == 0


def test_tampered_or_expired_token_is_rejected():
    assert decode_access_token(create_access_token(42) + "x") is None
    assert decode_access_token("garbage") is None

    expired = jwt.encode(
        {"sub": "42", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        get_settings().secret_key,
        algorithm="HS256",
    )
    assert decode_access_token(expired) is None

    wrong_key = jwt.encode(
        {"sub": "42", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        "another-secret-key-that-is-long-enough",
        algorithm="HS256",
    )
    assert decode_access_token(wrong_key) is None


# --- register ---


def test_register_creates_user_and_logs_in(client, db):
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "dana@example.com"  # stored in lower case
    assert body["name"] == "Dana"
    assert body["send_hour"] == 8
    assert body["timezone"] == "Asia/Jerusalem"
    assert body["default_reminder_days"] == [1, 7]
    assert "password" not in body and "password_hash" not in body

    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE_NAME}=")
    assert "HttpOnly" in cookie
    assert "samesite=lax" in cookie.lower()

    user = db.scalars(select(User)).one()
    assert user.password_hash != DANA["password"]
    assert verify_password(user.password_hash, DANA["password"])

    assert client.get("/users/me").status_code == 200


def test_register_duplicate_email_rejected(client):
    assert register(client).status_code == 201
    response = register(client, email="DANA@example.com")
    assert response.status_code == 409


def test_register_validation(client):
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, password="short").status_code == 422
    assert register(client, name="   ").status_code == 422


# --- login ---


def test_login_success(client):
    register(client)
    client.cookies.clear()

    response = client.post(
        "/auth/login", json={"email": "DANA@example.com", "password": DANA["password"]}
    )
    assert response.status_code == 200
    assert response.json()["email"] == "dana@example.com"
    assert COOKIE_NAME in response.cookies
    assert client.get("/users/me").status_code == 200


def test_login_wrong_password_or_unknown_email(client):
    register(client)
    client.cookies.clear()

    wrong_password = client.post(
        "/auth/login", json={"email": DANA["email"], "password": "wrong-pass-1"}
    )
    unknown_email = client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": DANA["password"]}
    )
    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.json()["detail"] == "Wrong email or password"
        assert COOKIE_NAME not in response.cookies
    assert client.get("/users/me").status_code == 401


# --- logout and protection ---


def test_logout_clears_cookie(client):
    register(client)
    response = client.post("/auth/logout")
    assert response.status_code == 204
    assert COOKIE_NAME not in client.cookies
    assert client.get("/users/me").status_code == 401


def test_protected_endpoint_requires_valid_cookie(client):
    assert client.get("/users/me").status_code == 401

    client.cookies.set(COOKIE_NAME, "garbage")
    assert client.get("/users/me").status_code == 401


def test_token_of_deleted_user_is_rejected(client, db):
    register(client)
    db.delete(db.scalars(select(User)).one())
    db.commit()
    assert client.get("/users/me").status_code == 401


# --- user settings ---


def test_update_settings(client):
    register(client)
    response = client.patch(
        "/users/me",
        json={"send_hour": 20, "timezone": "Europe/London", "default_reminder_days": [7, 0, 7]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["send_hour"] == 20
    assert body["timezone"] == "Europe/London"
    assert body["default_reminder_days"] == [0, 7]  # sorted, without duplicates
    assert body["name"] == "Dana"  # untouched

    assert client.get("/users/me").json()["send_hour"] == 20


def test_update_settings_validation(client):
    register(client)
    assert client.patch("/users/me", json={"send_hour": 24}).status_code == 422
    assert client.patch("/users/me", json={"timezone": "Mars/Olympus"}).status_code == 422
    assert client.patch("/users/me", json={"default_reminder_days": [-1]}).status_code == 422
    assert client.patch("/users/me", json={"default_reminder_days": [400]}).status_code == 422
    assert client.patch("/users/me", json={"name": ""}).status_code == 422


def test_update_settings_requires_login(client):
    assert client.patch("/users/me", json={"send_hour": 9}).status_code == 401


# --- log out everywhere ---


def test_logout_all_revokes_tokens_on_other_devices(client):
    register(client)
    other_device = client.cookies.get(COOKIE_NAME)

    response = client.post("/auth/logout-all")
    assert response.status_code == 204
    assert COOKIE_NAME not in client.cookies
    assert client.get("/users/me").status_code == 401

    client.cookies.set(COOKIE_NAME, other_device)
    assert client.get("/users/me").status_code == 401

    # Logging in again works and gives a token with the new version
    client.cookies.clear()
    login = client.post("/auth/login", json={"email": DANA["email"], "password": DANA["password"]})
    assert login.status_code == 200
    assert client.get("/users/me").status_code == 200


def test_logout_all_needs_login(client):
    assert client.post("/auth/logout-all").status_code == 401
