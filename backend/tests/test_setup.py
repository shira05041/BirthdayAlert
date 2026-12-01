"""Checks that the development environment is set up correctly."""

import importlib


def test_app_package_imports():
    assert importlib.import_module("app") is not None


def test_dependencies_installed():
    for name in ["fastapi", "sqlalchemy", "alembic", "pyluach", "argon2", "jwt"]:
        importlib.import_module(name)


def test_israel_timezone_available():
    from zoneinfo import ZoneInfo

    assert ZoneInfo("Asia/Jerusalem") is not None
