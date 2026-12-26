"""The website, /healthz and /mcp must all work from one app."""

import json
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.db import session
from app.main import add_website
from tests.helpers import Assistant, eval_token, new_email


def test_healthz(server):
    response = server.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz(server):
    response = server.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_says_when_the_database_is_away(server, monkeypatch):
    # Nothing listens on port 1.
    broken = create_engine("postgresql+psycopg://user:secret-pw@127.0.0.1:1/twiggy")
    monkeypatch.setattr(session, "get_engine", lambda: broken)
    response = server.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "database not ready"}
    assert server.get("/healthz").status_code == 200


FIRST_PAGE = """
import json, sys
from fastapi.testclient import TestClient
from app.main import app

browser = TestClient(app, base_url="https://localhost:8000")
browser.headers["Origin"] = "http://localhost:5173"
browser.post("/api/signup", json={"email": sys.argv[1], "password": "a long password 1"})
rules = {"name": "Asha", "diet": "veg", "city": "Bengaluru"}
browser.post("/api/profile/setup", json=rules)
paths = ["/api/choices", "/api/me", "/api/menu", "/api/chat", "/api/cart", "/api/orders/updates"]
answers = [browser.get(path).status_code for path in paths]
slow = [name for name in ("pydantic_ai", "google.genai", "groq") if name in sys.modules]
print(json.dumps([answers, slow]))
"""


def test_the_first_page_loads_no_ai_library(seeded):
    """They take more than a second. A new copy of the app loads them for the first message only."""
    done = subprocess.run(
        [sys.executable, "-c", FIRST_PAGE, new_email()],
        cwd=Path(__file__).parent.parent,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [[200] * 6, []]


def test_connections_work_with_a_pooled_address(seeded):
    """Behind Neon's pooler, the next query may reach another server connection."""
    with seeded.connect() as connection:
        assert connection.connection.driver_connection.prepare_threshold is None


def test_mcp_get_is_refused(server):
    """A client must not be able to hold a stream open."""
    headers = Assistant(server, eval_token()).headers
    assert server.get("/mcp", headers=headers).status_code == 405


def test_mcp_refuses_an_unknown_hostname(server):
    assistant = Assistant(server, eval_token())
    assistant.headers["Host"] = "evil.example"
    assert assistant.send("tools/list").status_code == 421


def test_website_does_not_hide_the_other_paths(tmp_path):
    (tmp_path / "index.html").write_text("<h1>Twiggy</h1>")
    site = FastAPI()
    site.get("/healthz")(lambda: {"status": "ok"})
    add_website(site, tmp_path)

    with TestClient(site) as test_client:
        assert "Twiggy" in test_client.get("/").text
        assert test_client.get("/healthz").json() == {"status": "ok"}
