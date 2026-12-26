""" "Not sweet" and "meetha nahi": Genie leaves out the desserts, unless one is named too.

The AI is a fake that sends only what a real one can send: the search tool has no input for this.
"""

import pytest

from app.policy.chat_words import means_not_sweet, names_sweet
from app.policy.in_hinglish import say_in
from tests.helpers import open_chat
from tests.test_waiter import ask, buttons, dishes_of, last_search, look, text_of


@pytest.fixture
def chat(server):
    """Without the rule, the best rated dishes under 250 are three desserts here."""
    return open_chat(server, diet="veg", allergies=["peanut"])


def cuisines(chat) -> list[str]:
    return [cuisine for _, cuisine in dishes_of(chat)]


def test_the_chat_would_show_desserts(chat, play):
    ask(chat, play, "something under 250", look(max_price=250))
    assert cuisines(chat) == ["Desserts"] * 3


@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("not sweet, under 250", {}),
        ("nothing sweet please, under 250", {}),
        ("under 250, but no desserts", {}),
        ("I don't want something sweet, under 250", {}),
        ("kuch meetha nahi, 250 ke andar", {}),
        ("250 ke andar, meetha mat dena", {}),
        ("मीठा नहीं चाहिए, 250 के अंदर", {}),
        # What an AI may make of it
        ("not sweet, under 250", {"cuisine": "Desserts"}),
        ("not sweet, under 250", {"query": "sweet"}),
        ("not sweet, under 250", {"query": "not sweet"}),
        ("not sweet, under 250", {"prefer": "cheapest"}),
        ("not sweet but quick, under 250", {"prefer": "quick"}),
    ],
)
def test_not_sweet_shows_no_dessert(chat, play, text, sent):
    ask(chat, play, text, look(max_price=250, **sent))
    assert len(cuisines(chat)) == 3 and "Desserts" not in cuisines(chat)
    assert all(dish.price <= 250 for dish, _ in dishes_of(chat))


@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("a dessert, not too sweet, under 250", {"cuisine": "Desserts"}),
        ("not sweet, but gulab jamun is fine", {"query": "gulab jamun"}),
        ("zyada meetha nahi, ek rasmalai", {"query": "rasmalai"}),
        ("teekha nahi, kuch meetha chahiye", {"cuisine": "Desserts"}),
        ("no, something sweet", {"cuisine": "Desserts"}),
    ],
)
def test_a_dessert_that_they_name_is_shown(chat, play, text, sent):
    ask(chat, play, text, look(**sent))
    assert cuisines(chat) and {*cuisines(chat)} == {"Desserts"}


def test_not_these_and_a_new_price_still_leave_them_out(chat, play):
    ask(chat, play, "not sweet, under 250", look(max_price=250))
    first = {dish.id for dish, _ in dishes_of(chat)}
    ask(chat, play, "Not these")
    assert cuisines(chat) and "Desserts" not in cuisines(chat)
    assert not first & {dish.id for dish, _ in dishes_of(chat)}
    ask(chat, play, "under 200", look(max_price=200))
    assert cuisines(chat) and "Desserts" not in cuisines(chat)


def test_a_dessert_later_ends_it(chat, play):
    ask(chat, play, "not sweet, under 250", look(max_price=250))
    ask(chat, play, "now something sweet", look(cuisine="Desserts"))
    assert {*cuisines(chat)} == {"Desserts"} and last_search(chat)["cuisine"] == "Desserts"


@pytest.mark.parametrize("before", [{"cuisine": "Desserts"}, {"query": "gulab jamun"}])
def test_not_sweet_after_a_list_of_desserts(chat, play, before):
    ask(chat, play, "something sweet", look(**before))
    assert {*cuisines(chat)} == {"Desserts"}
    ask(chat, play, "not sweet, show me something else", look(last="more"))
    assert len(cuisines(chat)) == 3 and "Desserts" not in cuisines(chat)


def test_our_question_does_not_offer_sweet(chat, play):
    ask(chat, play, "not sweet", look())
    assert text_of(chat).startswith("What sounds good: something mild or spicy?")
    assert "Sweet" not in buttons(chat)
    ask(chat, play, "Anything is fine")
    assert len(cuisines(chat)) == 3 and "Desserts" not in cuisines(chat)


def test_a_dish_that_is_no_dessert_is_found_as_before(chat, play):
    ask(chat, play, "pav bhaji, not sweet", look(query="pav bhaji"))
    assert cuisines(chat) == ["Street Food"] * len(cuisines(chat)) != []


def test_when_only_desserts_fit_we_say_so(server, play):
    # Their cheapest dessert here costs 100, and everything else 184 or more.
    chat = open_chat(server, diet="jain")
    ask(chat, play, "not sweet, under 150", look(max_price=150))
    assert text_of(chat).startswith("Only desserts match, and you said not sweet.")
    assert cuisines(chat) and "Desserts" not in cuisines(chat)


def test_the_new_sentence_in_hinglish():
    words = "Only desserts match, and you said not sweet."
    assert say_in("hinglish", words) != words


@pytest.mark.parametrize(
    "text",
    [
        "not sweet",
        "not too sweet",
        "nothing sweet",
        "no sweets",
        "without dessert",
        "don't want anything sweet",
        "meetha nahi",
        "meetha nahi chahiye",
        "kuch meetha mat dikhao",
        "bina meethe wala",
        "mithai nahi chahiye",
        "not sweet, from Sweet Corner 85",
    ],
)
def test_a_no_to_sweet(text):
    assert means_not_sweet(text) and not names_sweet(text)


@pytest.mark.parametrize(
    "text",
    [
        "something sweet",
        "kuch meetha",
        "no, something sweet",
        "not these, something sweet",
        "why not something sweet?",
        "not sweet enough",
        "teekha nahi, meetha chahiye",
        "not spicy",
        "not from Sweet Corner 85",
        "not Sweet Corner 85",
        "meetha nahi hai kya?",
    ],
)
def test_no_no_to_sweet(text):
    assert not means_not_sweet(text)
