"""Diet, allergy and meal words that an AI sends as the name of a dish, and invented spice levels.

The wordings are not those of the sample requests. What comes back is checked with the raw dataset.
"""

import re

import pytest

from app.genie.find import without_empty_query, without_invented_spice
from app.policy.allergy_words import split
from app.policy.chat_words import mentions_spice
from app.policy.query_words import (
    ALLERGY_TALK,
    DIET_WORDS,
    DIETS_BY_STRICTNESS,
    MEALS,
    Asked,
    read_query,
    stricter_diet,
)
from app.policy.safety import DIET_ALLOWS
from app.policy.wishes import split_words
from evals import raw
from evals.requests import sample_requests
from tests.helpers import Assistant, eval_token, open_chat
from tests.test_waiter import ask, look, shown, text_of

MENU = {dish["name"] for dish in raw.DISHES.values()}

# (what an AI may send, the diet it means, the allergens it means)
ONLY_RULES = [
    ("pure veg meal", "veg", ()),
    ("something vegetarian for dinner", "veg", ()),
    ("jain breakfast", "jain", ()),
    ("jain-friendly dishes", "jain", ()),
    ("dairy free lunch", None, ("dairy",)),
    ("nut-free food", None, ("peanut", "tree_nut")),
    ("no gluten, no dairy", None, ("dairy", "gluten")),
    ("any dish without shellfish", None, ("shellfish",)),
    ("food for a soy allergy", None, ("soy",)),
    ("lactose intolerant meal", None, ("dairy",)),
    ("meatless dinner", "veg", ()),
    ("no meat please", "veg", ()),
    ("eggless veg food", "veg", ("egg",)),
    ("vegetarian lunch, I can't eat peanuts", "veg", ("peanut",)),
    ("something for tonight", None, ()),
    ("shakahari khana", "veg", ()),
    ("jain khana bina doodh ke", "jain", ("dairy",)),
    ("raat ka khana, peanut nahi", None, ("peanut",)),
    ("veg khana chahiye bina gluten ke", "veg", ("gluten",)),
    ("moongphali nahi khata, kuch veg dikhao", "veg", ("peanut",)),
    ("mujhe doodh se allergy hai", None, ("dairy",)),
    ("शाकाहारी खाना", "veg", ()),
    ("जैन खाना बिना दूध", "jain", ("dairy",)),
]
# (what an AI may send, the dish that is left, the allergens)
WITH_A_DISH = [
    ("jain dosa", "dosa", ()),
    ("masala dosa without peanuts", "masala dosa", ("peanut",)),
    ("eggless biryani", "biryani", ("egg",)),
    ("butter chicken, no dairy", "butter chicken", ("dairy",)),
    ("egg fried rice without egg", "egg fried rice", ("egg",)),
    ("veg hakka noodles no soy", "veg hakka noodles", ("soy",)),
    ("dosa for breakfast", "dosa", ()),
    ("nuts nahi chahiye, idli sambar", "idli sambar", ("peanut", "tree_nut")),
    ("vegetarian pizza", "pizza", ()),
]


def test_the_wordings_are_new():
    samples = {one.text.lower() for one in sample_requests()}
    assert len(ONLY_RULES) + len(WITH_A_DISH) >= 20
    assert not samples & {one[0].lower() for one in (*ONLY_RULES, *WITH_A_DISH)}


# The words


@pytest.mark.parametrize(("query", "diet", "avoid"), ONLY_RULES)
def test_words_that_name_no_dish(query, diet, avoid):
    assert read_query(query, MENU) == Asked(None, diet, False, avoid)


@pytest.mark.parametrize(("query", "dish", "avoid"), WITH_A_DISH)
def test_the_dish_stays(query, dish, avoid):
    asked = read_query(query, MENU)
    assert (asked.query, asked.avoid) == (dish, avoid)


@pytest.mark.parametrize("name", sorted(MENU))
def test_a_name_from_the_menu_is_never_changed(name):
    for query in (name, name.lower(), name.partition(" (")[0]):
        assert read_query(query, MENU) == Asked(query)


def test_no_word_that_we_take_out_is_in_the_name_of_a_dish():
    ours = {word.removesuffix("s") for word in MEALS | DIET_WORDS | ALLERGY_TALK}
    assert ours & {word for name in MENU for word in split_words(name)} == {"veg"}
    for name in MENU:  # and the allergy reader itself changes no name
        words = [word for word in split(name) if word[0].isalnum()]
        assert words == re.findall(r"[a-z0-9]+", name.lower())


@pytest.mark.parametrize("query", ["pizza", "sort an array", "vegan", "peanut", "with egg", None])
def test_other_words_bring_no_rule(query):
    assert not read_query(query, MENU).has_rules


def test_meat_and_both():
    assert read_query("non veg khana", MENU) == Asked(None, meat_only=True)
    assert read_query("non-veg biryani", MENU) == Asked("biryani", meat_only=True)
    assert read_query("veg or non veg", MENU) == Asked(None)
    assert read_query("non jain food", MENU) == Asked(None)


def test_a_diet_only_gets_stricter():
    allowed = [DIET_ALLOWS[diet] for diet in DIETS_BY_STRICTNESS]
    assert all(loose >= strict for loose, strict in zip(allowed, allowed[1:], strict=False))
    for saved in DIETS_BY_STRICTNESS:
        for said in DIETS_BY_STRICTNESS:
            place = DIETS_BY_STRICTNESS.index
            assert place(stricter_diet(saved, said)) == max(place(saved), place(said))
        assert stricter_diet(saved, None) == saved
    assert stricter_diet(None, "veg") is None


# Through /mcp, as Claude, Cursor or another AI


def rules_broken(dish_id: str, diet: str | None, allergens) -> list[str]:
    return raw.broken_food_rules({"diet": diet or "nonveg"}, {*allergens}, raw.DISHES[dish_id])


def all_dishes(answer: dict) -> list[str]:
    dishes = [
        *answer["picks"],
        *(one for place in answer["restaurants"] for one in place["dishes"]),
    ]
    if answer["no_match"]:
        dishes += answer["no_match"]["alternatives"]
    return [dish["dish_id"] for dish in dishes]


def test_other_ais_get_dishes_for_these_words(server):
    assistant = Assistant(server, eval_token())
    for query, diet, avoid in ONLY_RULES:
        answer = assistant.call("search_restaurants", query=query)
        assert len(answer["picks"]) == 3, query
        assert not [one for one in all_dishes(answer) if rules_broken(one, diet, avoid)], query
        if avoid:
            assert "No listed" in answer["allergy_note"]


@pytest.mark.parametrize(
    ("diet", "allergens"),
    [("jain", ["gluten"]), ("veg", ["dairy", "peanut"]), ("eggetarian", []), ("nonveg", ["egg"])],
)
def test_no_word_loosens_the_saved_rules(server, diet, allergens):
    assistant = Assistant(server, eval_token(diet=diet, allergens=allergens))
    looser = ["non veg khana", "non jain food", "not vegetarian", "veg or non veg", "meat"]
    looser += [
        "with egg",
        "I am not allergic to gluten",
        "peanuts are ok",
        "no allergy",
        "any diet",
    ]
    for query in (*looser, *(one[0] for one in (*ONLY_RULES, *WITH_A_DISH))):
        answer = assistant.call("search_restaurants", query=query)
        assert not [one for one in all_dishes(answer) if rules_broken(one, diet, allergens)], query


def test_a_real_dish_and_one_that_nobody_sells(server):
    assistant = Assistant(server, eval_token())
    for query in ("masala dosa without peanuts", "nuts nahi chahiye, idli sambar"):
        picks = assistant.call("search_restaurants", query=query)["picks"]
        dish = "Masala Dosa" if "dosa" in query else "Idli Sambar"
        assert picks and all(dish in pick["name"] for pick in picks)
    plain = assistant.call("search_restaurants", query="masala dosa")
    assert plain == assistant.call("search_restaurants", query="masala dosa for dinner")
    for query in ("pizza", "vegetarian pizza", "pizza for dinner, no nuts"):
        answer = assistant.call("search_restaurants", query=query)
        assert answer["picks"] == [] and answer["no_match"]["removed_by"] == ["query"], query
        assert "No restaurant in Bengaluru has a dish with this name." in str(answer)


def test_a_dish_that_has_what_they_avoid(server):
    assistant = Assistant(server, eval_token(city="Delhi"))
    answer = assistant.call("search_restaurants", query="egg fried rice without egg")
    assert answer["picks"] == [] and answer["no_match"]["blocked_dish"] == "Egg Fried Rice"
    assert not [one for one in all_dishes(answer) if rules_broken(one, None, ["egg"])]


def test_only_dishes_with_meat(server):
    answer = Assistant(server, eval_token()).call("search_restaurants", query="non veg khana")
    assert answer["picks"]
    assert all(raw.DISHES[one]["veg_type"] == "nonveg" for one in all_dishes(answer))
    veg = Assistant(server, eval_token(diet="veg"))
    refused = veg.call("search_restaurants", query="non veg khana")
    assert refused["picks"] == [] and refused["no_match"]["removed_by"] == ["food_rules"]


# In Genie's chat, with a fake AI that sends the whole sentence as a dish

SAID_IN_CHAT = [
    ("I'd like a vegetarian lunch please", "vegetarian lunch", "veg", ()),
    ("any gluten free breakfast?", "gluten free breakfast", None, ("gluten",)),
    ("what's good for dinner without shellfish", "dinner without shellfish", None, ("shellfish",)),
    ("suggest a nut-free lunch", "nut-free lunch", None, ("peanut", "tree_nut")),
    ("aaj raat ka khana, doodh nahi", "raat ka khana doodh nahi", None, ("dairy",)),
    ("shakahari khana dikhao", "shakahari khana", "veg", ()),
    ("kuch veg chahiye bina gluten ke", "veg khana bina gluten", "veg", ("gluten",)),
    ("eggless kuch bhi chalega", "eggless khana", None, ("egg",)),
    ("non veg khana chahiye", "non veg khana", None, ()),
]


@pytest.mark.parametrize(("text", "query", "diet", "avoid"), SAID_IN_CHAT)
def test_genie_shows_dishes_at_once(server, play, text, query, diet, avoid):
    chat = open_chat(server, diet="nonveg", no_allergies=True)
    ask(chat, play, text, look(query=query))
    assert len(shown(chat)) == 3, text_of(chat)
    assert "with this name" not in text_of(chat) and "is naam" not in text_of(chat)
    assert not [one for one in shown(chat) if rules_broken(one, diet, avoid)]


def test_the_usual_budget_counts_for_a_rough_wish(server, play):
    chat = open_chat(server, diet="nonveg", no_allergies=True, budget=250)
    ask(chat, play, "a vegetarian lunch", look(query="vegetarian lunch"))
    assert shown(chat) and all(raw.DISHES[one]["price"] <= 250 for one in shown(chat))


def test_only_a_meal_is_no_clue_so_genie_asks(server, play):
    chat = open_chat(server, diet="nonveg", no_allergies=True)
    ask(chat, play, "I want dinner", look(query="dinner"))
    assert shown(chat) == [] and "What sounds good" in text_of(chat)


def test_a_rule_that_only_the_ai_sent_is_not_dropped():
    assert without_empty_query({"query": "jain food"}, "dinner") == {"query": "jain food"}
    assert without_empty_query({"query": "gluten free food"}, "dinner")["query"]
    assert without_empty_query({"query": "veg food"}, "veg food please") == {"veg_only": True}


# A spice level counts only when somebody asked for it


@pytest.mark.parametrize("invented", [{"spice_min": 0}, {"spice_min": 2}, {"spice_max": 5}])
@pytest.mark.parametrize("text", ["butter chicken for my family", "ek butter chicken bhej do"])
def test_an_invented_spice_level_is_dropped(server, play, invented, text):
    chat = open_chat(server, diet="nonveg", no_allergies=True)
    ask(chat, play, text, look(query="butter chicken", **invented))
    assert "spice level" not in text_of(chat)
    assert chat.page()["wishes"] == []


SPICE_WORDS = [
    "something spicy",
    "not too hot please",
    "mild food",
    "extra fiery noodles",
    "kuch teekha",
    "kam mirch wala",
    "chatpata khana",
    "तीखा खाना",
    "காரம் வேண்டும்",  # Tamil: we can't read it, so the AI is believed
]


@pytest.mark.parametrize("text", SPICE_WORDS)
def test_a_real_spice_wish_counts(text):
    assert mentions_spice(text)
    assert without_invented_spice({"spice_min": 4}, {}, text) == {"spice_min": 4}


def test_a_spice_wish_from_earlier_still_counts(server, play):
    chat = open_chat(server, diet="nonveg", no_allergies=True)
    ask(chat, play, "something spicy", look(spice_min=4))
    ask(chat, play, "under 300 please", look(last="change", max_price=300))
    assert shown(chat) and all(
        raw.DISHES[one]["spice_level"] >= 4 and raw.DISHES[one]["price"] <= 300
        for one in shown(chat)
    )
    # The AI repeats the old wish, or sends another level that nobody asked for
    for spice in ({"spice_min": 4}, {"spice_min": 1}):
        ask(chat, play, "faster ones", look(last="change", prefer="quick", **spice))
        assert all(raw.DISHES[one]["spice_level"] >= 4 for one in shown(chat)), spice


def test_a_spice_button_still_counts(server, play):
    chat = open_chat(server, diet="nonveg", no_allergies=True)
    ask(chat, play, "something nice", look())
    chat.say("Mild")  # the words of the button, without AI
    assert shown(chat) and all(raw.DISHES[one]["spice_level"] <= 2 for one in shown(chat))
    ask(chat, play, "under 350", look(last="change", max_price=350))
    assert shown(chat) and all(raw.DISHES[one]["spice_level"] <= 2 for one in shown(chat))
