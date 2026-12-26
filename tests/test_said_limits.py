"""The price and the time that a search uses are the ones the person said, and no others.

The AI sends the filters of a search, and it can be wrong: it also reads the older messages.
"""

import pytest

from app.db.models import Dish
from app.db.session import transaction
from app.genie.find import without_invented_time
from app.policy.chat_words import price_said
from app.policy.hinglish_rules import minutes_said
from tests.helpers import open_chat
from tests.test_chat import DOSA, add
from tests.test_chat_wishes import tags
from tests.test_waiter import ask, look, shown, text_of

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

SPOKEN = (
    "I am allergic to peanuts and dairy. Find me something mild and quick under two hundred and "
    "fifty rupees. Thank you."
)


def prices(chat) -> list[int]:
    with transaction() as db:
        return [db.get_one(Dish, dish_id).price for dish_id in shown(chat)]


@pytest.mark.parametrize(
    "words",
    [
        "something mild under 250",
        "Something mild, under two hundred and fifty rupees.",
        "Can you find me something mild under two hundred and fifty rupees?",
        "kuch mild khana dhai sau ke andar",
    ],
)
@pytest.mark.parametrize("sent", [{}, {"max_price": 500}, {"max_price": 600}])
def test_the_said_price_wins_over_the_saved_budget(server, play, words, sent):
    """`sent`: what the AI makes of it, such as nothing at all, or the saved budget."""
    chat = open_chat(server, budget=500)
    ask(chat, play, words, look(spice_max=2, **sent))
    assert prices(chat) and max(prices(chat)) <= 250
    assert "Under ₹250" in tags(chat)


def test_the_said_price_also_counts_for_a_dish_by_its_name(server, play):
    chat = open_chat(server, budget=500)
    ask(chat, play, "jeera rice under two hundred", look(query="jeera rice"))
    assert prices(chat) and max(prices(chat)) <= 200


@pytest.mark.parametrize(
    ("words", "price"),
    [
        ("something mild", None),
        ("around 250", None),
        ("a dosa under 100 and a thali under 300", None),
        ("in under 30 minutes", None),
        ("what do you have under 250?", 250),
        ("not more than two hundred fifty", 250),
    ],
)
def test_which_price_is_clear(words, price):
    assert price_said(words) == price


def test_a_time_from_an_older_order_is_not_used_again(server, play):
    """The real case: "in 30 min" was said a day before, for an order that was placed. The AI still
    reads that message, and sent the 30 minutes with a wish that only said "quick"."""
    chat = open_chat(server, budget=500, allergies=["peanut"])
    old = "something spicy under 600, delivered in 30 min"
    ask(chat, play, old, look(spice_min=4, max_price=600, max_eta_minutes=30))
    assert "Within 30 min" in tags(chat)
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    chat.say("yes")
    ask(chat, play, SPOKEN, look(spice_max=2, max_price=250, prefer="quick", max_eta_minutes=30))
    assert "Under ₹250" in tags(chat) and "Within 30 min" not in tags(chat)


@pytest.mark.parametrize(
    "words",
    [
        "something in 30 minutes",
        "30min max",
        "within half an hour",
        "in thirty please",
        "aadhe ghante mein kuch do",
        "तीस मिनट में",
        "something faster",
        "it must be here by 8",
        "காரம் வேண்டும்",  # Tamil: we can't read it, so the AI is believed
    ],
)
def test_a_said_time_counts(words):
    assert without_invented_time({"max_eta_minutes": 30}, {}, words) == {"max_eta_minutes": 30}


@pytest.mark.parametrize("words", [SPOKEN, "something quick", "jaldi kuch do", "2 dosas"])
def test_a_time_that_nobody_said_does_not(words):
    search = {"prefer": "quick", "max_eta_minutes": 30}
    assert without_invented_time(search, {}, words) == {"prefer": "quick"}


def test_mild_and_quick_shows_three_dishes_with_their_times(server, play):
    """What shubam said on 26 December. The slower ones are never called the fastest."""
    chat = open_chat(server, budget=500, allergies=["peanut"])
    ask(chat, play, SPOKEN, look(spice_max=2, max_price=250, prefer="quick", max_eta_minutes=30))
    text = text_of(chat)
    for line in ("Pani Puri (Special), ₹92. Spice 2, about 25 min.", "about 32 min."):
        assert line in text
    assert "These take longer: Chole Bhature (Large) and Jeera Rice (Large)." in text
    assert len(shown(chat)) == text.count(" min. ") == 3 and "fastest" not in text


def test_only_the_quick_ones_are_called_the_fastest(server, play):
    chat = open_chat(server, allergies=["peanut", "dairy"])
    ask(chat, play, "something quick under 250", look(prefer="quick", max_price=250))
    assert "These take longer: " in text_of(chat) or "This one takes longer: " in text_of(chat)
    assert "fastest" not in text_of(chat)
    chat = open_chat(server)
    ask(chat, play, "something quick", look(prefer="quick"))
    assert "all among the fastest that fit" in text_of(chat) and "longer" not in text_of(chat)


def test_in_hinglish_too(server, play):
    chat = open_chat(server, allergies=["peanut", "dairy"])
    ask(chat, play, "jaldi kuch mild do, 250 ke andar", look(spice_max=2))
    assert "Inmein zyada time lagega: Chole Bhature (Large) aur Jeera Rice (Large)." in text_of(
        chat
    )


@pytest.mark.parametrize(
    "words",
    [
        "something mild and quick in 30 minutes under 250",
        "Something mild and quick, within half an hour, under 250.",
        "mild and quick, under thirty minutes and under 250 rupees",
        "jaldi kuch mild do, 30 minute mein, 250 ke andar",
    ],
)
@pytest.mark.parametrize("sent", [{}, {"max_eta_minutes": 30}, {"max_eta_minutes": 60}])
def test_a_said_time_is_a_hard_limit(server, play, words, sent):
    """Also when the AI forgets it or sends another one. Then nothing slower is added."""
    chat = open_chat(server, allergies=["peanut", "dairy"])
    ask(chat, play, words, look(spice_max=2, prefer="quick", max_price=250, **sent))
    assert "Within 30 min" in tags(chat) and len(shown(chat)) == 1
    assert "about 25 min" in text_of(chat) and "longer" not in text_of(chat)


@pytest.mark.parametrize(
    ("words", "minutes"),
    [
        ("in 30 minutes", 30),
        ("within twenty five minutes please", 25),
        ("in under 40 min", 40),
        ("not more than 45 minutes", 45),
        ("in half an hour", 30),
        ("within an hour", 60),
        ("in 20 minutes or in 40 minutes", None),
        ("something quick", None),
        ("under 250", None),
    ],
)
def test_which_time_is_clear(words, minutes):
    assert minutes_said(words) == minutes


def test_a_time_from_earlier_in_the_same_wish_still_counts(server, play):
    chat = open_chat(server)
    ask(chat, play, "something spicy in 40 minutes", look(spice_min=4, max_eta_minutes=40))
    ask(chat, play, "under 300 please", look(last="change", max_price=300, max_eta_minutes=40))
    assert {"Within 40 min", "Under ₹300"} <= {*tags(chat)}
