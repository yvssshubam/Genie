"""Small helpers shared by the tests."""

import asyncio
import ipaddress
import json
import random
import uuid
from contextlib import contextmanager

from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessagesTypeAdapter
from pydantic_ai.models.function import DeltaToolCall
from sqlalchemy import select, update

from app.db.models import Dish, Profile, User
from app.db.session import transaction
from app.main import app
from app.policy.location import CITY_POINTS
from app.policy.safety import base_name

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


@contextmanager
def only_version(*dish_ids: str):
    """The restaurant has no other version of these dishes. A named dish with several versions is
    never added at once: Genie asks which one."""
    with transaction() as db:
        others = []
        for dish_id in dish_ids:
            dish = db.get_one(Dish, dish_id)
            same = select(Dish).where(Dish.restaurant_id == dish.restaurant_id, Dish.available)
            others += [
                one.id
                for one in db.scalars(same)
                if base_name(one.name) == base_name(dish.name) and one.id not in dish_ids
            ]
        db.execute(update(Dish).where(Dish.id.in_(others)).values(available=False))
    try:
        yield
    finally:
        with transaction() as db:
            db.execute(update(Dish).where(Dish.id.in_(others)).values(available=True))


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


# Chatting with Genie

# The question under an order of D0001, our dish in most tests
ONE_DOSA = "Shall I order 1 Mysore Masala Dosa from Chaat Hub 1 for ₹343?"
TWO_DOSAS = "Shall I order 2 Mysore Masala Dosa from Chaat Hub 1 for ₹686?"


class FakeAI:
    """Plays an AI from a script: each entry is one answer. No quota is used.

    An entry is a text, or a list of tool calls: [("add_to_cart", {"dish_id": "D0001"})].
    A list can hold a text too: the AI says it together with the calls.
    """

    def __init__(self, *script, wait_first=0, wait_between=0) -> None:
        self.script = list(script)
        self.wait_first = wait_first  # seconds before the first part of each answer
        self.wait_between = wait_between  # seconds between two words
        self.requests = []  # every message list that was sent to the AI
        self.tools = []  # the names of the tools it could use
        self.schemas = {}
        self.instructions = ""

    async def answer(self, messages, info):
        self.requests.append(messages)
        self.tools = [tool.name for tool in info.function_tools]
        self.schemas = {tool.name: tool.parameters_json_schema for tool in info.function_tools}
        self.instructions = info.instructions or ""
        entry = self.script.pop(0)
        await asyncio.sleep(self.wait_first)
        if isinstance(entry, Exception):
            raise entry
        if isinstance(entry, str):
            for word in entry.split(" "):
                yield word + " "
                await asyncio.sleep(self.wait_between)
            return
        for index, one in enumerate(entry):
            if isinstance(one, str):
                yield one
                continue
            tool, arguments = one
            yield {
                index: DeltaToolCall(
                    name=tool, json_args=json.dumps(arguments), tool_call_id=uuid.uuid4().hex
                )
            }

    def everything_sent(self) -> str:
        return self.instructions + "".join(
            ModelMessagesTypeAdapter.dump_json(one).decode() for one in self.requests
        )


class Chat:
    """One logged-in browser with the chat page open."""

    def __init__(self, server: TestClient, browser: TestClient) -> None:
        self.server = server
        self.browser = browser
        self.id = self.page()["conversation_id"]

    def page(self) -> dict:
        return self.browser.get("/api/chat").json()

    def new(self) -> None:
        self.id = self.browser.post("/api/chat/new").json()["conversation_id"]

    def send(self, text: str):
        # Through `server`, because Genie calls /mcp, and only there it is running.
        cookies = "; ".join(f"{name}={value}" for name, value in self.browser.cookies.items())
        return self.server.post(
            "/api/chat",
            json={"conversation_id": self.id, "text": text},
            headers={"Origin": SITE, "Cookie": cookies},
        )

    def say(self, text: str) -> str:
        """Sends a message and gives back everything the browser received."""
        response = self.send(text)
        assert response.status_code == 200, response.text
        assert response.text.endswith("data: [DONE]\n\n")
        return response.text

    def messages(self) -> list[dict]:
        return self.page()["messages"]

    def last(self) -> dict:
        return self.messages()[-1]

    def confirm(self, message_id: int):
        return self.browser.post("/api/chat/confirm", json={"message_id": message_id})

    def orders(self) -> list[dict]:
        """The "Order placed" messages."""
        return [one for one in self.messages() if one["role"] == "order"]


def open_chat(server, **profile) -> Chat:
    browser = new_browser()
    sign_up(browser)
    assert set_up(browser, **profile).status_code == 201
    return Chat(server, browser)
