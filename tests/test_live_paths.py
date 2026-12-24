"""The website, /healthz and /mcp must all work from one app."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import add_website
from tests.helpers import Assistant, eval_token


def test_healthz(server):
    response = server.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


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
