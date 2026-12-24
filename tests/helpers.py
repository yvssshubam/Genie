"""Small helpers shared by the tests."""

import ipaddress
import json
import random
import uuid
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Profile, User
from app.db.session import transaction
from app.main import app
from app.policy.location import CITY_POINTS

SITE = "http://localhost:5173"
PASSWORD = "correct horse battery"


def new_email() -> str:
    """A new address each time, so tests never meet each other's users."""
    return f"{uuid.uuid4().hex}@example.com"


def new_ip() -> str:
    """A new visitor each time, so tests never use up each other's limits."""
    return str(ipaddress.IPv4Address(random.getrandbits(32)))


def new_browser(ip: str | None = None, origin: str | None = SITE) -> TestClient:
    """A browser with its own cookies. https, because the session cookie is Secure."""
    return TestClient(
        app,
        base_url="https://localhost:8000",
        headers={"Origin": origin} if origin else {},
        client=(ip or new_ip(), 50000),
    )


def sign_up(browser, email=None, password=PASSWORD):
    return browser.post("/api/signup", json={"email": email or new_email(), "password": password})


def set_up(browser, **changes):
    """Fills in "Set up your profile", with allergies skipped unless `changes` says otherwise."""
    body = {"name": "Asha", "diet": "veg", "city": "Bengaluru", "address_text": "12 MG Road"}
    return browser.post("/api/profile/setup", json=body | changes)


def person(
    db, city="Bengaluru", diet="nonveg", allergens=(), others=(), budget=None, address="12 MG Road"
) -> uuid.UUID:
    """A new user with a finished profile."""
    user = User(email=f"{uuid.uuid4().hex}@example.com", password_hash="not used here")
    db.add(user)
    db.flush()
    lat, lng = CITY_POINTS[city]
    db.add(
        Profile(
            user_id=user.id,
            version=1,
            diet=diet,
            allergens=None if allergens is None else list(allergens),
            other_allergies=list(others),
            budget=budget,
            city=city,
            address_text=address,
            lat=lat,
            lng=lng,
            location_source="default",
        )
    )
    db.flush()
    return user.id


def user_id_of(browser) -> uuid.UUID:
    email = browser.get("/api/me").json()["email"]
    with transaction() as db:
        return db.scalar(select(User.id).filter_by(email=email))


@contextmanager
def changed(model, row_id: str, **values):
    """Changes a restaurant or a dish for everyone, as an admin would, and puts it back after."""
    with transaction() as db:
        row = db.get_one(model, row_id)
        old_values = {name: getattr(row, name) for name in values}
        for name, value in values.items():
            setattr(row, name, value)
    try:
        yield
    finally:
        with transaction() as db:
            row = db.get_one(model, row_id)
            for name, value in old_values.items():
                setattr(row, name, value)


# Calling /mcp

MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


def eval_token(diet="nonveg", allergens=(), city="Bengaluru", budget=None) -> str:
    body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
    return new_browser(origin=None).post("/api/eval/token", json=body).json()["token"]


class Assistant:
    """An AI app that calls our tools with one person's token."""

    def __init__(self, server: TestClient, token: str) -> None:
        self.server = server
        self.headers = {**MCP_HEADERS, "Authorization": f"Bearer {token}"}

    def send(self, method: str, **params):
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return self.server.post("/mcp", json=body, headers=self.headers)

    def result(self, tool: str, **arguments) -> dict:
        return self.send("tools/call", name=tool, arguments=arguments).json()["result"]

    def call(self, tool: str, **arguments) -> dict:
        """The answer of a call that must work."""
        result = self.result(tool, **arguments)
        assert not result.get("isError"), result
        assert json.loads(result["content"][0]["text"]) == result["structuredContent"]
        return result["structuredContent"]

    def refused(self, tool: str, **arguments) -> dict:
        """The answer of a call that must fail: always a code, a message and a next step."""
        result = self.result(tool, **arguments)
        assert result.get("isError") is True, result
        error = json.loads(result["content"][0]["text"])
        assert all(error[name] for name in ("code", "message", "next_step"))
        return error

    def preview(self, dish_id: str, quantity: int = 1) -> dict:
        self.call("add_to_cart", dish_id=dish_id, quantity=quantity)
        return self.call("preview_order")
