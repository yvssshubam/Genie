"""The "New chat" button. It ends what was said in the chat, and keeps the food rules, the cart and
the orders."""

import pytest

from app.db.session import transaction
from app.services.cart import add_to_cart
from tests.helpers import (
    Assistant,
    new_browser,
    only_version,
    open_chat,
    set_up,
    sign_up,
    user_id_of,
)
from tests.test_chat import DOSA, add, count_orders
from tests.test_chat_allergies import offers, saved
from tests.test_chat_wishes import tags
from tests.test_profile import save_rules
from tests.test_waiter import ask, look, shown

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")


def cart_of(chat) -> list[tuple[str, int]]:
    items = chat.browser.get("/api/cart").json()["items"]
    return [(one["dish_id"], one["quantity"]) for one in items]


def test_it_clears_what_was_said(server, play):
    chat = open_chat(server, budget=900, allergies=["soy"])
    wishes = {"spice_min": 2, "max_price": 300, "max_eta_minutes": 60, "cuisine": "Street Food"}
    words = "spicy street food under 300 in 60 minutes, no peanuts"
    ask(chat, play, words, look(**wishes))
    assert len(tags(chat)) == 4 and saved(chat) == ["peanut"]
    assert chat.page()["allergy_question"] == ["peanut"]
    before = chat.browser.get("/api/me").json()["profile"]
    chat.new()
    page = chat.page()
    assert page["messages"] == page["wishes"] == page["offered"] == page["allergy_question"] == []
    assert (page["budget"], page["is_chat_budget"]) == (900, False)
    assert saved(chat) == [] and chat.browser.get("/api/me").json()["profile"] == before
    ask(chat, play, "a snack", look(cuisine="Street Food"))
    assert shown(chat) and offers(chat, "peanut") and not offers(chat, "soy")


def test_the_cart_and_the_orders_stay(server, play):
    chat = open_chat(server)
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    chat.say("yes")
    with transaction() as db:
        add_to_cart(db, user_id_of(chat.browser), DOSA, 2)
    chat.new()
    assert cart_of(chat) == [(DOSA, 2)] and count_orders(chat) == 1


def test_an_order_that_waits_for_its_yes_is_cancelled(server, play):
    chat = open_chat(server)
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    card = chat.last()
    assert card["preview_id"]
    chat.new()
    assert cart_of(chat) == [(DOSA, 1)]
    answer = chat.browser.post("/api/chat/confirm", json={"message_id": card["id"]})
    assert (answer.status_code, answer.json()["code"]) == (409, "CART_CHANGED")
    answer = chat.browser.post(f"/api/previews/{card['preview_id']}/approve")
    assert answer.status_code == 409
    assert count_orders(chat) == 0


def test_a_dish_in_the_cart_is_checked_against_the_food_rules_again(server, play):
    chat = open_chat(server, diet="nonveg")
    with only_version("D2701"):
        ask(chat, play, "bhel puri", [add("D2701")])
    chat.new()
    assert cart_of(chat) == [("D2701", 1)]
    assert save_rules(chat.browser, diet="nonveg", allergies=["peanut"]).status_code == 200
    answer = chat.browser.post("/api/previews")
    assert (answer.status_code, answer.json()["code"]) == (409, "DISH_BLOCKED")


def test_the_first_visit_cancels_nothing(server):
    """An order from Claude can wait for its approval while the person has no chat yet."""
    browser = new_browser()
    sign_up(browser)
    set_up(browser)
    key = browser.post("/api/keys").json()["key"]
    claude = Assistant(server, key)
    claude.call("add_to_cart", dish_id=DOSA, quantity=1)
    preview = claude.call("preview_order")["confirmation_id"]
    assert browser.get("/api/chat").json()["messages"] == []
    assert browser.get(f"/api/previews/{preview}").json()["problem"] is None
