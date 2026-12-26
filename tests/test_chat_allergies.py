"""An allergy that is said in a message counts for that same message. The AI here ignores it: our
own code reads the message first."""

import pytest

from app.db.models import Dish
from app.db.session import transaction
from tests.helpers import FakeAI, only_version, open_chat
from tests.test_chat import DOSA, PREVIEW, add, count_orders
from tests.test_chat_wishes import dishes
from tests.test_menu_chat import tap
from tests.test_waiter import ask, look, shown, text_of

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

DABELI = "D2718"  # it lists peanut and gluten

# A search that offers a dish with this allergen when nobody mentions an allergy. The wish is not
# the exact word of a picture on the empty page, because our code would answer that without the AI.
SEARCHES = [
    ("peanut", "Bengaluru", "a snack", {"cuisine": "Street Food"}, "no peanuts"),
    ("tree_nut", "Bengaluru", "a dessert", {"cuisine": "Desserts"}, "no cashews or almonds"),
    ("dairy", "Bengaluru", "North Indian food", {"cuisine": "North Indian"}, "I can't have milk"),
    ("gluten", "Bengaluru", "a snack", {"cuisine": "Street Food"}, "gluten free"),
    ("egg", "Bengaluru", "Chinese food", {"cuisine": "Chinese"}, "without egg"),
    ("soy", "Mumbai", "something hot", {"spice_min": 3}, "I'm allergic to soy"),
    ("shellfish", "Mumbai", "some seafood", {"cuisine": "Seafood"}, "I have a shellfish allergy"),
]


def saved(chat) -> list[str]:
    return chat.browser.get("/api/cart").json()["avoid_allergens"]


def offers(chat, allergen: str) -> bool:
    return any(allergen in dish.allergens for dish in dishes(chat))


@pytest.mark.parametrize(("allergen", "city", "wish", "search", "words"), SEARCHES)
def test_the_same_search_leaves_it_out(server, play, allergen, city, wish, search, words):
    chat = open_chat(server, diet="nonveg", city=city)
    ask(chat, play, wish, look(**search))
    assert offers(chat, allergen)  # so the next search proves something

    chat = open_chat(server, diet="nonveg", city=city)
    ask(chat, play, f"{wish}, {words}", look(**search))
    assert saved(chat) == [allergen]
    assert shown(chat) and not offers(chat, allergen)
    assert "No listed " in text_of(chat)

    # It stays on, also when the person doesn't say it again. "New chat" ends it.
    ask(chat, play, wish, look(**search))
    assert shown(chat) and not offers(chat, allergen)
    ask(chat, play, "show more", look(last="more"))
    assert not offers(chat, allergen)
    chat.new()
    assert saved(chat) == []
    ask(chat, play, wish, look(**search))
    assert offers(chat, allergen)


@pytest.mark.parametrize(("allergen", "city", "wish", "search", "words"), SEARCHES)
def test_the_ai_cannot_add_such_a_dish(server, play, allergen, city, wish, search, words):
    chat = open_chat(server, diet="nonveg", city=city)
    ask(chat, play, wish, look(**search))
    dish = next(one for one in dishes(chat) if allergen in one.allergens)
    ask(chat, play, f"the {dish.name}, {words}", [add(dish.id)])
    assert "so I can't offer it." in text_of(chat)
    cart = chat.browser.get("/api/cart").json()
    assert cart["items"] == [] and cart["avoid_allergens"] == [allergen]


def test_a_tapped_picture_leaves_it_out(server, play):
    """A tapped picture or shortcut uses no AI. What was said before in this chat still counts."""
    chat = open_chat(server, diet="nonveg")
    chat.say("North Indian")
    assert offers(chat, "dairy")
    ask(chat, play, "I can't have milk", "OK.")
    tap(chat, play, "North Indian")
    assert shown(chat) and not offers(chat, "dairy")
    assert "No listed dairy." in text_of(chat)


def test_a_menu_leaves_it_out(server, play):
    with transaction() as db:
        menu = [("get_menu", {"restaurant_id": db.get_one(Dish, DABELI).restaurant_id})]
    for words, is_there in (("what does it sell?", True), ("the menu, no peanuts", False)):
        chat = open_chat(server, diet="nonveg")
        ai = play(FakeAI(menu, "Here is the menu."))
        chat.say(words)
        assert (DABELI in ai.everything_sent()) == is_there


def test_a_dish_that_was_offered_before(server, play):
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "a snack", look(cuisine="Street Food"))
    number = shown(chat).index(DABELI) + 1
    ask(chat, play, f"number {number}, but no peanuts", [add(DABELI)])
    assert "so I can't offer it." in text_of(chat)


def test_an_old_preview_ends(server, play):
    """The dish was in the cart before the allergy. So the yes to the old question can't count."""
    chat = open_chat(server, diet="nonveg")
    play(FakeAI([add(DABELI)], PREVIEW))
    with only_version(DABELI):
        chat.say("a dabeli")
    assert chat.last()["preview_id"]
    ask(chat, play, "wait, I'm allergic to peanuts", "OK.")
    chat.confirm(chat.messages()[1]["id"])
    chat.say("yes")
    assert count_orders(chat) == 0


def test_it_only_adds(server, play):
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "no peanuts", "OK.")
    ask(chat, play, "I'm not allergic to peanuts but to soy", "OK.")
    assert saved(chat) == ["peanut", "soy"]
    ask(chat, play, "peanuts are fine again")  # our own code answers
    ask(chat, play, "a peanut chikki", look(query="peanut chikki"))
    assert saved(chat) == ["peanut", "soy"] and not offers(chat, "peanut")


def test_the_profile_stays_as_it_is(server, play):
    chat = open_chat(server, diet="nonveg", allergies=["egg"])
    ask(chat, play, "a snack, no peanuts", look(cuisine="Street Food"))
    assert not offers(chat, "peanut") and not offers(chat, "egg")
    assert chat.browser.get("/api/me").json()["profile"]["allergens"] == ["egg"]


def test_a_dish_name_is_no_allergy(server, play):
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "no, the mysore masala dosa", [add(DOSA)])
    ask(chat, play, "butter chicken", look(query="butter chicken"))
    assert saved(chat) == []


def test_it_is_saved_when_no_ai_can_answer(server, play):
    """The search form is what is left then, and it uses the same rules."""
    chat = open_chat(server, diet="nonveg")
    play(FakeAI(), daily_limit=0)
    chat.say("a snack, no peanuts")
    assert saved(chat) == ["peanut"]
