"""Shared test setup.

Loads backend/.env.test before anything imports `app`: app.config reads its settings
and app.database creates the engine at import time, so the test database URL must be
in the environment first. Variables already set in the shell (e.g. in CI) win.

Fixtures for API tests (pure unit tests need none of them):
    client          TestClient for the app, with get_db overridden to the test's session
    db_session      the session the API uses, to set up or check data; rolled back after each test
    create_user     registers and logs in a user, returns auth headers
    auth_headers    headers for one logged-in user

Fixtures for endpoint-logic tests that stub authentication (see AuthClient):
    db              alias of db_session, to set up data through the models directly
    alice, bob      throwaway users inserted straight into the database
    seeded_db       a db with the real seed loaded, for tests that read reference data
"""

import itertools
import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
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
def db_engine(migrated_database: str) -> Iterator[Engine]:
    """An engine made by the tests from the checked test URL, not the app's own engine."""
    engine = create_engine(migrated_database, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def empty_database(db_engine: Engine) -> None:
    """Empty every table once per run, in case an older run left data behind.

    Tests themselves never leave data: see db_session. alembic_version isn't
    a model table, so the migration state is kept.
    """
    from app.models import Base

    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with db_engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db_session(db_engine: Engine, empty_database: None) -> Iterator[Session]:
    """One session per test, inside a transaction that is rolled back after the test.

    The API uses this same session (see client), so the test sees what requests
    wrote and vice versa. With join_transaction_mode="create_savepoint", a commit()
    in a route only releases a savepoint and a rollback() only undoes back to one;
    the outer transaction is never committed, so every test starts empty.
    IDs still grow between tests (Postgres sequences ignore rollback): don't assert on them.
    """
    connection = db_engine.connect()
    transaction = connection.begin()
    # Same options as app.database.SessionLocal.
    session = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """Calls the API in-process, with get_db overridden to the test's db_session.

    Requests run inside the test's transaction, so their commits are undone after
    the test. The override is removed after the test.
    """
    from app.database import get_db
    from app.main import app

    def override_get_db() -> Iterator[Session]:
        # Not closed here: the session lives for the whole test, across requests.
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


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


# --- Endpoint-logic tests that stub authentication ---
#
# AuthClient acts as a user without going through login, so a test can make several users and
# switch between them (one user not seeing another's data). Use `client` + `auth_headers` instead
# for tests of the auth stack itself (login, tokens, "login required").


class AuthClient:
    """A TestClient acting as `as_user`; set `client.as_user` to switch mid-test.

    Overrides get_current_user (and get_db, to the test's session), so it skips login.
    """

    def __init__(self, session: Session, user: object) -> None:
        from app.database import get_db
        from app.dependencies import get_current_user
        from app.main import app

        self.as_user = user
        self._app = app
        app.dependency_overrides[get_db] = lambda: session
        app.dependency_overrides[get_current_user] = lambda: self.as_user
        self.http = TestClient(app)

    def __getattr__(self, name: str):  # delegate .get/.post/... to the TestClient
        return getattr(self.http, name)

    def close(self) -> None:
        self._app.dependency_overrides.clear()


def make_user(session: Session) -> object:
    """Insert a throwaway user straight into the database (no password that can log in)."""
    from app.models import User

    user = User(email=f"{uuid.uuid4()}@example.invalid", password_hash="x", display_name="test")
    session.add(user)
    session.flush()
    return user


@pytest.fixture
def db(db_session: Session) -> Session:
    """Alias of db_session, for endpoint tests that set up data through the models directly."""
    return db_session


@pytest.fixture
def alice(db: Session) -> object:
    return make_user(db)


@pytest.fixture
def bob(db: Session) -> object:
    return make_user(db)


@pytest.fixture(scope="session")
def seeded_database(db_engine: Engine, empty_database: None) -> None:
    """Load the real seed (ingredients and recipes) once, for tests that read reference data.

    empty_database truncates first, so the seed is a clean copy. Tests that make their own data
    don't depend on this and run against empty tables. The seed is committed, so each test's
    rolled-back transaction still sees it.
    """
    from app.seed.__main__ import load, seed_ingredients, seed_recipes
    from app.seed.schema import IngredientSeed, RecipeSeed

    with Session(db_engine) as session:
        ingredients = seed_ingredients(session, load("ingredients.json", IngredientSeed))
        seed_recipes(session, load("recipes.json", RecipeSeed), ingredients)
        session.commit()


@pytest.fixture
def seeded_db(db_session: Session, seeded_database: None) -> Session:
    """Like db, but with the seed loaded: for endpoint tests that read real ingredients/recipes."""
    return db_session
