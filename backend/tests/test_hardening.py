"""General hardening: production settings, API docs, security headers and cross-site requests."""

import pytest
from pydantic import ValidationError

from app.config import DEV_SECRET_KEY, Settings
from tests.test_deploy import site_client  # noqa: F401  (fixture)

DANA = {"email": "dana@example.com", "password": "secret-pass-1", "name": "Dana"}


# ---------------------------------------------------------------- production settings


def test_production_refuses_the_dev_secret_key():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, environment="production")
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, environment="production", secret_key="too-short")


def test_production_accepts_a_strong_secret_key():
    settings = Settings(_env_file=None, environment="production", secret_key="x" * 40)
    assert settings.is_production


def test_app_url_falls_back_to_render_external_url(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://alerts.onrender.com")
    assert Settings(_env_file=None).app_url == "https://alerts.onrender.com"
    monkeypatch.setenv("APP_URL", "https://alerts.example")
    assert Settings(_env_file=None).app_url == "https://alerts.example"


def test_development_allows_the_dev_secret_key():
    settings = Settings(_env_file=None)
    assert settings.secret_key == DEV_SECRET_KEY
    assert not settings.is_production


def test_api_docs_are_off_in_production(monkeypatch):
    import importlib

    from app import config, main

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    config.get_settings.cache_clear()
    try:
        production = importlib.reload(main).app
        assert production.docs_url is None
        assert production.openapi_url is None
    finally:
        monkeypatch.delenv("ENVIRONMENT")
        monkeypatch.delenv("SECRET_KEY")
        config.get_settings.cache_clear()
        importlib.reload(main)


# ---------------------------------------------------------------- security headers


def test_site_sends_security_headers(site_client):  # noqa: F811
    for path in ("/", "/api/health", "/contacts"):
        headers = site_client.get(path).headers
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert "max-age" in headers["strict-transport-security"]
        assert "frame-ancestors 'none'" in headers["content-security-policy"]


# ---------------------------------------------------------------- cross-site requests


def test_cross_site_post_is_blocked(client):
    response = client.post("/auth/register", json=DANA, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


def test_same_site_post_is_allowed(client):
    # TestClient sends Host: testserver
    response = client.post("/auth/register", json=DANA, headers={"Origin": "http://testserver"})
    assert response.status_code == 202


def test_forwarded_host_is_accepted(client):
    response = client.post(
        "/auth/register",
        json=DANA,
        headers={"Origin": "https://alerts.example", "X-Forwarded-Host": "alerts.example"},
    )
    assert response.status_code == 202


def test_cross_site_get_is_not_blocked(client):
    response = client.get("/health", headers={"Origin": "https://evil.example"})
    assert response.status_code == 200
