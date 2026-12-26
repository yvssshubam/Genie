"""What Genie remembers in a long chat: the wishes, their tags on the page, and allergies."""

import pytest

from app.db.models import Dish
from app.db.session import transaction
from app.services import cart
from app.services.chat import open_chat as open_saved_chat
from app.services.chat_rows import add_message
from app.services.chat_state import ChatState, read_state, save_state
from tests.helpers import FakeAI, open_chat, user_id_of
from tests.test_cart_changes import PANEER, put, swap
from tests.test_chat import DOSA, add, count_orders, with_preview
from tests.test_waiter import ask, buttons, last_search, look, shown, text_of

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")


def tags(chat) -> list[str]:
    return [wish["label"] for wish in chat.page()["wishes"]]


def remove(chat, name: str):
    body = {"conversation_id": chat.id, "name": name}
    return chat.browser.post("/api/chat/remove-wish", json=body)


def dishes(chat) -> list[Dish]:
    with transaction() as db:
        return [db.get_one(Dish, dish_id) for dish_id in shown(chat)]


def long_ago(chat) -> None:
    """Saves "no peanuts, mild" and 30 messages after it, straight into the test database."""
    with transaction() as db:
        user_id = user_id_of(chat.browser)
        conversation = open_saved_chat(db, user_id)
        cart.remember_allergies(db, user_id, ["peanuts"])
        add_message(db, conversation.id, "user", "no peanuts, mild")
        save_state(db, conversation, ChatState(last_search={"spice_max": 2}))
        for number in range(15):
            add_message(db, conversation.id, "user", f"Is it raining in city number {number}?")
            add_message(db, conversation.id, "genie", "I only know about food on Twiggy.")


# The record


# What a real AI sent: it took "something" for the name of a dish.
AS_A_NAME = {"last": "new", "query": "something", "spice_max": 2}


@pytest.mark.parametrize("sent", [{"last": "new"}, {"last": "change"}, AS_A_NAME])
def test_a_wish_from_thirty_messages_ago(server, play, sent):
    chat = open_chat(server, diet="veg")
    long_ago(chat)
    ai = ask(chat, play, "suggest something", look(**sent))
    assert "no peanuts, mild" not in ai.everything_sent()  # only in our record
    assert len(shown(chat)) == 3
    assert all(dish.spice_level <= 2 and "peanut" not in dish.allergens for dish in dishes(chat))
    assert "No listed peanut." in text_of(chat)


def test_mild_and_later_spicy(server, play):
    chat = open_chat(server)
    ask(chat, play, "something mild", look(spice_max=2))
    ask(chat, play, "make it spicy", look(last="change", spice_min=4))
    assert last_search(chat) == {"spice_min": 4} and tags(chat) == ["Spicy"]
    assert all(dish.spice_level >= 4 for dish in dishes(chat))


@pytest.mark.parametrize("how", ["typed", "button", "the approval page", "the cart page"])
def test_an_order_ends_the_wishes(server, play, how):
    chat = open_chat(server)
    ask(chat, play, "something under 350", look(max_price=350))
    assert chat.page()["budget"] == 350 and tags(chat) == ["Under ₹350"]
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    message = chat.last()
    if how == "typed":
        chat.say("yes")
    elif how == "button":
        chat.confirm(message["id"])
    else:
        preview_id = message["preview_id"]
        if how == "the cart page":  # a new preview, which this chat has never seen
            preview_id = chat.browser.post("/api/previews").json()["confirmation_id"]
        chat.browser.post(f"/api/previews/{preview_id}/approve")
    assert chat.browser.get("/api/cart").json()["items"] == []
    page = chat.page()
    assert (page["budget"], page["is_chat_budget"], page["wishes"]) == (None, False, [])
    ask(chat, play, "something spicy", look(last="change", spice_min=4))
    assert last_search(chat) == {"spice_min": 4}


def test_a_budget_from_the_box_stays_after_an_order(server, play):
    chat = open_chat(server)
    chat.browser.post("/api/chat/budget", json={"conversation_id": chat.id, "amount": 500})
    with_preview(chat, play)
    chat.say("yes")
    assert count_orders(chat) == 1 and chat.page()["budget"] == 500


def test_an_answer_to_the_budget_question_stays_after_an_order(server, play):
    chat = open_chat(server, budget=200)
    ask(chat, play, "something spicy", look(spice_min=4))
    assert "another limit for this chat" in text_of(chat)
    ask(chat, play, "400", look(last="change", max_price=400))
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    chat.say("yes")
    assert count_orders(chat) == 1 and chat.page()["budget"] == 400


def test_the_make_it_two_ends_with_the_order(server, play):
    chat = open_chat(server)
    ask(chat, play, "make it two")
    put(chat, D0001=1)  # on the website, so the two is still open
    preview_id = chat.browser.post("/api/previews").json()["confirmation_id"]
    chat.browser.post(f"/api/previews/{preview_id}/approve")
    ask(chat, play, "a mysore masala dosa", [add(DOSA)])
    assert chat.browser.get("/api/cart").json()["item_count"] == 1


@pytest.mark.parametrize("wrong", [{"approved": True}, {"comforting": True}, {"spice_max": 9}])
@pytest.mark.parametrize("more", [{}, {"spice_min": 4}])
def test_the_ai_cannot_invent_a_wish(server, play, wrong, more):
    chat = open_chat(server)
    ai = play(FakeAI(look(**{**more, **wrong}), "Sorry."))
    chat.say("something nice")
    assert "INVALID_INPUT" in str(ai.requests[-1])
    with transaction() as db:
        state = read_state(open_saved_chat(db, user_id_of(chat.browser)))
    assert (state.last_search, state.asked) == (None, None)
    assert count_orders(chat) == 0


@pytest.mark.parametrize("more", [{}, {"query": "no onion", "spice_min": 2}])  # by a real AI
def test_no_onion_cannot_be_checked(server, play, more):
    chat = open_chat(server)
    ask(chat, play, "something mild, no onion", look(spice_max=2, feeling="ingredient", **more))
    assert "Our menu has no ingredient list, so I can't check that." in text_of(chat)
    assert len(shown(chat)) == 3
    assert last_search(chat) == {"spice_max": 2} and tags(chat) == ["Mild"]


def test_an_allergen_can_be_checked(server, play):
    chat = open_chat(server)
    ask(chat, play, "something mild, no peanuts", look(spice_max=2, feeling="ingredient"))
    assert "ingredient list" not in text_of(chat)


# The tags


def test_the_tags_and_removing_one(server, play):
    chat = open_chat(server)
    ask(chat, play, "mild, under 300", look(spice_max=2, max_price=300))
    assert chat.page()["wishes"] == [
        {"name": "spice", "label": "Mild"},
        {"name": "max_price", "label": "Under ₹300"},
    ]
    page = remove(chat, "max_price").json()
    assert [one["label"] for one in page["wishes"]] == ["Mild"]
    assert page["budget"] is None  # the same words had set the budget of this chat
    assert last_search(chat) == {"spice_max": 2}
    assert text_of(chat).startswith("Removed: Under ₹300.\n\nHere are 3 dishes that fit")
    assert all(dish.spice_level <= 2 for dish in dishes(chat))
    assert any(dish.price > 300 for dish in dishes(chat))
    ask(chat, play, "the first one", [add(shown(chat)[0])])


def test_removing_a_price_goes_back_to_the_usual_budget(server, play):
    chat = open_chat(server, budget=250)
    ask(chat, play, "spicy, under 400", look(spice_min=4, max_price=400))
    assert remove(chat, "max_price").json()["budget"] == 250
    assert all(dish.price <= 250 for dish in dishes(chat))


def test_removing_the_last_wish_asks_what_they_like(server, play):
    chat = open_chat(server)
    ask(chat, play, "something spicy", look(spice_min=4))
    page = remove(chat, "spice").json()
    assert page["wishes"] == [] and shown(chat) == []
    assert text_of(chat).startswith("Removed: Spicy.\n\nWhat sounds good")
    assert "Mild" in buttons(chat)


def test_a_dish_name_stays_when_a_tag_goes(server, play):
    chat = open_chat(server)
    ask(chat, play, "masala dosa under 300", look(query="masala dosa", max_price=300))
    remove(chat, "max_price")
    assert last_search(chat) == {"query": "masala dosa"}


def test_a_second_tap_changes_nothing(server, play):
    chat = open_chat(server)
    ask(chat, play, "mild, under 300", look(spice_max=2, max_price=300))
    remove(chat, "spice")
    count = len(chat.messages())
    assert remove(chat, "spice").status_code == 200
    assert len(chat.messages()) == count


def test_a_tag_in_the_middle_of_a_swap(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    put(chat, D0601=2)
    ask(chat, play, "something under 300", look(max_price=300))
    ask(chat, play, "swap the paneer for something less spicy", swap())
    assert "D0621" not in shown(chat)  # it costs 409
    remove(chat, "max_price")
    assert shown(chat) == ["D0621", "D0609", "D0605"]  # still in the place of the paneer
    ask(chat, play, "the last one", [add("D0605")])
    assert [one["dish_id"] for one in chat.browser.get("/api/cart").json()["items"]] == ["D0605"]
    assert PANEER not in shown(chat)


def test_no_tags_beside_an_order(server, play):
    chat = open_chat(server)
    ask(chat, play, "something under 350", look(max_price=350))
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    assert chat.last()["preview_id"] and tags(chat) == []


def test_a_wish_that_does_not_exist_or_is_not_yours(server, play):
    chat, other = open_chat(server), open_chat(server)
    ask(chat, play, "something spicy", look(spice_min=4))
    assert remove(chat, "allergies").status_code == 422
    assert remove(chat, "query").status_code == 422
    other.id = chat.id
    assert remove(other, "spice").status_code == 404
    assert last_search(chat) == {"spice_min": 4}


# An allergy that was said in the chat


def test_an_allergy_stays_after_an_order(server, play):
    chat = open_chat(server)
    ask(chat, play, "no peanuts, the mysore masala dosa", [add(DOSA, avoid_allergens=["peanuts"])])
    chat.say("yes")
    assert count_orders(chat) == 1
    ask(chat, play, "bhel puri", [add("D2701")])
    assert text_of(chat).startswith("Bhel Puri has peanut, so I can't offer it.")
    assert chat.browser.get("/api/cart").json()["items"] == []


def test_i_can_eat_peanuts_now(server, play):
    chat = open_chat(server)
    ask(chat, play, "no peanuts, the mysore masala dosa", [add(DOSA, avoid_allergens=["peanuts"])])
    ask(chat, play, "I can eat peanuts now")  # no AI reads it
    assert text_of(chat) == (
        "I still leave out every dish with peanut. To change that, remove it on the cart page."
    )
    assert chat.browser.get("/api/cart").json()["avoid_allergens"] == ["peanut"]
    ask(chat, play, "bhel puri", [add("D2701")])
    assert "Bhel Puri has peanut, so I can't offer it." in text_of(chat)
    # The page has the only button that removes it.
    chat.browser.post("/api/cart/remove-allergy", json={"allergy": "peanut"})
    ask(chat, play, "I can eat peanuts now", "Good to know!")  # nothing is saved any more


def test_an_allergy_from_the_profile(server, play):
    chat = open_chat(server, allergies=["peanut", "soy"])
    ask(chat, play, "I'm not allergic to soy anymore")
    assert text_of(chat) == (
        "I still leave out every dish with soy. To change that, open My food rules."
    )
    assert chat.browser.get("/api/me").json()["profile"]["allergens"] == ["peanut", "soy"]


def test_an_allergy_in_both_places(server, play):
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "no peanuts, the mysore masala dosa", [add(DOSA, avoid_allergens=["peanuts"])])
    ask(chat, play, "remove the peanut allergy")
    assert text_of(chat).endswith("remove it on the cart page and in My food rules.")
