"""The button "Start over", and the same as words. It ends what was said in the chat, and keeps the
food rules, the cart and the orders."""

import pytest

from app.db.session import transaction
from app.services.cart import add_to_cart
from tests.helpers import (
    SITE,
    Assistant,
    FakeAI,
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


# "Start over" as a message: the same as the button, and no AI reads it


WORDS = ["start over", "new chat", "phir se shuru karo"]


def start_over(chat, play, text: str, how: str = "typed") -> None:
    """No AI may be asked: this one has nothing to say, and counts its calls."""
    ai, old = play(FakeAI()), chat.id
    body = {"conversation_id": old, "text": text, "how": how}
    cookies = "; ".join(f"{name}={value}" for name, value in chat.browser.cookies.items())
    headers = {"Origin": SITE, "Cookie": cookies}
    answer = chat.server.post("/api/chat", json=body, headers=headers)
    assert answer.status_code == 200 and answer.text.endswith("data: [DONE]\n\n")
    assert ai.requests == []
    chat.id = chat.page()["conversation_id"]
    assert chat.id != old


@pytest.mark.parametrize("how", ["typed", "spoken"])
@pytest.mark.parametrize("text", WORDS)
def test_the_words_do_the_same_as_the_button(server, play, text, how):
    seen = []
    for way in ("button", "words"):
        chat = open_chat(server, budget=900, allergies=["soy"])
        wishes = {"spice_min": 2, "max_price": 300, "cuisine": "Street Food"}
        ask(chat, play, "spicy street food under 300, no peanuts", look(**wishes))
        with transaction() as db:
            add_to_cart(db, user_id_of(chat.browser), DOSA, 2)
        assert tags(chat) and saved(chat) == ["peanut"]
        before = chat.browser.get("/api/me").json()["profile"]
        chat.new() if way == "button" else start_over(chat, play, text, how)
        assert chat.browser.get("/api/me").json()["profile"] == before
        assert cart_of(chat) == [(DOSA, 2)] and saved(chat) == []
        page = chat.page()
        assert page["messages"] == page["wishes"] == page["offered"] == []
        assert page["allergy_question"] == [] and page["budget"] == 900
        # Only the language follows the words
        seen.append({**page, "conversation_id": "", "language": ""})
    assert seen[0] == seen[1]


@pytest.mark.parametrize("text", WORDS)
def test_the_words_place_no_order_and_keep_the_cart(server, play, text):
    """An order is open for its yes. As with the button, it can't be placed any more."""
    chat = open_chat(server)
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    card = chat.last()
    assert card["preview_id"]
    start_over(chat, play, text, "spoken")
    assert cart_of(chat) == [(DOSA, 1)] and count_orders(chat) == 0
    assert chat.confirm(card["id"]).json()["code"] == "CART_CHANGED"


def test_an_order_on_its_way_stays_when_the_words_come(server, play):
    chat = open_chat(server)
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    chat.say("yes")
    before = chat.browser.get("/api/orders").json()
    start_over(chat, play, "start over")
    after = chat.browser.get("/api/orders").json()
    ids = [[one["order_id"] for one in orders["orders"]] for orders in (before, after)]
    assert ids[0] == ids[1] and len(ids[0]) == 1 and count_orders(chat) == 1


def test_an_allergy_beside_the_words_still_counts(server, play):
    """Then it is no "start over" alone: the message goes on, and the allergy with it."""
    chat = open_chat(server)
    ask(chat, play, "start over, no peanuts", look(cuisine="Street Food"))
    assert saved(chat) == ["peanut"] and not offers(chat, "peanut")


def test_the_words_never_open_another_persons_chat(server, play):
    mine, other = open_chat(server), open_chat(server)
    play(FakeAI())
    body = {"conversation_id": other.id, "text": "start over"}
    assert mine.browser.post("/api/chat", json=body).status_code == 404
    assert (mine.page()["conversation_id"], other.page()["conversation_id"]) == (mine.id, other.id)


@pytest.mark.parametrize("text", [None, "start over", "new chat"])
def test_the_language_of_the_chat_stays(server, play, text):
    """These words are the same in both languages, so Genie goes on as before."""
    chat = open_chat(server)
    ask(chat, play, "kuch teekha chahiye", look(spice_min=3))
    assert chat.page()["language"] == "hinglish"
    start_over(chat, play, text) if text else chat.new()
    assert chat.page()["language"] == "hinglish"


def test_hinglish_words_give_a_hinglish_chat(server, play):
    chat = open_chat(server)
    ask(chat, play, "I want something spicy", look(spice_min=3))
    start_over(chat, play, "phir se shuru karo")
    assert chat.page()["language"] == "hinglish"
