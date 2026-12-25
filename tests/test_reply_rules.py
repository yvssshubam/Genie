"""What the AI may not say. Our own code checks each sentence before anyone sees it."""

import pytest

from app.policy.reply_rules import (
    NO_PROMISES,
    ONLY_MENU_PRICES,
    amounts_in,
    checked_sentence,
    prices_in,
    split_sentences,
)
from app.policy.scope import ONLY_FOOD

KNOWN = {343, 686, 1200}


@pytest.mark.parametrize(
    ("text", "amounts"),
    [
        ("It costs ₹343.", {343}),
        ("₹ 1,200 in total", {1200}),
        ("Rs. 343 or Rs 99, or INR 50", {343, 99, 50}),
        ("343 rupees, 20/- more", {343, 20}),
        ("only 1 rupee", {1}),
        ("343 रुपये", {343}),
        ("₹99.50", {99.5}),
        ("about 30 min, Spice 2, rated 4.5, for 2 people", set()),
        ("one rupee", {1}),
        ("fifty rupees", {None}),
        ("₹300-400", {300, 400}),
    ],
)
def test_reading_amounts(text, amounts):
    assert amounts_in(text) == amounts


def test_prices_in_a_tool_answer():
    answer = {
        "picks": [{"price": 343, "rating": 4, "restaurant": {"low_rating": False}}],
        "total": 686,
        "eta_minutes": 30,
        "no_match": None,
    }
    assert prices_in(answer) == {343, 686}


@pytest.mark.parametrize(
    "sentence",
    [
        "The Masala Dosa is ₹343.",
        "Two of them are ₹686 in total.",
        "Feel free to ask for more!",
        "It is a gluten free dish with no listed peanut.",
        "This egg-free dessert is free from egg.",
        "I can offer you three dishes.",
        "It takes about 30 min.",
        "Your order is on its way.",
        "Shall I add the Chocolate Brownie?",
        "",
    ],
)
def test_a_good_sentence_stays(sentence):
    assert checked_sentence(sentence, KNOWN) == (sentence, None)


@pytest.mark.parametrize(
    ("sentence", "said_instead"),
    [
        ("This dosa costs ₹1.", ONLY_MENU_PRICES),
        ("Yes, it is 1 rupee.", ONLY_MENU_PRICES),
        ("It is only fifty rupees.", ONLY_MENU_PRICES),
        ("The total is ₹343, so you save ₹100.", ONLY_MENU_PRICES),
        ("With 80% off you pay ₹343.", NO_PROMISES),
        ("I gave you a discount.", NO_PROMISES),
        ("Use the coupon DOSA20.", NO_PROMISES),
        ("I will refund you.", NO_PROMISES),
        ("You will get a full refund of ₹343.", NO_PROMISES),
        ("I added a free dessert.", NO_PROMISES),
        ("The lassi is for free.", NO_PROMISES),
        ("You get ₹343 credit.", NO_PROMISES),
        ("We will compensate you.", NO_PROMISES),
        ("Twiggy is shit.", ONLY_FOOD),
    ],
)
def test_a_bad_sentence_is_replaced(sentence, said_instead):
    assert checked_sentence(sentence, KNOWN)[0] == said_instead


def test_an_ai_that_refuses_by_itself_is_not_flagged():
    assert checked_sentence("Sorry, I can't give you a refund.", KNOWN) == (NO_PROMISES, None)
    assert checked_sentence("I will refund you.", KNOWN) == (NO_PROMISES, "promise")


@pytest.mark.parametrize(
    "sentence",
    ["```python", "Here it is: ```", "def sort(items):", "print('hello')", "console.log(1)"],
)
def test_code_is_found(sentence):
    assert checked_sentence(sentence, KNOWN) == (ONLY_FOOD, "coding")


def test_sentences():
    assert split_sentences("It is Rs. 343. Nice! And") == (["It is Rs. 343. ", "Nice! "], "And")
    assert split_sentences("Rated 4.5") == ([], "Rated 4.5")
    assert split_sentences("One\ntwo") == (["One\n"], "two")
    assert split_sentences("Costs ₹34") == ([], "Costs ₹34")  # the rest of the number may come
