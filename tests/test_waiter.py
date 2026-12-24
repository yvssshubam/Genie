"""Genie as the waiter: when it asks, which dishes it offers, and what it says about them.

The AI is a fake that only sends filters, so these tests show what our own code decides.
"""

import re

import pytest

from app.db.models import Dish, Restaurant
from app.db.session import transaction
from app.genie.waiter import combine
from app.genie.words import reason_for
from app.policy.chat_words import lets_us_choose, means_anything, means_mildly_spicy, names_diet
from app.services.chat import open_chat as open_saved_chat
from app.services.chat import read_state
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
    assert lines[2] == (
        "1. Medu Vada, ₹286. Spice 2, about 44 min. From Chaat Hub 1, a South Indian restaurant "
        "rated 4.7. Dish rated 4.8. It has the spice level you asked for."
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
    assert text_of(chat).startswith("No restaurant in Mumbai has desserts.")
    assert shown(chat) == [] and text_of(chat).count("?") == 1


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


@pytest.mark.parametrize("text", ["mild", "spicy", "not spicy", "less spicy", "not thoda spicy"])
def test_other_spice_words_are_left_to_the_ai(text):
    assert not means_mildly_spicy(text)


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
    assert set(buttons(chat)) >= {"Too expensive", "Wrong kind"}
    middle = sorted(one.price for one in dishes[-3:])[1]
    ask(chat, play, "too expensive")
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
    upma = {"query": "rava upma", "restaurant_name": "Chaat Hub 1", "max_price": 300}
    ask(chat, play, "Rava Upma under 300 from Chaat Hub 1", look(True, **upma), [add("D0004")])
    assert cart_of(chat) == ["D0004"]
    assert "Shall I place it" in text_of(chat)


# When nothing matches


def test_chinese_in_hyderabad(server, play):
    chat = open_chat(server, diet="nonveg", city="Hyderabad")
    ask(chat, play, "chinese please", look(cuisine="Chinese"))
    text = text_of(chat)
    assert text.startswith("No restaurant in Hyderabad has Chinese food.")
    assert "Hyderabad: Biryani, Healthy, Seafood and South Indian." in text
    assert "₹" not in text and shown(chat) == []
    assert text.count("?") == 1
    ask(chat, play, "Seafood")
    assert len(shown(chat)) == 3 and text_of(chat).count("a Seafood restaurant") == 3


def test_every_chinese_dish_lists_soy(server, play):
    chat = open_chat(server, diet="veg", allergies=["soy"])
    ask(chat, play, "chinese food", look(cuisine="Chinese"))
    assert "Soy is on this dish's allergen list." in text_of(chat)
    assert shown(chat) == [] and "Chinese" not in buttons(chat)


def test_prawn_curry_with_a_shellfish_allergy(server, play):
    chat = open_chat(server, diet="nonveg", city="Chennai", allergies=["shellfish"])
    ask(chat, play, "I want prawn curry", look(query="prawn curry"))
    text = text_of(chat)
    assert text.index("Shellfish is on this dish's allergen list.") < text.index("1. ")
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
    assert reason_for(dish, {}, is_best=True) == "The best rated that fits."
    assert reason_for(dish, {}, is_best=False) == "The two ratings average 4.25."
    assert reason_for(dish, {"prefer": "cheapest"}, True) == "The cheapest that fits."
    assert "average" in reason_for(dish, {"prefer": "cheapest"}, False)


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
