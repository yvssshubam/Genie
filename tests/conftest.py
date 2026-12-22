"""Points every test at the local twiggy_test database, before any test runs."""

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url

from app.config import database_url
from app.db.guard import check_test_database
from app.db.session import get_engine
from app.seed import seed

try:
    # Same server and login as DATABASE_URL, but always the twiggy_test database.
    TEST_URL = make_url(database_url()).set(database="twiggy_test")
    check_test_database(TEST_URL)
except RuntimeError as error:
    pytest.exit(f"Tests stopped: {error}", returncode=1)

os.environ["DATABASE_URL"] = TEST_URL.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def seeded():
    """twiggy_test with the newest tables and the dataset loaded."""
    engine = get_engine()
    check_test_database(engine.url)
    command.upgrade(Config("alembic.ini"), "head")
    seed(engine)
    return engine
