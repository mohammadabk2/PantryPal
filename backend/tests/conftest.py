"""Shared test setup.

Loads backend/.env.test before anything imports `app`: app.config reads its settings
and app.database creates the engine at import time, so the test database URL must be
in the environment first. Variables already set in the shell (e.g. in CI) win.
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

ENV_TEST_FILE = Path(__file__).resolve().parent.parent / ".env.test"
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
