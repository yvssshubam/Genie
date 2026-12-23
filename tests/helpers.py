"""Small helpers shared by the tests."""

import ipaddress
import random
import uuid

from fastapi.testclient import TestClient

from app.main import app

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
    body = {"diet": "veg", "city": "Bengaluru", "address_text": "12 MG Road"}
    return browser.post("/api/profile/setup", json=body | changes)
