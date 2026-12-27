"""Points every test at the local twiggy_test database, before any test runs."""

import os
import uuid

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pydantic_ai import models
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import make_url
from sqlalchemy.orm import Session

from app.config import database_url
from app.db.guard import check_test_database
from app.db.session import get_engine
from app.genie import agent
from app.main import app
from app.seed import seed
from app.services import accounts, weather
from tests.helpers import FakeAI, new_browser, only_version, set_up, sign_up

try:
    # Same server and login as DATABASE_URL, but always the twiggy_test database.
    TEST_URL = make_url(database_url()).set(database="twiggy_test")
    check_test_database(TEST_URL)
except RuntimeError as error:
    pytest.exit(f"Tests stopped: {error}", returncode=1)

os.environ["DATABASE_URL"] = TEST_URL.render_as_string(hide_password=False)


# No test may call a real AI: it would use up the free quota. A fake AI is still allowed.
models.ALLOW_MODEL_REQUESTS = False
for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "AI_PROVIDER_ORDER", "GNANI_API_KEY"):
    os.environ[name] = ""


# And no test asks the real weather service.
os.environ["PRETEND_WEATHER"] = ""
weather.TRANSPORT = httpx2.MockTransport(lambda request: httpx2.Response(503))


# The real password hash is slow on purpose, and most tests sign somebody up.
QUICK_HASH = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=8, parallelism=1),))


@pytest.fixture(autouse=True)
def quick_passwords(request, monkeypatch):
    """The tests of the login itself keep the real one."""
    if request.module.__name__ != "tests.test_login":
        monkeypatch.setattr(accounts, "password_hash", QUICK_HASH)


@pytest.fixture(scope="session")
def seeded():
    """twiggy_test with the newest tables and the dataset loaded."""
    engine = get_engine()
    check_test_database(engine.url)
    command.upgrade(Config("alembic.ini"), "head")
    seed(engine)
    return engine


@pytest.fixture
def db(seeded):
    """Changes made in a test are never saved."""
    with Session(seeded) as session:
        yield session
        session.rollback()


@pytest.fixture
def browser(seeded):
    """A logged-in person with a finished profile. What they do is saved."""
    browser = new_browser()
    assert sign_up(browser).status_code == 201
    assert set_up(browser).status_code == 201
    return browser


@pytest.fixture(scope="session")
def server(seeded):
    """The whole app with its MCP server running. The SDK can start it only once per test run."""
    with TestClient(app, base_url="http://localhost:8000") as client:
        yield client


@pytest.fixture
def play(monkeypatch):
    """play(ai) puts fake AIs in the place of the real ones, in their order."""
    monkeypatch.setenv("GEMINI_API_KEY", "not a real key")

    def start(*ais: FakeAI, daily_limit=1000) -> FakeAI:
        names = {f"fake-{uuid.uuid4().hex}": ai for ai in ais}
        order = ",".join(f"google:{name}={daily_limit}" for name in names)
        monkeypatch.setenv("AI_PROVIDER_ORDER", order)

        def make_model(choice):
            return FunctionModel(stream_function=names[choice.model].answer)

        monkeypatch.setattr(agent, "make_model", make_model)
        return ais[0]

    return start


@pytest.fixture
def one_version(server):
    """Chaat Hub 1 has only our Mysore Masala Dosa and our Medu Vada, so naming one is enough."""
    with only_version("D0001", "D0006"):
        yield
