"""The website, /healthz and /mcp must all work from one app."""

import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import add_website, app

MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


def mcp_request(method: str, params: dict | None = None) -> dict:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


@pytest.fixture(scope="module")
def client():
    # "with" runs the app's lifespan, which starts the MCP server.
    with TestClient(app, base_url="http://localhost:8000") as test_client:
        yield test_client


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_mcp_lists_only_ping(client):
    response = client.post("/mcp", json=mcp_request("tools/list"), headers=MCP_HEADERS)
    assert response.status_code == 200
    tools = response.json()["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["ping"]


def test_mcp_ping_answers(client):
    body = mcp_request("tools/call", {"name": "ping", "arguments": {}})
    response = client.post("/mcp", json=body, headers=MCP_HEADERS)
    assert response.json()["result"]["content"][0]["text"] == "pong"


def test_mcp_get_is_refused(client):
    """A client must not be able to hold a stream open."""
    assert client.get("/mcp", headers=MCP_HEADERS).status_code == 405


def test_mcp_refuses_an_unknown_hostname(client):
    headers = {**MCP_HEADERS, "Host": "evil.example"}
    response = client.post("/mcp", json=mcp_request("tools/list"), headers=headers)
    assert response.status_code == 421


def test_website_does_not_hide_the_other_paths(tmp_path):
    (tmp_path / "index.html").write_text("<h1>Twiggy</h1>")
    site = FastAPI()
    site.get("/healthz")(lambda: {"status": "ok"})
    add_website(site, tmp_path)

    with TestClient(site) as test_client:
        assert "Twiggy" in test_client.get("/").text
        assert test_client.get("/healthz").json() == {"status": "ok"}


def test_stream_sends_five_lines_slowly(client):
    start = time.monotonic()
    text = client.get("/api/stream-test").text
    assert [line for line in text.splitlines() if line] == [
        f"data: line {number} of 5" for number in range(1, 6)
    ]
    assert time.monotonic() - start >= 4
