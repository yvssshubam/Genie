"""The wishes of a chat as tags, and what a message says about an allergy. No database."""

import pytest

from app.genie.find import without_empty_query
from app.genie.waiter import plan
from app.policy.chat_words import allergies_taken_back
from app.policy.wish_tags import wish_tags, without_wish
from app.services.chat_state import ChatState, after_order


@pytest.mark.parametrize(
    ("search", "label"),
    [
        ({"spice_max": 2}, "Mild"),
        ({"spice_min": 0, "spice_max": 2}, "Mild"),
        ({"spice_min": 4}, "Spicy"),
        ({"spice_min": 4, "spice_max": 5}, "Spicy"),
        ({"spice_min": 2, "spice_max": 3}, "Mildly spicy"),
        ({"spice_max": 3}, "Spice 3 or less"),
        ({"spice_min": 3}, "Spice 3 or more"),
        ({"spice_min": 3, "spice_max": 3}, "Spice 3"),
        ({"spice_min": 1, "spice_max": 3}, "Spice 1 to 3"),
        ({"max_price": 300}, "Under ₹300"),
        ({"max_eta_minutes": 30}, "Within 30 min"),
        ({"min_rating": 4.0}, "Rated 4 or more"),
        ({"cuisine": "Desserts"}, "Desserts"),
        ({"prefer": "quick"}, "Quick"),
        ({"prefer": "cheapest"}, "Cheapest"),
    ],
)
def test_the_words_on_a_tag(search, label):
    assert [tag.label for tag in wish_tags(search)] == [label]


def test_only_the_fixed_wishes_are_tags():
    search = {"query": "dosa", "restaurant_name": "Dosa Co 25", "city": "Delhi", "veg_only": True}
    assert wish_tags(search) == []
    assert [tag.name for tag in wish_tags({**search, "max_price": 300})] == ["max_price"]


def test_spice_is_one_wish():
    search = {"spice_min": 2, "spice_max": 3, "max_price": 300}
    assert [tag.name for tag in wish_tags(search)] == ["spice", "max_price"]
    assert without_wish(search, "spice") == {"max_price": 300}
    assert without_wish(search, "cuisine") == search


def test_a_message_without_a_wish_keeps_the_record():
    record = {"spice_max": 2, "max_price": 300, "cuisine": "South Indian"}
    memory = ChatState(last_search={**record, "query": "dosa", "city": "Delhi"})
    for last in ("new", "change"):
        find = plan(memory, "suggest something", {}, last=last)
        assert record.items() <= find.search.items() and find.question is None
    # The dish and the city were only for that one search.
    assert plan(memory, "suggest something", {}).search == record
    # "Something light" says what they want now, so the earlier taste ends.
    assert plan(memory, "something light", {}, feeling="light").search == {"max_price": 300}


def test_what_is_left_after_an_order():
    state = ChatState(
        last_search={"max_price": 300},
        budget=300,
        budget_is_wish=True,
        budget_asked=True,
        pending_quantity=2,
        last_changed="D0001",
        low_ratings_said=["R001"],
    )
    assert after_order(state) == ChatState(budget_asked=True, low_ratings_said=["R001"])
    state.budget_is_wish = False  # set in the box, for the whole chat
    assert after_order(state).budget == 300


@pytest.mark.parametrize("query", ["something", "Something else", "no onion", "good food", "a"])
def test_words_that_name_no_dish(query):
    assert without_empty_query({"query": query, "spice_max": 2}) == {"spice_max": 2}


@pytest.mark.parametrize("query", ["masala dosa", "some rice", "sweet lassi", "noodles"])
def test_words_that_name_a_dish(query):
    assert without_empty_query({"query": query}) == {"query": query}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I can eat peanuts now", ["peanut"]),
        ("i can have milk again", ["dairy"]),
        ("I'm not allergic to peanuts anymore", ["peanut"]),
        ("I am no longer allergic to soy", ["soy"]),
        ("I don’t have a peanut allergy", ["peanut"]),
        ("please remove the peanut allergy", ["peanut"]),
        ("remove peanuts from my allergies", ["peanut"]),
        ("forget about my egg allergy", ["egg"]),
        ("peanuts are fine now", ["peanut"]),
        ("nuts are ok again", ["peanut", "tree_nut"]),
        # Not taken back, or something else is in the message too.
        ("I'm allergic to peanuts", []),
        ("no peanuts please", []),
        ("can I have peanuts?", []),
        ("remove the peanut chikki", []),
        ("I can eat spicy food now", []),
        ("I'm not allergic to peanuts but to soy", []),
        ("remove the peanut allergy, I meant egg", []),
        ("I can't eat peanuts now", []),
    ],
)
def test_an_allergy_that_is_taken_back(text, expected):
    assert allergies_taken_back(text) == expected
