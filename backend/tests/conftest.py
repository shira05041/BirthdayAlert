"""Shared test fixtures: an in-memory database and an API test client."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (registers all models on Base.metadata)
from app.database import Base, get_db, make_engine
from app.main import app
from app.notifications import get_mailer
from app.rate_limit import ALL_LIMITERS
from tests.helpers import Outbox


@pytest.fixture(autouse=True)
def reset_rate_limits() -> Iterator[None]:
    yield
    for limiter in ALL_LIMITERS:
        limiter.reset()


@pytest.fixture(autouse=True)
def outbox() -> Iterator[Outbox]:
    """Account emails go here, never to a real mail server."""
    box = Outbox()
    app.dependency_overrides[get_mailer] = lambda: box
    yield box
    app.dependency_overrides.pop(get_mailer, None)


@pytest.fixture
def engine():
    # StaticPool keeps one connection, so the in-memory database survives between sessions
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine) -> Iterator[Session]:
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(engine, outbox) -> Iterator[TestClient]:
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.outbox = outbox
        yield test_client
    app.dependency_overrides.pop(get_db, None)
