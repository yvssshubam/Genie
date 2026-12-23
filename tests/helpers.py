"""Small helpers shared by the tests."""

import ipaddress
import random
import uuid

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
    body = {"diet": "veg", "city": "Bengaluru", "address_text": "12 MG Road"}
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
