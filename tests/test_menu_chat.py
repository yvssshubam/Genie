"""The chat on the open menu: shortcuts without an AI, the Add button, and spoken words."""

import uuid

import pytest

from app.db.models import Dish
from app.db.session import transaction
from tests.helpers import SITE, FakeAI, changed, new_browser, open_chat, set_up, sign_up
from tests.test_cart_changes import cart
from tests.test_chat import DOSA, VADA, add, count_orders, with_preview
from tests.test_waiter import ask, last_search, look, shown, text_of

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

OTHER_PLACE = "D2707"  # not in the restaurant of DOSA and VADA


def send(chat, text: str, how: str):
    cookies = "; ".join(f"{name}={value}" for name, value in chat.browser.cookies.items())
    return chat.server.post(
        "/api/chat",
        json={"conversation_id": chat.id, "text": text, "how": how},
        headers={"Origin": SITE, "Cookie": cookies},
    )


def tap(chat, play, text: str) -> None:
    """A tap on a shortcut. An AI that is asked fails the test: its script is empty."""
    ai = play(FakeAI())
    assert send(chat, text, "tapped").status_code == 200
    assert ai.requests == []


def dishes_on_screen(chat) -> list[Dish]:
    with transaction() as db:
        return [db.get_one(Dish, dish_id) for dish_id in shown(chat)]


def add_button(chat, dish_id: str, **more):
    body = {"conversation_id": chat.id, "dish_id": dish_id} | more
    return chat.browser.post("/api/chat/add", json=body)


# Shortcuts: no AI reads a tap


@pytest.mark.parametrize(
    ("words", "search"),
    [
        ("Something spicy", {"spice_min": 4}),
        ("Something sweet", {"cuisine": "Desserts"}),
        ("Under ₹300", {"max_price": 300}),
        ("Ready in 20 minutes", {"max_eta_minutes": 20}),
        ("South Indian", {"cuisine": "South Indian"}),
        ("Masala Dosa", {"query": "Masala Dosa"}),
    ],
)
def test_a_shortcut_searches_without_an_ai(server, play, words, search):
    chat = open_chat(server)
    tap(chat, play, words)
    assert last_search(chat) == search or shown(chat) == []
    # Also later in a chat, when the first buttons are gone.
    tap(chat, play, "Anything is fine")
    assert len(shown(chat)) == 3
    tap(chat, play, words)
    assert last_search(chat) == search or shown(chat) == []


def test_the_dishes_of_a_shortcut_fit_the_food_rules(server, play):
    chat = open_chat(server, diet="jain", allergies=["dairy"])
    for words in ("Something spicy", "Under ₹300", "Anything is fine", "Paneer Butter Masala"):
        tap(chat, play, words)
        for dish in dishes_on_screen(chat):
            assert dish.jain_friendly and "dairy" not in dish.allergens


def test_a_price_shortcut_is_a_wish_and_not_a_new_budget(server, play):
    chat = open_chat(server, budget=500)
    tap(chat, play, "Under ₹300")
    assert chat.page()["wishes"][0]["label"] == "Under ₹300"
    body = {"conversation_id": chat.id, "name": "max_price"}
    chat.browser.post("/api/chat/remove-wish", json=body)
    assert chat.page()["budget"] == 500


def test_less_spicy_cheaper_and_faster_change_the_list(server, play):
    chat = open_chat(server)
    tap(chat, play, "Something spicy")
    hottest = max(dish.spice_level for dish in dishes_on_screen(chat))
    tap(chat, play, "Less spicy")
    assert all(dish.spice_level < hottest for dish in dishes_on_screen(chat))
    middle = sorted(dish.price for dish in dishes_on_screen(chat))[1]
    tap(chat, play, "Cheaper")
    assert dishes_on_screen(chat)
    assert all(dish.price < middle for dish in dishes_on_screen(chat))
    tap(chat, play, "Faster")
    assert last_search(chat)["prefer"] == "quick"
    assert last_search(chat)["max_price"] == middle - 1  # the other wishes stay


def test_the_same_words_typed_are_read_by_the_ai_as_before(server, play):
    chat = open_chat(server)
    ai = ask(chat, play, "Something spicy", look(spice_min=4))
    assert len(ai.requests) == 1


def test_a_tap_with_unknown_words_goes_to_the_ai(server, play):
    chat = open_chat(server)
    ai = play(FakeAI("Hello."))
    send(chat, "how are you today", "tapped")
    assert len(ai.requests) == 1
    assert send(chat, "Something spicy", "shouted").status_code == 422


# The Add button on Genie's dishes


def test_the_page_knows_the_ids_of_the_dishes(server, play):
    chat = open_chat(server)
    assert chat.page()["offered"] == []
    tap(chat, play, "Something spicy")
    offered = chat.page()["offered"]
    assert [dish["dish_id"] for dish in offered] == shown(chat)
    for number, dish in enumerate(offered, start=1):
        assert f"{number}. {dish['name']}, ₹{dish['price']}." in text_of(chat)


def test_add_puts_an_offered_dish_in_the_cart(server, play):
    chat = open_chat(server)
    tap(chat, play, "Something spicy")
    first = shown(chat)[0]
    answer = add_button(chat, first)
    assert answer.status_code == 200
    assert cart(chat) == {first: 1} == {answer.json()["items"][0]["dish_id"]: 1}
    assert count_orders(chat) == 0
    ask(chat, play, "make it two")
    assert cart(chat) == {first: 2}


def test_add_uses_the_same_checks_as_the_tool(server, play):
    chat = open_chat(server, allergies=["peanut"])
    with transaction() as db:
        peanut = db.query(Dish).filter(Dish.allergens.contains(["peanut"])).first().id
    refused = add_button(chat, peanut)
    assert refused.status_code == 409 and refused.json()["code"] == "DISH_BLOCKED"
    with changed(Dish, DOSA, available=False):
        assert add_button(chat, DOSA).json()["code"] == "DISH_UNAVAILABLE"
    assert cart(chat) == {}


def test_another_restaurant_needs_a_yes(server):
    chat = open_chat(server)
    add_button(chat, DOSA)
    refused = add_button(chat, OTHER_PLACE).json()
    assert refused["code"] == "CART_RESTAURANT_CONFLICT"
    assert refused["cart_restaurant"] and refused["new_restaurant"]
    assert cart(chat) == {DOSA: 1}
    assert add_button(chat, OTHER_PLACE, replace_cart=True).status_code == 200
    assert cart(chat) == {OTHER_PLACE: 1}


def test_add_uses_the_two_of_make_it_two_once(server, play):
    chat = open_chat(server)
    ask(chat, play, "make it two")
    tap(chat, play, "Something spicy")
    first = shown(chat)[0]
    add_button(chat, first)
    assert cart(chat) == {first: 2}
    add_button(chat, first)
    assert cart(chat) == {first: 3}


def test_add_on_a_dish_offered_for_a_swap_takes_the_old_ones_place(server, play):
    chat = open_chat(server)
    add_button(chat, DOSA)
    add_button(chat, DOSA)
    ask(chat, play, "swap it for something less spicy", look(last="change", spice_max=3))
    page = chat.page()
    assert page["swaps"] == DOSA and page["offered"]
    new = page["offered"][0]["dish_id"]
    assert add_button(chat, new).status_code == 200
    assert cart(chat) == {new: 2}
    assert chat.page()["swaps"] is None


def test_an_old_preview_is_closed_by_add(server, play):
    chat = open_chat(server)
    with_preview(chat, play)
    message = chat.last()["id"]
    add_button(chat, VADA)
    assert chat.confirm(message).json()["code"] == "CART_CHANGED"
    assert count_orders(chat) == 0


def test_add_belongs_to_the_persons_own_chat(server):
    chat, other = open_chat(server), open_chat(server)
    body = {"conversation_id": chat.id, "dish_id": DOSA}
    assert other.browser.post("/api/chat/add", json=body).status_code == 404
    body["conversation_id"] = str(uuid.uuid4())
    assert chat.browser.post("/api/chat/add", json=body).status_code == 404
    evil = new_browser(origin="https://evil.example")
    assert evil.post("/api/chat/add", json=body).status_code == 403
    assert cart(chat) == cart(other) == {}


# Spoken words


def test_a_spoken_yes_never_places_an_order(server, play):
    chat = open_chat(server)
    with_preview(chat, play)
    preview = chat.last()["preview_id"]
    play(FakeAI())
    send(chat, "yes", "spoken")
    assert count_orders(chat) == 0
    assert "tap" in text_of(chat) and chat.last()["preview_id"] == preview
    chat.say("yes")  # typed: this works as before
    assert count_orders(chat) == 1


def test_a_spoken_yes_to_the_second_question_does_not_order_either(server, play):
    chat = open_chat(server, budget=100)
    with_preview(chat, play)
    chat.confirm(chat.last()["id"])
    assert chat.last()["asks_again"]
    send(chat, "yes please", "spoken")
    assert count_orders(chat) == 0 and chat.last()["asks_again"]
    chat.confirm(chat.last()["id"])
    assert count_orders(chat) == 1


def test_other_spoken_words_work_like_typed_ones(server, play):
    chat = open_chat(server)
    ai = play(FakeAI([add()]))
    send(chat, "a mysore masala dosa please", "spoken")
    assert len(ai.requests) == 1 and cart(chat) == {DOSA: 1}


# What the page says when no AI can answer


def test_the_page_knows_why_no_ai_can_answer(server, play, monkeypatch):
    chat = open_chat(server)
    play(FakeAI())
    assert chat.page()["ai_state"] == "ready"
    play(FakeAI(), daily_limit=1)
    assert chat.page()["ai_state"] == "used_up"
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert chat.page()["ai_state"] == "no_key"


# Plus and minus on the website


def test_plus_and_minus_set_the_number(browser):
    browser.post("/api/cart/add", json={"dish_id": DOSA})

    def set_to(quantity, dish_id=DOSA):
        body = {"dish_id": dish_id, "quantity": quantity}
        return browser.post("/api/cart/quantity", json=body)

    assert set_to(3).json()["item_count"] == 3
    assert set_to(2).json()["item_count"] == 2
    assert set_to(0).json()["items"] == []
    assert set_to(0).json()["code"] == "DISH_NOT_IN_CART"
    assert set_to(51).status_code == set_to(-1).status_code == 422
    assert set_to(1, OTHER_PLACE).status_code == 200
    assert set_to(1).json()["code"] == "CART_RESTAURANT_CONFLICT"


def test_plus_never_brings_in_a_blocked_dish(seeded):
    browser = new_browser()
    sign_up(browser)
    set_up(browser, allergies=["peanut"])
    with transaction() as db:
        peanut = db.query(Dish).filter(Dish.allergens.contains(["peanut"])).first().id
    refused = browser.post("/api/cart/quantity", json={"dish_id": peanut, "quantity": 1})
    assert refused.json()["code"] == "DISH_BLOCKED"


def test_add_can_bring_several_at_once(browser):
    body = {"dish_id": DOSA, "quantity": 3}
    assert browser.post("/api/cart/add", json=body).json()["item_count"] == 3
    assert browser.post("/api/cart/add", json=body | {"quantity": 0}).status_code == 422
