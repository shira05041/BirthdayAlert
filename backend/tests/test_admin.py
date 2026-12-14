"""User management for admins."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import get_settings
from app.main import app
from app.models import AdminAuditLog, Contact, User
from tests.helpers import signup

BOSS = {"email": "boss@example.com", "password": "boss-pass-123", "name": "Boss"}
DANA = {"email": "dana@example.com", "password": "secret-pass-1", "name": "Dana"}
YOSSI = {"email": "yossi@example.com", "password": "secret-pass-2", "name": "Yossi"}


@pytest.fixture
def admin_emails(monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_emails", " Boss@Example.com , other-admin@example.com")


@pytest.fixture
def boss(client, admin_emails):
    signup(client, BOSS)
    return client


@pytest.fixture
def dana(client):
    """A second logged-in client: a regular user with one contact and one event."""
    with TestClient(app) as other:
        other.outbox = client.outbox
        signup(other, DANA)
        other.post("/contacts", json={"name": "Noa"})
        contact = other.get("/contacts").json()[0]
        other.post(
            "/events",
            json={"contact_id": contact["id"], "event_type": "birthday", "calendar": "gregorian", "day": 3, "month": 5},
        )
        yield other


def user_id(db, email: str) -> int:
    return db.scalars(select(User.id).where(User.email == email)).one()


# ---------------------------------------------------------------- who is an admin


def test_admin_flag_comes_from_settings_and_verification(client, admin_emails, outbox):
    # Registered with the admin address but not verified yet: not an admin
    client.post("/auth/register", json=BOSS)
    login = client.post("/auth/login", json={"email": BOSS["email"], "password": BOSS["password"]})
    assert login.json()["is_admin"] is False
    assert client.get("/admin/users").status_code == 403

    client.post("/auth/verify-email", json={"token": outbox.last_token(BOSS["email"])})
    assert client.get("/users/me").json()["is_admin"] is True
    assert client.get("/admin/users").status_code == 200


def test_removing_from_settings_takes_effect_at_once(boss, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_emails", "")
    assert boss.get("/admin/stats").status_code == 403


def test_regular_users_get_403_everywhere(client, dana, db):
    target = user_id(db, DANA["email"])
    requests = [
        ("GET", "/admin/users", None),
        ("GET", f"/admin/users/{target}", None),
        ("GET", "/admin/stats", None),
        ("GET", "/admin/audit", None),
        ("POST", f"/admin/users/{target}/block", None),
        ("POST", f"/admin/users/{target}/unblock", None),
        ("DELETE", f"/admin/users/{target}", {"confirm_email": DANA["email"]}),
        ("POST", f"/admin/users/{target}/resend-verification", None),
        ("POST", f"/admin/users/{target}/send-reset", None),
    ]
    for method, path, body in requests:
        assert dana.request(method, path, json=body).status_code == 403, path
        assert client.request(method, path, json=body).status_code == 401, path  # logged out


# ---------------------------------------------------------------- reading


def test_list_users_with_counts(boss, dana):
    body = boss.get("/admin/users").json()
    assert body["total"] == 2
    by_email = {u["email"]: u for u in body["items"]}
    assert by_email["dana@example.com"]["contact_count"] == 1
    assert by_email["dana@example.com"]["event_count"] == 1
    assert by_email["dana@example.com"]["email_verified"] is True
    assert by_email["dana@example.com"]["last_login_at"] is not None
    assert by_email["boss@example.com"]["is_admin"] is True
    # Only counts: no contact or event details
    assert "contacts" not in by_email["dana@example.com"]


def test_search_filter_and_paging(boss, dana, client):
    client.post("/auth/register", json=YOSSI)  # unverified

    assert [u["email"] for u in boss.get("/admin/users", params={"q": "DAN"}).json()["items"]] == ["dana@example.com"]
    assert [u["email"] for u in boss.get("/admin/users", params={"q": "yoss"}).json()["items"]] == ["yossi@example.com"]
    assert boss.get("/admin/users", params={"q": "%"}).json()["total"] == 0  # not a wildcard
    unverified = boss.get("/admin/users", params={"status": "unverified"}).json()
    assert [u["email"] for u in unverified["items"]] == ["yossi@example.com"]

    page = boss.get("/admin/users", params={"limit": 2, "offset": 0}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert len(boss.get("/admin/users", params={"limit": 2, "offset": 2}).json()["items"]) == 1
    assert boss.get("/admin/users", params={"limit": 500}).status_code == 422


def test_stats(boss, dana, client):
    client.post("/auth/register", json=YOSSI)
    stats = boss.get("/admin/stats").json()
    assert stats == {
        "users": 3,
        "verified": 2,
        "unverified": 1,
        "blocked": 0,
        "contacts": 1,
        "events": 1,
        "reminders_sent_30_days": 0,
    }


def test_unknown_user_is_404(boss):
    assert boss.get("/admin/users/999").status_code == 404
    assert boss.post("/admin/users/999/block").status_code == 404


# ---------------------------------------------------------------- block, unblock, delete


def test_block_and_unblock(boss, dana, db):
    target = user_id(db, DANA["email"])

    response = boss.post(f"/admin/users/{target}/block")
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert dana.get("/users/me").status_code == 401  # logged out at once
    login = dana.post("/auth/login", json={"email": DANA["email"], "password": DANA["password"]})
    assert login.status_code == 403
    assert boss.get("/admin/users", params={"status": "blocked"}).json()["total"] == 1

    assert boss.post(f"/admin/users/{target}/unblock").json()["is_active"] is True
    login = dana.post("/auth/login", json={"email": DANA["email"], "password": DANA["password"]})
    assert login.status_code == 200

    actions = [e["action"] for e in boss.get("/admin/audit").json()["items"]]
    assert actions == ["unblock", "block"]  # newest first


def test_admin_cannot_block_or_delete_self_or_another_admin(boss, db):
    me = user_id(db, BOSS["email"])
    assert boss.post(f"/admin/users/{me}/block").status_code == 400
    assert boss.request("DELETE", f"/admin/users/{me}", json={"confirm_email": BOSS["email"]}).status_code == 400

    with TestClient(app) as other:
        other.outbox = boss.outbox
        signup(other, {**DANA, "email": "other-admin@example.com"})
    other_admin = user_id(db, "other-admin@example.com")
    assert boss.post(f"/admin/users/{other_admin}/block").status_code == 400


def test_delete_needs_the_email_and_removes_everything(boss, dana, db):
    target = user_id(db, DANA["email"])
    wrong = boss.request("DELETE", f"/admin/users/{target}", json={"confirm_email": "someone@example.com"})
    assert wrong.status_code == 400
    assert db.get(User, target) is not None

    response = boss.request("DELETE", f"/admin/users/{target}", json={"confirm_email": "DANA@example.com"})
    assert response.status_code == 204
    db.expire_all()
    assert db.get(User, target) is None
    assert db.scalar(select(func.count()).select_from(Contact)) == 0
    assert dana.get("/users/me").status_code == 401

    [entry] = boss.get("/admin/audit").json()["items"]
    assert (entry["action"], entry["target_email"], entry["admin_email"]) == ("delete", DANA["email"], BOSS["email"])


# ---------------------------------------------------------------- emails


def test_resend_verification(boss, client, db, outbox):
    client.post("/auth/register", json=YOSSI)
    target = user_id(db, YOSSI["email"])
    first = outbox.last_token(YOSSI["email"])

    assert boss.post(f"/admin/users/{target}/resend-verification").status_code == 204
    assert outbox.last_token(YOSSI["email"]) != first
    assert db.scalar(select(func.count()).select_from(AdminAuditLog)) == 1

    me = user_id(db, BOSS["email"])
    assert boss.post(f"/admin/users/{me}/resend-verification").status_code == 400  # already verified


def test_send_reset_link(boss, dana, db, outbox):
    target = user_id(db, DANA["email"])
    assert boss.post(f"/admin/users/{target}/send-reset").status_code == 204
    email = outbox.to(DANA["email"])[-1]
    assert email.subject == "איפוס סיסמה"

    boss.post(f"/admin/users/{target}/block")
    assert boss.post(f"/admin/users/{target}/send-reset").status_code == 400
