"""Which allergies our code reads from a message, before any AI. No database."""

import pytest

from app.policy.allergy_words import DISH_WORDS, allergens_of, allergies_said
from app.policy.food_rules import ALLERGENS
from app.policy.safety import base_name
from app.seed import read_json

NUTS = ["peanut", "tree_nut"]


@pytest.mark.parametrize("allergen", ALLERGENS)
@pytest.mark.parametrize(
    "sentence",
    [
        "a snack, no {}",
        "a snack without {} please",
        "something {} free",
        "Something spicy, {}-free!",
        "I'm allergic to {}",
        "my son has a {} allergy, what can he eat?",
        "I can't eat {}",
        "we don't eat {}",
        "nothing with {} in it",
        "{} nahi, kuch spicy do",
        "mujhe {} se allergy hai",
    ],
)
def test_each_of_the_seven(allergen, sentence):
    assert allergies_said(sentence.format(ALLERGENS[allergen].lower())) == [allergen]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Several at once
        ("no nuts", NUTS),
        ("no peanuts, milk or egg", ["dairy", "egg", "peanut"]),
        ("I'm allergic to peanuts and milk, something spicy", ["dairy", "peanut"]),
        ("no peanuts and no soy", ["peanut", "soy"]),
        ("peanut and milk allergy", ["dairy", "peanut"]),
        ("nut and dairy free", ["dairy", *NUTS]),
        ("no onion, garlic or peanuts", ["peanut"]),
        ("allergic to sesame, peanuts and egg", ["egg", "peanut"]),
        ("allergic to tree nuts", ["tree_nut"]),
        # Other words for them
        ("groundnut allergy", ["peanut"]),
        ("no cashews please", ["tree_nut"]),
        ("I am lactose intolerant", ["dairy"]),
        ("she is coeliac", ["gluten"]),
        ("an eggless dessert", ["egg"]),
        ("no prawns", ["shellfish"]),
        ("no peanut butter", ["peanut"]),
        ("bina moongphali ke kuch do", ["peanut"]),
        ("moongphali ke bina", ["peanut"]),
        ("peanut na ho", ["peanut"]),
        # Other ways to say it
        ("no penuts", ["peanut"]),
        ("I’m alergic to glutten", ["gluten"]),
        ("can not have milk products", ["dairy"]),
        ("please don't give me anything with nuts", NUTS),
        ("make sure it doesn't have egg", ["egg"]),
        ("no dish that has soy", ["soy"]),
        ("peanuts make me sick", ["peanut"]),
        ("anything but peanuts", ["peanut"]),
        ("without any traces of peanut", ["peanut"]),
        ("not a single peanut", ["peanut"]),
        ("peanuts are not allowed", ["peanut"]),
        ("milk doesn't suit me", ["dairy"]),
        ("I react badly to peanuts", ["peanut"]),
        ("I get a rash from peanuts", ["peanut"]),
        ("mujhe doodh se allergy hai", ["dairy"]),
        ("hi genie! nut allergy here, need lunch", NUTS),
        ("snack (no peanuts)", ["peanut"]),
        ("NO PEANUTS", ["peanut"]),
        ("something spicy\nno peanuts", ["peanut"]),
        ("My allergies: peanuts, soy", ["peanut", "soy"]),
        ("does it have peanuts? I'm allergic", ["peanut"]),
        ("no i have a nut allergy", NUTS),
        ("a snack no nuts nut allergy", NUTS),
        # Together with an order
        ("bhel puri, I'm allergic to peanut", ["peanut"]),
        ("I'm allergic to peanuts, butter chicken please", ["peanut"]),
        ("no peanuts, paneer please", ["peanut"]),
        ("egg curry, nut free", NUTS),
        ("make it two, no peanuts", ["peanut"]),
        ("yes but no milk", ["dairy"]),
        # One is fine, another one is not
        ("I'm not allergic to peanuts but to soy", ["soy"]),
        ("I can eat peanuts now but not milk", ["dairy"]),
        ("allergic to nuts, paneer is fine", NUTS),
    ],
)
def test_what_they_said(text, expected):
    assert allergies_said(text) == sorted(expected)


@pytest.mark.parametrize(
    "text",
    [
        # Food they want
        "peanut chikki please",
        "2 butter chicken and an egg curry",
        "something with paneer",
        "extra cheese",
        "make it two",
        # "No" as an answer, or to a dish and not to what is in it
        "no, butter chicken",
        "no butter chicken, dal please",
        "no egg fried rice",
        "no, the paneer one",
        "not the egg one",
        "no give me the paneer",
        "no thanks, paneer tikka",
        "don't forget the egg curry",
        "no chicken, paneer please",
        "swap the paneer for something less spicy",
        "remove the paneer",
        # "No" to something else
        "no onion",
        "not spicy, with paneer",
        "not too spicy",
        "nothing better?",
        "not what I want",
        "no pasta",
        "a mild one, not bitter",
        "no coconut milk",
        "free delivery",
        # No allergy
        "I have no allergies, egg curry please",
        "I'm not allergic to peanuts",
        "I am no longer allergic to soy",
        "I don't have a peanut allergy",
        "no nut allergy here",
        "please remove the peanut allergy",
        "I can eat peanuts now",
        "why don't you have paneer?",
        "is there milk in the custard?",
        "I can't decide between paneer and egg curry",
        "no idea, maybe paneer",
        "no problem, 2 egg curry",
        # Not one of the seven
        "I'm allergic to fish",
        "no mushrooms",
        "",
        "...",
    ],
)
def test_no_new_allergy(text):
    assert allergies_said(text) == []


def test_every_dish_with_an_allergen_in_its_name_is_known_as_a_dish():
    """ "No butter chicken" is about a dish. So the word after "butter" must be in our list."""
    for name in {base_name(dish["name"]).lower() for dish in read_json("dishes.json")}:
        words = name.split()
        for word, after in zip(words, words[1:], strict=False):
            if allergens_of(word) and not allergens_of(after):
                assert after in DISH_WORDS, name
