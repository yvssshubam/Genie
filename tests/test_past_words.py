""" "My usual", "the same as last time" and "what should I eat?": our own code reads these."""

import json
from pathlib import Path

import pytest

from app.policy.past_words import (
    agrees_to_add,
    asks_for_past_order,
    asks_what_to_eat,
    meal_said,
    speaks_of_past_orders,
)

USUAL = [
    "my usual",
    "My usual please!",
    "the usual",
    "order my usual",
    "Order my usual, please",
    "Hey Genie, can I have my usual?",
    "I want my usual order",
    "I'd like my usual today",
    "get me the usual",
    "what's my usual?",
    "what is my usual order",
    "what do I usually order?",
    "I'm hungry, my usual please",
    "mera usual",
    "mera usual order kar do",
    "mera usual mangwa do",
    "wahi hamesha wala",
    "hamesha wala order kar do",
    "jo main hamesha khata hoon",
    "wahi jo hamesha mangwata hoon",
]
LAST = [
    "the same as last time",
    "same as last time",
    "Same as last time, please.",
    "order the same as last time",
    "the same thing as last time",
    "I want the same dish as last time",
    "same order as last time",
    "what I had last time",
    "order what I had last time",
    "what did I order last time?",
    "what did I have last time",
    "repeat my last order",
    "reorder my last order",
    "order my last order again",
    "pichli baar wala",
    "pichli baar jaisa hi",
    "wahi jo pichli baar mangaya tha",
    "last time wala order kar do",
    "pichla order phir se kar do",
    "पिछली बार वाला",
]
WHAT_TO_EAT = [
    "what should I eat?",
    "What should I eat",
    "what should i eat today?",
    "hey genie, what should I eat tonight?",
    "what should I order?",
    "what should I have for dinner?",
    "what shall we eat",
    "I don't know what to eat",
    "I'm hungry, what should I eat?",
    "suggest something for me",
    "please suggest something for me",
    "suggest me something",
    "recommend something for me",
    "pick something for me",
    "what do you suggest for me?",
    "kya khaun?",
    "aaj kya khaun",
    "main kya khaun aaj",
    "mujhe kya khana chahiye",
    "mere liye kuch suggest karo",
    "kuch suggest karo mere liye",
    "क्या खाऊं",
]
# Each of these already has its own answer, or says more than our code reads.
NEITHER = [
    "something nice",
    "suggest something",
    "something for me",
    "make it two",
    "order from Spice House 7, whatever they recommend",
    "order from Dosa Junction 7, whatever they recommend",
    "whatever they recommend",
    "what do you recommend at Dosa Junction 7?",
    "you choose",
    "pick for me",
    "surprise me",
    "anything is fine",
    "kuch accha",
    "kuch bhi",
    "aap batao",
    "I'm hungry",
    "yes",
    "not these",
    "the same one",
    "one more",
    "same restaurant, something spicy",
    "keep my usual budget",
    "my usual budget",
    "something unusual",
    "not my usual",
    "where is my order?",
    "cancel my last order",
    "my last order was cold",
    "last time it was cold",
    "what can you do?",
    "what should I do?",
    "what should I eat to lose weight?",
    "my usual and a coke",
    "my usual but spicier",
    "my usual without onion",
    "a masala dosa like last time",
    "kya hai menu mein",
]


@pytest.mark.parametrize("text", USUAL)
def test_asks_for_the_usual(text):
    assert asks_for_past_order(text) == "usual"
    assert not asks_what_to_eat(text)


@pytest.mark.parametrize("text", LAST)
def test_asks_for_the_last_order(text):
    assert asks_for_past_order(text) == "last"
    assert not asks_what_to_eat(text)


@pytest.mark.parametrize("text", WHAT_TO_EAT)
def test_asks_what_to_eat(text):
    assert asks_what_to_eat(text)
    assert asks_for_past_order(text) is None


@pytest.mark.parametrize("text", NEITHER)
def test_everything_else_goes_on_as_before(text):
    assert asks_for_past_order(text) is None
    assert not asks_what_to_eat(text)


def test_none_of_the_sample_requests_is_read_here():
    rows = json.loads(Path("data/intents.json").read_text(encoding="utf-8"))
    assert len(rows) == 40
    for row in rows:
        assert asks_for_past_order(row["text"]) is None, row["text"]
        assert not asks_what_to_eat(row["text"]), row["text"]
        assert not speaks_of_past_orders(row["text"]), row["text"]


@pytest.mark.parametrize(
    "text",
    [
        "my usual, no peanuts",
        "my usual without peanuts",
        "my usual but I'm allergic to nuts",
        "mera usual, moongphali nahi",
        "my usual please, no dairy or gluten",
    ],
)
def test_an_allergy_beside_it_changes_nothing(text):
    """The allergy itself is saved before this, and counts for the same answer."""
    assert asks_for_past_order(text) == "usual"


def test_an_allergy_beside_the_question_what_to_eat():
    assert asks_what_to_eat("what should I eat? no peanuts please")
    assert not asks_what_to_eat("what should I eat? something with peanuts")


@pytest.mark.parametrize(
    "text, words",
    [
        ("what should I eat for breakfast?", "For breakfast"),
        ("what should I eat for lunch?", "For lunch"),
        ("what should I have for dinner", "For dinner"),
        ("what should I eat tonight", "For dinner"),
        ("aaj dinner mein kya khaun", "For dinner"),
        ("what should I eat?", None),
    ],
)
def test_the_meal_that_they_name(text, words):
    assert asks_what_to_eat(text)
    assert meal_said(text) == words


@pytest.mark.parametrize(
    "text", ["my usual and a coke", "same as last time but spicier", "what were my past orders?"]
)
def test_the_ai_is_told_when_it_can_t_know(text):
    assert speaks_of_past_orders(text)


@pytest.mark.parametrize("text", ["something nice", "my usual budget is fine", "make it two"])
def test_and_not_told_otherwise(text):
    assert not speaks_of_past_orders(text)


def test_yes_to_shall_i_add_it():
    for text in ("yes", "Yes please", "ok", "haan", "add it", "yes, add it", "haan, daal do"):
        assert agrees_to_add(text), text
    for text in ("no", "yes but make it two", "add a samosa", "is it spicy?", "yes?", "add"):
        assert not agrees_to_add(text), text
