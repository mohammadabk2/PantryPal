"""Shared test setup.

Loads backend/.env.test before anything imports `app`: app.config reads its settings
and app.database creates the engine at import time, so the test database URL must be
in the environment first. Variables already set in the shell (e.g. in CI) win.

Fixtures for API tests (pure unit tests need none of them):
    client          TestClient for the app, on an empty test database
    db_session      SQLAlchemy session on the same database, to set up or check data
    create_user     registers and logs in a user, returns auth headers
    auth_headers    headers for one logged-in user
"""

import itertools
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_TEST_FILE = BACKEND_DIR / ".env.test"
load_dotenv(ENV_TEST_FILE, override=False)


def _check_test_database_url(url: str | None) -> str:
    """Return the URL if it points at a test database; raise otherwise.

    The API tests empty tables, so refuse anything that could be the dev database.
    """
    if not url:
        raise pytest.UsageError(
            "DATABASE_URL is not set for the tests. "
            "Copy backend/.env.test.example to backend/.env.test."
        )
    database = make_url(url).database or ""
    if not database.endswith("_test"):
        raise pytest.UsageError(
            f"Refusing to run API tests against database {database!r}: "
            "its name must end with '_test'. Check DATABASE_URL in backend/.env.test."
        )
    return url


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """The test database URL, checked to be safe to wipe.

    Every fixture that touches the database must depend on this one. Pure unit
    tests don't, so they still run without a test database.
    """
    return _check_test_database_url(os.environ.get("DATABASE_URL"))


@pytest.fixture(scope="session")
def migrated_database(test_database_url: str) -> str:
    """Bring the test database to the same schema as dev: `alembic upgrade head`.

    Runs once per test session. Does nothing when the schema is already current,
    and applies new migrations after a pull, so the tables always match the models.
    """
    from alembic import command
    from alembic.config import Config

    from app.config import settings

    # migrations/env.py migrates settings.database_url, so it must be the checked URL.
    if settings.database_url != test_database_url:
        raise pytest.UsageError(
            "app.config loaded a different DATABASE_URL than the test one. "
            "Was `app` imported before tests/conftest.py loaded backend/.env.test?"
        )
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    return test_database_url


@pytest.fixture(scope="session")
def db_engine(migrated_database: str) -> Engine:
    """The app's own engine, which points at the migrated test database."""
    from app.database import engine

    return engine


@pytest.fixture
def clean_db(db_engine: Engine) -> None:
    """Empty every table before the test, so each test starts from nothing.

    Cleaning before (not after) also recovers from a run that crashed halfway.
    alembic_version isn't a model table, so the migration state is kept.
    """
    from app.models import Base

    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with db_engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db_session(clean_db: None) -> Iterator[Session]:
    """A session on the test database, to add data before a request or check it after."""
    from app.database import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture
def client(clean_db: None) -> Iterator[TestClient]:
    """Calls the API in-process. Requests use the app's real get_db, so they commit to the test database."""
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


TEST_PASSWORD = "test-password-123"


@pytest.fixture
def create_user(client: TestClient) -> Callable[..., dict[str, str]]:
    """Register and log in a new user through the API; returns their auth headers.

    Call it more than once for several users, e.g. to check that one user
    can't see another's pantry: create_user() and create_user(email="b@example.com").
    """
    counter = itertools.count(1)

    def _create_user(email: str | None = None, password: str = TEST_PASSWORD, **fields) -> dict[str, str]:
        email = email or f"user{next(counter)}@example.com"
        body = {"email": email, "password": password, "display_name": "Test User", **fields}
        response = client.post("/api/auth/register", json=body)
        assert response.status_code == 201, response.text
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _create_user


@pytest.fixture
def auth_headers(create_user: Callable[..., dict[str, str]]) -> dict[str, str]:
    """Auth headers for one logged-in user: client.get(url, headers=auth_headers)."""
    return create_user()
