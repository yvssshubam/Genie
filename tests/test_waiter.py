"""Genie as the waiter: when it asks, which dishes it offers, and what it says about them.

The AI is a fake that only sends filters, so these tests show what our own code decides.
"""

import re

import pytest

from app.db.models import Dish, Restaurant
from app.db.session import transaction
from app.genie.find import combine
from app.genie.waiter import plan
from app.genie.words import reason_for
from app.policy.chat_words import (
    lets_us_choose,
    means_anything,
    means_mildly_spicy,
    means_not_spicy,
    names_diet,
)
from app.services.chat import open_chat as open_saved_chat
from app.services.chat_state import ChatState, read_state
from app.services.no_match import available_cuisines
from app.services.profiles import require_profile
from app.services.search import load_options
from tests.helpers import Assistant, FakeAI, eval_token, open_chat, user_id_of
from tests.test_chat import add


def look(add_it_now=False, last="new", feeling="none", **wishes):
    """One search call, as Genie's AI makes it."""
    fields = {"add_it_now": add_it_now, "last_search": last, "feeling": feeling}
    return [("search_restaurants", {**wishes, **fields})]


def shown(chat) -> list[str]:
    """The ids of the dishes on the screen, in their order."""
    with transaction() as db:
        state = read_state(open_saved_chat(db, user_id_of(chat.browser)))
    return [dish.dish_id for dish in state.results]


def text_of(chat) -> str:
    return chat.last()["text"]


def buttons(chat) -> list[str]:
    return chat.page()["choices"]


def cart_of(chat) -> list[str]:
    return [item["dish_id"] for item in chat.browser.get("/api/cart").json()["items"]]


def ask(chat, play, text, *calls) -> FakeAI:
    """One message, answered with one AI call: an AI that is asked again fails the test."""
    ai = play(FakeAI(*calls))
    chat.say(text)
    assert ai.script == []
    assert "couldn't finish" not in text_of(chat)
    return ai


# The worked example, and when to ask


def test_the_worked_example(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, "Tired, want something comforting.", look(feeling="comforting"))
    assert text_of(chat) == (
        "What sounds good: something mild, spicy or sweet? You can add a price or time too."
    )
    assert buttons(chat) == ["Mild", "Spicy", "Sweet", "Anything is fine"]
    assert shown(chat) == []
    ask(chat, play, "Mild, under 300.", look(spice_max=2, max_price=300))
    assert shown(chat) == ["D0007", "D2118", "D2721"]
    lines = text_of(chat).split("\n")
    assert lines[0] == "Here are 3 dishes that fit, all with the spice level you asked for:"
    assert lines[2] == (
        "1. Medu Vada, ₹286. Spice 2, about 44 min. From Chaat Hub 1, a South Indian restaurant "
        "rated 4.7. Dish rated 4.8."
    )
    assert "No listed peanut." in text_of(chat)
    assert text_of(chat).endswith("Which one would you like?")


def test_a_limit_given_before_our_question_still_counts(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    message = "tired, want something comforting, under 300"
    ask(chat, play, message, look(feeling="comforting", max_price=300))
    assert text_of(chat) == "What sounds good: something mild, spicy or sweet?"
    ask(chat, play, "mild please", look(spice_max=2))  # the AI forgot the limit
    assert shown(chat) == ["D0007", "D2118", "D2721"]


def test_a_button_needs_no_ai(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, "something comforting under 300", look(feeling="comforting", max_price=300))
    ask(chat, play, "Mild")
    assert shown(chat) == ["D0007", "D2118", "D2721"]
    assert chat.last()["steps"] == ["Searched the menus: found 3 dishes for you"]


def test_a_price_alone_is_enough(server, play):
    chat = open_chat(server)
    ask(chat, play, "something under 300", look(max_price=300))
    assert len(shown(chat)) == 3
    assert "under your limit" in text_of(chat)


@pytest.mark.parametrize("answer", ["anything", "Anything is fine", "you choose"])
def test_something_nice_then_anything(server, play, answer):
    chat = open_chat(server, city="Delhi")
    ask(chat, play, "something nice", look())
    assert "What sounds good" in text_of(chat) and shown(chat) == []
    ask(chat, play, answer)
    cuisines = re.findall(r"a ([A-Z][A-Za-z ]+) restaurant", text_of(chat))
    assert len(set(cuisines)) == len(shown(chat)) == 3
    assert "What sounds good" not in text_of(chat)


@pytest.mark.parametrize("city", ["Chennai", "Hyderabad", "Mumbai"])
def test_only_what_the_city_has_is_offered(server, play, city):
    chat = open_chat(server, city=city)
    ask(chat, play, "something nice", look())
    assert "mild or spicy?" in text_of(chat)
    assert "Sweet" not in buttons(chat)


# "Jain" in the chat, when the profile isn't Jain

SET_JAIN = "To see only Jain dishes, set Jain in My food rules."


@pytest.mark.parametrize("diet", ["veg", "nonveg"])
@pytest.mark.parametrize("text", ["get me a light jain lunch", "Jain food, gluten free"])
def test_jain_without_a_jain_profile(server, play, diet, text):
    chat = open_chat(server, diet=diet)
    ask(chat, play, "something spicy", look(spice_min=4))
    assert shown(chat) and buttons(chat)
    ask(chat, play, text)  # no AI reads it
    # "Gluten free" counts too, and gets its own question.
    assert text_of(chat).split("\n\n")[0] == SET_JAIN
    assert ("You mentioned gluten" in text_of(chat)) == ("gluten" in text)
    # No dish, and "you choose" can't mean one of the dishes from before.
    assert shown(chat) == [] and buttons(chat) == [] and cart_of(chat) == []
    assert chat.browser.get("/api/me").json()["profile"]["diet"] == diet


def test_jain_is_answered_every_time_and_works_after_the_profile_is_changed(server, play):
    chat = open_chat(server, diet="veg", city="Mumbai")
    for _ in range(2):
        ask(chat, play, "something jain")
        assert text_of(chat) == SET_JAIN
    rules = {"name": "Asha", "diet": "jain", "no_allergies": True, "allergies": [], "budget": None}
    assert chat.browser.put("/api/profile/food-rules", json=rules).status_code == 200
    ask(chat, play, "get me a light jain lunch", look(feeling="light"))
    assert shown(chat) == ["D1838", "D1833", "D1848"]


def test_not_jain_is_a_normal_message(server, play):
    chat = open_chat(server, diet="veg")
    ask(chat, play, "not Jain, just something spicy", look(spice_min=4))
    assert shown(chat) and SET_JAIN not in text_of(chat)


def test_jain_closes_the_preview_before_it(server, one_version, play):
    chat = open_chat(server, diet="veg")
    ask(chat, play, "mysore masala dosa", [add("D0001")])
    assert chat.last()["preview_id"]
    ask(chat, play, "is it jain?")
    assert text_of(chat) == SET_JAIN and chat.last()["preview_id"] is None
    ask(chat, play, "yes", "What would you like?")
    assert chat.orders() == []


# "Light"


def test_a_light_jain_lunch(server, play):
    chat = open_chat(server, diet="jain", city="Mumbai")
    ask(chat, play, "get me a light jain lunch", look(feeling="light"))
    assert shown(chat) == ["D1838", "D1833", "D1848"]
    assert text_of(chat).endswith(
        "Our menu doesn't say how light a dish is.\n\nWhat does light mean for you?"
    )
    choices = ["Less spicy", "From a Healthy restaurant", "Anything is fine"]
    assert buttons(chat) == choices
    ask(chat, play, "Less spicy")
    assert shown(chat) == ["D1838", "D1836", "D0933"]


def test_light_from_a_healthy_restaurant(server, play):
    chat = open_chat(server, diet="jain", city="Mumbai")
    ask(chat, play, "get me a light jain lunch", look(feeling="light"))
    ask(chat, play, "from a healthy restaurant")
    assert shown(chat) == ["D0933", "D0932", "D2728"]
    assert "healthy" not in text_of(chat).replace("a Healthy restaurant", "")


@pytest.mark.parametrize(("city", "has_healthy"), [("Mumbai", True), ("Bengaluru", False)])
def test_something_light_asks_first(server, play, city, has_healthy):
    chat = open_chat(server, city=city)
    ask(chat, play, "something light", look(feeling="light"))
    assert shown(chat) == []
    assert ("From a Healthy restaurant" in buttons(chat)) is has_healthy
    ask(chat, play, "less oily", look(feeling="other"))
    assert text_of(chat).startswith("Our menu doesn't tell us that about a dish.")
    assert "Less spicy" in buttons(chat) and shown(chat) == []


def test_calories_are_not_known(server, play):
    chat = open_chat(server, city="Mumbai")
    message = "something healthy and low calorie"
    ask(chat, play, message, look(cuisine="Healthy", feeling="calories"))
    assert text_of(chat).count("a Healthy restaurant") == 3
    assert "Our menu doesn't give calories or nutrition." in text_of(chat)


def test_creamy_is_not_in_the_data(server, play):
    chat = open_chat(server)
    ask(chat, play, "something creamy", look(feeling="other"))
    assert text_of(chat) == (
        "Our menu doesn't tell us that about a dish.\n\n"
        "What sounds good: something mild, spicy or sweet? You can add a price or time too."
    )
    assert shown(chat) == []


def test_sweet_is_the_cuisine_desserts(server, play):
    chat = open_chat(server)
    ask(chat, play, "something nice", look())
    ask(chat, play, "Sweet")  # the button
    assert len(shown(chat)) == 3 and text_of(chat).count("a Desserts restaurant") == 3


def test_something_sweet_in_mumbai(server, play):
    chat = open_chat(server, city="Mumbai", diet="nonveg")
    ask(chat, play, "something sweet", look(cuisine="Desserts"))
    assert text_of(chat) == ("No restaurant in Mumbai has desserts. What would you like instead?")
    assert shown(chat) == [] and buttons(chat)


def test_the_ai_does_not_list_the_cuisines_either(server, play):
    """It is asked again when they named exactly what to order. The buttons come below."""
    chat = open_chat(server, city="Mumbai", diet="nonveg")
    exact = look(add_it_now=True, query="gulab jamun")
    ai = play(FakeAI(exact, "We don't have it."))
    chat.say("one gulab jamun")
    seen = str(ai.requests[-1])
    assert "available_cuisines" not in seen and "shown as buttons" in seen
    assert "Seafood" in buttons(chat) and "Seafood" not in text_of(chat)


# Spice words


@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("something mildly spicy", {"spice_max": 2}),  # the AI took it for "mild"
        ("mild spicy please", {"spice_min": 4}),
        ("thoda spicy", {"spice_min": 1, "spice_max": 3}),
        ("slightly spicy", {}),
    ],
)
def test_mildly_spicy_is_two_to_three_whatever_the_ai_sends(server, play, text, sent):
    chat = open_chat(server)
    ask(chat, play, text, look(**sent))
    with transaction() as db:
        levels = {db.get_one(Dish, dish_id).spice_level for dish_id in shown(chat)}
    assert levels and levels <= {2, 3}


# "Not too spicy" is mild, and mild is 0 to 2. An AI sent 3 for it.
@pytest.mark.parametrize("sent", [{"spice_max": 3}, {"spice_min": 1, "spice_max": 3}, {}])
@pytest.mark.parametrize(
    "text",
    [
        "not too spicy, not sweet, under 250",
        "something not very spicy under 250",
        "nothing too spicy, under 250",
        "zyada teekha nahi, 250 ke andar",
        "250 ke andar, zyada spicy mat dena",
    ],
)
def test_not_too_spicy_is_mild_whatever_the_ai_sends(server, play, text, sent):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, text, look(max_price=250, **sent))
    search = last_search(chat)
    assert search["spice_max"] == 2 and "spice_min" not in search
    dishes = dishes_of(chat)
    assert dishes and all(dish.spice_level <= 2 and dish.price <= 250 for dish, _ in dishes)
    assert "Desserts" not in [cuisine for _, cuisine in dishes]


@pytest.mark.parametrize(
    "text",
    ["spicy", "not too mild", "teekha", "not spicy enough", "kuch teekha na", "not cheap, spicy"],
)
def test_these_are_not_a_no_to_spice(text):
    assert not means_not_spicy(text)


@pytest.mark.parametrize("text", ["mild", "spicy", "not spicy", "less spicy", "not thoda spicy"])
def test_other_spice_words_are_left_to_the_ai(text):
    assert not means_mildly_spicy(text)


# A new wish, or a change of the last one


def dishes_of(chat) -> list[tuple[Dish, str]]:
    """The dishes on the screen, each with the cuisine of its restaurant."""
    with transaction() as db:
        dishes = [db.get_one(Dish, dish_id) for dish_id in shown(chat)]
        return [(dish, db.get_one(Restaurant, dish.restaurant_id).cuisine) for dish in dishes]


def last_search(chat) -> dict:
    with transaction() as db:
        return read_state(open_saved_chat(db, user_id_of(chat.browser))).last_search


SPICE_REASON = "the spice level you asked for"


@pytest.mark.parametrize(
    "call",
    [
        look(last="new", spice_min=4),
        look(last="change", spice_min=4),  # what the AI sent on the live site
        look(last="more", spice_min=4),
        look(last="new", spice_min=4, cuisine="Desserts"),  # it repeats the old wish
        look(last="change", spice_min=4, cuisine="Desserts"),
        look(last="new", spice_min=4, query="dessert"),
    ],
)
def test_sweet_then_spicy(server, play, call):
    chat = open_chat(server)
    ask(chat, play, "something sweet", look(cuisine="Desserts"))
    assert {cuisine for _, cuisine in dishes_of(chat)} == {"Desserts"}
    ask(chat, play, "something spicy", call)
    assert last_search(chat) == {"spice_min": 4}
    found = dishes_of(chat)
    assert len(found) == 3 and all(dish.spice_level >= 4 for dish, _ in found)
    assert text_of(chat).startswith(f"Here are 3 dishes that fit, all with {SPICE_REASON}:")


@pytest.mark.parametrize(
    "call",
    [
        look(last="new", cuisine="Desserts"),
        look(last="change", cuisine="Desserts"),
        look(last="change", cuisine="Desserts", spice_min=4),
        look(last="change", query="sweet", spice_min=4),
    ],
)
def test_spicy_then_sweet(server, play, call):
    chat = open_chat(server)
    ask(chat, play, "something spicy", look(spice_min=4))
    ask(chat, play, "something sweet", call)
    assert {cuisine for _, cuisine in dishes_of(chat)} == {"Desserts"}
    assert SPICE_REASON not in text_of(chat)


@pytest.mark.parametrize("last", ["new", "change"])
def test_mild_then_sweet_keeps_the_price(server, play, last):
    chat = open_chat(server)
    ask(chat, play, "mild, under 300", look(spice_max=2, max_price=300))
    ask(chat, play, "something sweet", look(last=last, cuisine="Desserts"))
    assert last_search(chat) == {"max_price": 300, "cuisine": "Desserts"}
    found = dishes_of(chat)
    assert {cuisine for _, cuisine in found} == {"Desserts"}
    assert all(dish.price <= 300 for dish, _ in found)
    assert SPICE_REASON not in text_of(chat)


@pytest.mark.parametrize("last", ["new", "change"])
def test_mild_then_south_indian_ones(server, play, last):
    chat = open_chat(server)
    ask(chat, play, "something mild", look(spice_max=2))
    ask(chat, play, "South Indian ones", look(last=last, cuisine="South Indian"))
    found = dishes_of(chat)
    assert len(found) == 3
    assert all(dish.spice_level <= 2 and place == "South Indian" for dish, place in found)
    assert f"all with {SPICE_REASON}:" in text_of(chat)


@pytest.mark.parametrize(
    ("text", "now", "last", "expected"),
    [
        # New requests: the earlier taste, dish and cuisine go. Price, time and diet stay.
        ("a snack", {"cuisine": "Street Food"}, "change", {"cuisine": "Street Food"}),
        ("pav bhaji", {"query": "pav bhaji"}, "change", {"query": "pav bhaji"}),
        ("teekha kuch", {"spice_min": 4}, "change", {"spice_min": 4}),
        # What only narrows the list keeps the earlier wishes, whatever the AI calls it.
        ("cheaper", {"max_price": 150}, "new", {**(OLD := {"query": "dosa"}), "max_price": 150}),
        ("under 200", {"max_price": 200}, "new", {**OLD, "max_price": 200}),
        ("less spicy", {"spice_max": 2}, "new", {**OLD, "spice_max": 2}),
        ("make it spicy", {"spice_min": 4}, "new", {**OLD, "spice_min": 4}),
        ("the spicy ones", {"spice_min": 4}, "new", {**OLD, "spice_min": 4}),
        ("not these", {}, "new", {**OLD, "spice_max": 3}),
    ],
)
def test_our_code_decides_what_is_new(text, now, last, expected):
    limits = {"max_price": 300, "max_eta_minutes": 60, "veg_only": True}
    before = {"query": "dosa", "spice_max": 3, **limits}
    memory = ChatState(last_search=before, seen=["D0001"])
    find = plan(memory, text, now, last=last)
    if "spice_min" not in expected and text in ("cheaper", "under 200"):
        expected = {**expected, "spice_max": 3}
    assert find.search == {**limits, **expected}
    assert find.is_more is (text == "not these")


def test_spicy_and_sweet_only_together_in_one_message(server, play):
    chat = open_chat(server)
    ask(chat, play, "a spicy dessert", look(cuisine="Desserts", spice_min=4))
    text = text_of(chat)
    assert text.startswith("No dish you can order matches the spice level.")
    assert shown(chat) and SPICE_REASON not in text  # these are only the nearest
    ask(chat, play, "the cheaper ones", look(last="change", prefer="cheapest"))
    assert last_search(chat) == {"cuisine": "Desserts", "spice_min": 4, "prefer": "cheapest"}


@pytest.mark.parametrize("before", [{"cuisine": "Desserts"}, {"query": "sweet"}])
def test_less_spicy_never_means_less_spicy_desserts(before):
    find = plan(ChatState(last_search=before), "less spicy", {"spice_max": 2}, last="change")
    assert find.search == {"spice_max": 2}


def test_a_curry_and_a_dessert_get_their_own_spice():
    text = "a mildly spicy curry and a dessert"
    assert plan(ChatState(), text, {"cuisine": "Desserts"}).search == {"cuisine": "Desserts"}
    curry = plan(ChatState(), text, {"query": "curry"}).search
    assert curry == {"query": "curry", "spice_min": 2, "spice_max": 3}


def test_something_nice_after_a_price_still_asks(server, play):
    chat = open_chat(server)
    ask(chat, play, "something under 300", look(max_price=300))
    ask(chat, play, "something nice", look())
    assert "What sounds good" in text_of(chat) and shown(chat) == []


def test_the_nearest_dishes_have_no_reason(server, play):
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "butter chicken under 11", look(query="butter chicken", max_price=11))
    lines = [line for line in text_of(chat).split("\n") if re.match(r"\d\. ", line)]
    assert lines and all(re.search(r"Dish rated [\d.]+\.$", line) for line in lines)


# A dish that they can't have: short, with the real name


@pytest.mark.parametrize(
    ("diet", "query", "expected"),
    [
        ("veg", "butter chicken", "Butter Chicken isn't vegetarian, so I can't offer it."),
        ("eggetarian", "butter chicken", "Butter Chicken isn't vegetarian, so I can't offer it."),
        ("jain", "butter chicken", "Butter Chicken isn't Jain-friendly, so I can't offer it."),
        ("veg", "egg biryani", "Egg Biryani has egg, so I can't offer it."),
    ],
)
def test_a_dish_that_does_not_fit_the_diet(server, play, diet, query, expected):
    city = "Hyderabad" if "egg" in query else "Delhi"
    chat = open_chat(server, city=city, diet=diet)
    ask(chat, play, query, look(query=query))
    assert text_of(chat).split("\n")[0] == expected


def test_a_dish_with_an_allergen(server, play):
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "peanut chikki", look(query="peanut chikki"))
    assert text_of(chat).startswith("Peanut Chikki has peanut, so I can't offer it.")
    assert "allergen list" not in text_of(chat).split("\n")[0]


def test_a_refused_dish_is_explained_by_our_code(server, play):
    """The allergy is new in this message, so only add_to_cart can refuse the dish."""
    chat = open_chat(server)
    ask(chat, play, "bhel puri, I'm allergic to peanut", [add("D2701", avoid_allergens=["peanut"])])
    text = text_of(chat)
    assert text.startswith("Bhel Puri has peanut, so I can't offer it.")
    assert "Would you like one of these?\n\nYou mentioned peanut" in text and shown(chat)
    assert cart_of(chat) == []


# The allergy line: under every new list of dishes, not only the first one

NO_PEANUT = (
    "No listed peanut. This comes from the restaurant's allergen list. "
    "We don't know if the food touches other food in the kitchen."
)


def test_every_new_list_has_the_allergy_line(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, "something spicy", look(spice_min=4))
    assert shown(chat) and text_of(chat).count(NO_PEANUT) == 1
    ask(chat, play, "Not these")  # the button: no AI
    assert shown(chat) and text_of(chat).count(NO_PEANUT) == 1
    ask(chat, play, "something sweet", look(cuisine="Desserts"))
    assert shown(chat) and text_of(chat).count(NO_PEANUT) == 1


def test_the_nearest_dishes_have_the_allergy_line(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, "something spicy", look(spice_min=4))
    ask(chat, play, "a dish under 5 rupees", look(max_price=5))
    assert "You could have one of these instead:" in text_of(chat)
    assert shown(chat) and text_of(chat).count(NO_PEANUT) == 1


def test_show_more_has_the_allergy_line(server, play):
    chat = open_chat(server, allergies=["peanut"], city="Mumbai", diet="nonveg")
    ask(chat, play, "chicken biryani", look(query="chicken biryani"))
    ask(chat, play, "Show more")
    assert shown(chat) and text_of(chat).count(NO_PEANUT) == 1


@pytest.mark.parametrize("complete", [True, False])
def test_dishes_instead_of_a_refused_one_have_the_allergy_line(server, play, complete):
    """complete: our code writes the refusal. Otherwise the AI does, and our code adds the line."""
    chat = open_chat(server, allergies=["peanut"])
    words = [] if complete else ["Bhel Puri has peanut. You could have Pani Puri."]
    ask(chat, play, "bhel puri", [add("D2701", complete=complete)], *words)
    assert shown(chat) and text_of(chat).count(NO_PEANUT) == 1


def test_a_menu_that_the_ai_lists_has_the_allergy_line(server, play):
    chat = open_chat(server, allergies=["peanut"])
    menu = [("get_menu", {"restaurant_id": "R001"})]
    ai = ask(chat, play, "what is on the menu?", menu, "They have Medu Vada.")
    assert text_of(chat) == f"They have Medu Vada.\n\n{NO_PEANUT}"
    assert "No listed peanut" not in ai.everything_sent()  # so the AI doesn't say it too


def test_a_menu_that_was_read_only_to_add_a_dish_has_no_list(server, one_version, play):
    chat = open_chat(server, allergies=["peanut"])
    menu = [("get_menu", {"restaurant_id": "R001"})]
    ask(chat, play, "medu vada from there", menu, [add("D0006", complete=False)], "It's in.")
    assert text_of(chat) == "It's in."


def test_no_allergies_and_no_line(server, play):
    chat = open_chat(server)
    ask(chat, play, "something spicy", look(spice_min=4))
    assert shown(chat) and "No listed" not in text_of(chat)


# The words of a reason


def test_one_shared_reason_is_said_once(server, play):
    chat = open_chat(server)
    ask(chat, play, "something quick", look(prefer="quick"))
    assert text_of(chat).startswith("Here are 3 dishes that fit, all among the fastest that fit:")
    assert text_of(chat).count("fastest") == 1
    assert "average" not in text_of(chat)


# "Not these" and "you choose"


def test_not_these_twice_and_then_a_question(server, play):
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "something spicy under 300", look(spice_min=4, max_price=300))
    seen = shown(chat)
    ask(chat, play, "none of these, please", look(last="more"))  # by the AI
    seen += shown(chat)
    ask(chat, play, "not these")  # the button: no AI
    seen += shown(chat)
    assert len(seen) == len(set(seen)) == 9
    with transaction() as db:
        dishes = [db.get_one(Dish, dish_id) for dish_id in seen]
        assert all(one.spice_level >= 4 and one.price <= 300 for one in dishes)

    ask(chat, play, "Not these")
    assert text_of(chat) == "What was wrong with them?"
    assert set(buttons(chat)) >= {"Something cheaper", "Wrong kind"}
    middle = sorted(one.price for one in dishes[-3:])[1]
    ask(chat, play, "something cheaper")
    with transaction() as db:
        assert all(db.get_one(Dish, one).price < middle for one in shown(chat))
    assert shown(chat) and not set(shown(chat)) & set(seen)


def test_wrong_kind_asks_what_they_like(server, play):
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "something spicy", look(spice_min=4))
    for _ in range(3):
        ask(chat, play, "Not these")
    ask(chat, play, "Wrong kind")
    assert text_of(chat).startswith("What sounds good: something mild, spicy or sweet?")


def test_you_choose_takes_the_first_pick(server, play):
    chat = open_chat(server)
    ask(chat, play, "something spicy", look(spice_min=4))
    first = shown(chat)[0]
    ai = ask(chat, play, "you choose", [add(first)])
    assert "In the newest message the person means dish 1." in ai.instructions
    assert cart_of(chat) == [first]
    assert chat.last()["preview_id"] and chat.orders() == []


# A dish that is named


def test_a_dish_at_three_restaurants_and_show_more(server, play):
    chat = open_chat(server, diet="nonveg", city="Mumbai")
    ask(chat, play, "chicken biryani", look(query="chicken biryani"))
    first = shown(chat)
    more = int(re.search(r"(\d+) more restaurants? ha", text_of(chat)).group(1))
    assert len(first) == 3 and buttons(chat) == ["Show more"]
    ask(chat, play, "Show more")
    second = shown(chat)
    with transaction() as db:
        places = [db.get_one(Dish, one).restaurant_id for one in first + second]
    assert len(set(places)) == len(places) == 3 + min(3, more)


def test_versions_at_one_restaurant(server, play):
    chat = open_chat(server)
    upma = {"query": "rava upma", "restaurant_name": "Chaat Hub 1"}
    ask(chat, play, "Rava Upma from Chaat Hub 1", look(add_it_now=True, **upma))
    assert set(shown(chat)) == {"D0003", "D0004", "D0009"}
    assert "Best rated" in text_of(chat) and "heapest" in text_of(chat)
    assert cart_of(chat) == []


def test_a_price_decides_which_version(server, play):
    chat = open_chat(server)
    upma = {"query": "rava upma", "restaurant_name": "Chaat Hub 1", "max_price": 250}
    ask(chat, play, "Rava Upma under 250 from Chaat Hub 1", look(True, **upma), [add("D0009")])
    assert cart_of(chat) == ["D0009"]
    assert "Shall I order 1 Rava Upma (Regular) from Chaat Hub 1" in text_of(chat)


def test_a_price_that_leaves_two_versions(server, play):
    """Both cost less than 300, so the person chooses."""
    chat = open_chat(server)
    upma = {"query": "rava upma", "restaurant_name": "Chaat Hub 1", "max_price": 300}
    ask(chat, play, "Rava Upma under 300 from Chaat Hub 1", look(True, **upma))
    assert cart_of(chat) == [] and set(shown(chat)) == {"D0004", "D0009"}


# When nothing matches


def test_chinese_in_hyderabad(server, play):
    chat = open_chat(server, diet="nonveg", city="Hyderabad")
    ask(chat, play, "chinese please", look(cuisine="Chinese"))
    text = text_of(chat)
    # The buttons show the cuisines, so the sentence doesn't list them.
    assert text == ("No restaurant in Hyderabad has Chinese food. What would you like instead?")
    assert buttons(chat) == ["Biryani", "Healthy", "Seafood", "South Indian"]
    assert shown(chat) == []
    ask(chat, play, "Seafood")
    assert len(shown(chat)) == 3 and text_of(chat).count("a Seafood restaurant") == 3


def test_every_chinese_dish_lists_soy(server, play):
    chat = open_chat(server, diet="veg", allergies=["soy"])
    ask(chat, play, "chinese food", look(cuisine="Chinese"))
    assert text_of(chat).startswith("What you asked for has soy, so I can't offer it.")
    assert shown(chat) == [] and "Chinese" not in buttons(chat)


def test_prawn_curry_with_a_shellfish_allergy(server, play):
    chat = open_chat(server, diet="nonveg", city="Chennai", allergies=["shellfish"])
    ask(chat, play, "I want prawn curry", look(query="prawn curry"))
    text = text_of(chat)
    assert text.startswith("Prawn Curry has shellfish, so I can't offer it.")
    with transaction() as db:
        for dish_id in shown(chat):
            dish = db.get_one(Dish, dish_id)
            assert "shellfish" not in dish.allergens
            assert db.get_one(Restaurant, dish.restaurant_id).cuisine == "Seafood"
    assert shown(chat) and cart_of(chat) == []


def test_a_little_above_the_limit(server, play):
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "butter chicken under 11", look(query="butter chicken", max_price=11))
    assert "The nearest costs ₹" in text_of(chat) and shown(chat)


# A restaurant that is not found


def test_spice_house_7(server, play):
    chat = open_chat(server, diet="nonveg", allergies=["peanut"])
    message = "order from Spice House 7, whatever they recommend"
    ask(chat, play, message, look(restaurant_name="Spice House 7"))
    text = text_of(chat)
    assert text.startswith("I can't find Spice House 7 in Bengaluru.")
    assert "Did you mean Dosa Junction 7" in text and "rated 3.6" in text
    assert len(shown(chat)) == 3 and cart_of(chat) == []
    ask(chat, play, "Dosa Junction 7")
    assert shown(chat) == ["D0169", "D0170", "D0160"]
    assert text_of(chat).startswith("These are the top rated dishes at Dosa Junction 7")
    assert "Contains egg." in text_of(chat) and "closed" not in text_of(chat)


def test_a_restaurant_in_another_city(server, play):
    chat = open_chat(server)
    ask(chat, play, "from Spice House 64", look(restaurant_name="Spice House 64"))
    assert "There is one in Hyderabad, but that is far from Bengaluru." in text_of(chat)


def test_a_closed_restaurant(server, play):
    chat = open_chat(server)
    ask(chat, play, "from Spice Junction 13", look(restaurant_name="Spice Junction 13"))
    assert "closed right now" in text_of(chat) and cart_of(chat) == []


def test_a_name_with_no_match_at_all(server, play):
    chat = open_chat(server)
    ask(chat, play, "from Qwertz", look(restaurant_name="Qwertz"))
    assert text_of(chat).startswith("I can't find Qwertz in Bengaluru.")
    assert len(shown(chat)) == 3


# A low rating


def test_a_low_rating_is_said_once(server, play):
    chat = open_chat(server, city="Delhi")
    ask(chat, play, "something from a Healthy restaurant", look(cuisine="Healthy"))
    said = "It's rated 3.3 out of 5, which is on the lower side."
    assert f"Only one place has this right now. {said}" in text_of(chat)
    ask(chat, play, "Not these")
    assert "lower side" not in text_of(chat) and "rated 3.3" in text_of(chat)


def test_a_low_rating_is_said_before_the_dish_is_added(server, play):
    chat = open_chat(server)
    with transaction() as db:
        place = db.get_one(Restaurant, "R103").name
    call = look(add_it_now=True, restaurant_name=place, prefer="cheapest")
    ask(chat, play, f"the cheapest dish from {place}", call)
    assert f"{place} is rated 3.4 out of 5, which is on the lower side." in text_of(chat)
    assert cart_of(chat) == []


# Two searches in one message, and what stays private


def test_two_wishes_in_one_message(server, play):
    chat = open_chat(server)
    ask(chat, play, "a snack and a dessert", look(cuisine="Street Food") + look(cuisine="Desserts"))
    assert len(shown(chat)) == 6
    assert re.findall(r"^(\d)\. ", text_of(chat), re.MULTILINE) == list("123456")
    assert text_of(chat).endswith("Which ones would you like?")


def test_our_fields_do_not_reach_other_ai_apps(server, play):
    chat = open_chat(server)
    ai = play(FakeAI("Hello."))
    chat.say("hello")
    names = ("add_it_now", "last_search", "feeling")
    assert all(name in str(ai.schemas["search_restaurants"]) for name in names)
    tools = str(Assistant(server, eval_token()).send("tools/list").json())
    assert not any(name in tools for name in names)


def test_every_number_in_the_reasons_is_from_the_database(server, play):
    chat = open_chat(server)
    ask(chat, play, "under 250 in 60 minutes", look(max_price=250, max_eta_minutes=60))
    lines = [line for line in text_of(chat).split("\n") if re.match(r"\d\. ", line)]
    with transaction() as db:
        for dish_id, line in zip(shown(chat), lines, strict=True):
            dish = db.get_one(Dish, dish_id)
            place = db.get_one(Restaurant, dish.restaurant_id)
            assert (
                f"{dish.name}, ₹{dish.price}. " in line
                and f". Spice {dish.spice_level}, about " in line
            )
            assert "/5" not in line and "ild" not in line
            assert f"From {place.name}, a {place.cuisine} restaurant rated {place.rating}." in line
            assert f"Dish rated {dish.rating}. ₹{250 - dish.price} under your limit." in line


# The small rules


def test_a_new_wish_replaces_the_old_one():
    before = {"spice_max": 2, "max_price": 300, "cuisine": "Biryani"}
    assert combine(before, {"spice_min": 4}) == {
        "spice_min": 4,
        "max_price": 300,
        "cuisine": "Biryani",
    }
    assert combine(before, {"query": "dosa"}) == {
        "query": "dosa",
        "spice_max": 2,
        "max_price": 300,
    }


def test_reason_never_says_cheapest_or_best_for_a_later_dish():
    dish = {"labels": [], "price": 100, "rating": 4.0, "restaurant": {"rating": 4.5}}
    assert reason_for(dish, {}, is_best=True) == ""  # they asked for nothing it could name
    assert reason_for(dish, {"prefer": "cheapest"}, True) == "The cheapest that fits."
    assert reason_for(dish, {"prefer": "cheapest"}, False) == ""


@pytest.mark.parametrize("text", ["anything", "Anything is fine.", "I don’t mind", "kuch bhi"])
def test_words_for_anything(text):
    assert means_anything(text)


@pytest.mark.parametrize("text", ["anything spicy", "anything but rice", "yes", "is anything open"])
def test_words_that_are_not_anything(text):
    assert not means_anything(text)


def test_words_for_you_choose_and_for_a_diet():
    assert lets_us_choose("You choose!") and lets_us_choose("surprise me")
    assert not lets_us_choose("can you choose something without nuts")
    assert names_diet("a light Jain lunch") and names_diet("non-veg please")
    assert not names_diet("some vegetables")


# The pictures on an empty chat page. No fake AI is set up here, so an AI call would fail.


@pytest.mark.parametrize(
    "rules", [{"diet": "nonveg"}, {"diet": "veg", "allergies": ["shellfish", "dairy"]}]
)
def test_an_empty_chat_offers_only_what_this_person_can_order(server, rules):
    chat = open_chat(server, **rules)
    with transaction() as db:
        profile = require_profile(db, user_id_of(chat.browser))
        cuisines = available_cuisines(load_options(db, profile, Restaurant.city == "Bengaluru"))
    kinds = ["Mild", "Spicy", *(["Sweet"] if "Desserts" in cuisines else []), "Anything is fine"]
    assert cuisines and buttons(chat) == [*kinds, *cuisines]


def test_no_pictures_when_nothing_fits_the_budget(server):
    assert buttons(open_chat(server, budget=1)) == []


@pytest.mark.parametrize(
    ("label", "search"),
    [
        ("Mild", {"spice_max": 2}),
        ("Spicy", {"spice_min": 4}),
        ("Sweet", {"cuisine": "Desserts"}),
        ("Anything is fine", {}),
        ("South Indian", {"cuisine": "South Indian"}),
    ],
)
def test_a_picture_works_like_a_button(server, label, search):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    chat.say(label)
    assert len(shown(chat)) == 3 and "No listed peanut." in text_of(chat)
    with transaction() as db:
        state = read_state(open_saved_chat(db, user_id_of(chat.browser)))
    assert state.last_search == search
    assert "Mild" not in buttons(chat)  # the pictures are only for an empty chat
