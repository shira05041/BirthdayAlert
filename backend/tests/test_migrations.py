"""Checks that the Alembic migrations build exactly the schema defined by the models."""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.database import Base, make_engine

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    return config


def test_migrations_match_models(tmp_path):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    command.upgrade(alembic_config(url), "head")

    engine = make_engine(url)
    with engine.connect() as connection:
        tables = set(inspect(connection).get_table_names())
        assert {"users", "contacts", "events", "reminder_rules", "reminders_sent"} <= tables

        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
        assert diff == [], f"Models changed without a migration: {diff}"
    engine.dispose()


def test_downgrade_removes_tables(tmp_path):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    config = alembic_config(url)
    command.upgrade(config, "head")
    command.downgrade(config, "base")

    engine = make_engine(url)
    with engine.connect() as connection:
        assert inspect(connection).get_table_names() == ["alembic_version"]
    engine.dispose()


def test_existing_users_stay_verified(tmp_path):
    """Users from before email verification keep getting reminders."""
    url = f"sqlite:///{tmp_path / 'test.db'}"
    config = alembic_config(url)
    command.upgrade(config, "d7a3f1c08e21")

    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (email, password_hash, name, send_hour, timezone, default_reminder_days)"
                " VALUES ('old@example.com', 'x', 'Old', 8, 'Asia/Jerusalem', '[1]')"
            )
        )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        verified, active = connection.execute(text("SELECT email_verified_at, is_active FROM users")).one()
    assert verified is not None
    assert active
    engine.dispose()
