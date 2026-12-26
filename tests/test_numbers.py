"""Number words become digits: a microphone writes "teen sau", and a person means 300."""

import pytest

from app.policy.chat_words import chosen_number, read_budget, read_quantity
from app.policy.hinglish_rules import limits_said
from app.policy.numbers import with_digits

HUNDREDS = {
    "sau": 100,
    "teen sau": 300,
    "tin sau": 300,
    "paanch sau": 500,
    "chaar sau": 400,
    "chhe sau": 600,
    "dedh sau": 150,
    "dhai sau": 250,
    "dhaai sau": 250,
    "adhai sau": 250,
    "sava sau": 125,
    "sawa do sau": 225,
    "paune do sau": 175,
    "sadhe teen sau": 350,
    "saadhe teen sau": 350,
    "ek sau pachas": 150,
    "do sau pachaas": 250,
    "teen sau pachhattar": 375,
    "do sau ninyanve": 299,
    "ek hazaar": 1000,
    "dedh hazar": 1500,
    "dhai hajaar": 2500,
    "do hazaar paanch sau": 2500,
    "2 sau": 200,
    "1.5 hazar": 1500,
    "a hundred": 100,
    "three hundred": 300,
    "one hundred fifty": 150,
    "one hundred and fifty": 150,
    "two hundred fifty": 250,
    "two hundred and seventy-five": 275,
    "one fifty": 150,
    "two fifty": 250,
    "four ninety nine": 499,
    "fifteen hundred": 1500,
    "a thousand": 1000,
    "two thousand five hundred": 2500,
    "one thousand two hundred fifty": 1250,
}
SMALL = {"fifty": 50, "ninety nine": 99, "twenty-five": 25, "eighty": 80}
HINDI_SMALL = {"pachas": 50, "assi": 80, "nabbe": 90, "saath": 60, "pachees": 25}


@pytest.mark.parametrize(("words", "number"), (HUNDREDS | SMALL).items())
def test_a_price_in_words_is_read_as_with_digits(words, number):
    assert with_digits(words) == str(number)
    assert read_budget(f"something spicy under {words} rupees") == number
    assert read_budget(f"kuch teekha {words} rupaye ke andar") == number
    assert read_budget(words, was_asked=True) == number


@pytest.mark.parametrize(("words", "number"), (HUNDREDS | HINDI_SMALL).items())
def test_the_search_gets_the_limit_of_a_hinglish_message(words, number):
    said = f"kuch teekha dikhao {words} rupaye ke andar"
    assert limits_said(said).get("max_price") == number


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("kuch bees minute mein chahiye", 20),
        ("mujhe pachees minute ke andar chahiye", 25),
        ("tees minute mein kuch de do", 30),
        ("paintalis minute mein kuch de do", 45),
        ("kuch thirty minutes ke andar chahiye", 30),
        ("saath minute ke andar kuch de do", 60),
    ],
)
def test_minutes_in_words(text, minutes):
    limits = limits_said(text)
    assert limits["max_eta_minutes"] == minutes and "max_price" not in limits
    assert read_budget(text) is None


def test_a_price_and_minutes_stay_two_numbers():
    assert limits_said("teen sau ke andar aur bees minute mein kuch do") == {
        "max_price": 300,
        "max_eta_minutes": 20,
    }
    assert with_digits("under two hundred twenty minutes") == "under 200 20 mins"
    assert read_budget("under two hundred and in twenty minutes") == 200


@pytest.mark.parametrize(
    "text",
    [
        "make it two",
        "haan do",
        "dosa do",
        "mujhe do dosa do",
        "das log",  # it can be a name too
        "chai ke saath samosa",
        "idli aur saath mein chutney",
        "one dosa and two idlis",
        "within one day",
        "is there a dish for two",
    ],
)
def test_other_words_are_not_touched(text):
    assert with_digits(text) == text


def test_the_dishes_after_a_price_are_not_a_part_of_it():
    assert with_digits("under three hundred two dosas") == "under 300 two dosas"
    assert with_digits("teen sau ke andar do dosa") == "300 ke andar do dosa"
    assert with_digits("teen sau do") == "300 do"  # "give me one for 300"
    assert with_digits("two hundred five rupees") == "205 rupees"


def test_more_than_one_price_is_still_not_clear():
    for text in ("do sau ya teen sau tak", "between two hundred and three hundred"):
        assert read_budget(text) is None


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("Make it three.", 3),
        ("Teen kar do.", 3),
        ("Isko paanch kar do", 5),
        ("Make it twelve", 12),
        ("Barah kar do", 12),
        ("Make it twenty five", 25),
        ("do plate", 2),
        ("make it two hundred", None),
    ],
)
def test_a_quantity_in_words(text, number):
    assert read_quantity(text) == number


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("option two", 2),
        ("number three please", 3),
        ("number ek", 1),
        ("option do", 2),
        ("doosra wala", 2),
        ("Number two.", 2),
        ("number two or number three", None),
    ],
)
def test_the_number_of_a_dish_in_words(text, number):
    assert chosen_number(text, 3) == number
