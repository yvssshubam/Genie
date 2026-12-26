"""Words from a microphone, in English letters: allergies, yes and no, and what is not clear."""

import re

import pytest

from app.db.models import Dish
from app.policy.allergy_words import allergies_said, unclear_allergy
from app.policy.chat_words import is_clear_yes
from app.policy.hinglish_rules import says_no_in_hinglish

HEARD = {
    "peanut": "peanut peenut pinat pinut pinats pinnats moongfali mungphali moongphalli mumfali"
    " singdana seengdana groundnut",
    "tree_nut": "kaju kaaju kaajoo badam badaam baadaam almond aamand akhrot akhroat pista pistaa"
    " pistey cashew kashew walnut",
    "dairy": "doodh dudh dood dahi dahee paneer panir paneeer ghee ghi makhan malaai cheese dairy"
    " milk milak lassi butter",
    "gluten": "gehun gehoon genhu maida maidaa atta sooji suji gluten gluton wheat vheat",
    "egg": "anda ande andaa andey egg eggs agg",
    "soy": "soy soya soyabean soyabin soybean tofu toffu",
    "shellfish": "jhinga jhingaa jheenga jhinge zinga prawn prawns pron prons crab kekda shrimp",
}
SENTENCES = [
    "Mujhe {} se allergy hai.",
    "Main {} nahin khata.",
    "Kuch teekha dikhao, {} nahi chahiye.",
    "Bina {} ke kuch do.",
    "Something spicy, no {}, please.",
    "I'm allergic to {}.",
    "I can't eat {}.",
]


@pytest.mark.parametrize(("name", "words"), HEARD.items())
def test_each_allergen_in_the_spellings_of_a_microphone(name, words):
    for word in words.split():
        for sentence in SENTENCES:
            said = sentence.format(word)
            assert name in allergies_said(said), said
            assert unclear_allergy(said, is_spoken=True) is None, said


@pytest.mark.parametrize(
    "text",
    [
        *("Haan.", "Han", "Haan ji.", "Ji haan", "Haan, order kar do.", "Haan, kar do", "Bilkul."),
        *("Theek hai.", "Thik hai", "Teek hai", "Haan, order kar deejiye.", "Haan mangva do"),
        *("Yes.", "Yes, please.", "Yas", "Okay.", "OK, place it."),
    ],
)
def test_a_yes(text):
    assert is_clear_yes(text) and not says_no_in_hinglish(text)


@pytest.mark.parametrize(
    "text", ["Nahi.", "Nahin", "Nahin, abhi nahin.", "Ruko", "Rukiye.", "Nahin, rahne do."]
)
def test_a_no(text):
    assert says_no_in_hinglish(text) and not is_clear_yes(text)


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("I'm allergic to pinnow", "pinnow"),
        ("I am allergic to zorbans, show me something spicy", "zorbans"),
        ("I'm allergic to peanuts and glooten", "glooten"),
        ("Something spicy, no shell fist", None),  # two known words: nothing sounds like one
        ("something spicy, no pinnot", "pinnot"),
        ("a snack without kashoo nut", None),  # "nut" counts, for both kinds
        ("I can't eat glutten please", None),  # one letter: it counts as gluten
        ("show me dinner without glooten", "glooten"),
        ("something sweet, glooten nahi chahiye", "glooten"),
        ("I'm allergic to some things", ""),
        ("I have an allergy", ""),
        ("I have a food allergy, show me something", ""),
        ("Know peanuts, something spicy", ""),  # "no" and "know" sound the same
        ("something spicy, know peanuts", ""),
        ("mujhe xyz se allergy hai", "xyz"),  # as in a typed message
    ],
)
def test_a_spoken_allergy_that_is_not_clear_is_asked_about(text, word):
    assert unclear_allergy(text, is_spoken=True) == word


@pytest.mark.parametrize(
    "text",
    [
        "I'm allergic to fish",  # clear, and none of the seven
        "I'm not allergic to anything",
        "I have no allergies",
        "no allergies",
        "remove my nut allergy",
        "does it have peanuts? I'm allergic to it",
        "no onion, no garlic",
        "no pasta please",
        "not too spicy",
        "I don't want rice",
        "no butter chicken, show me a dosa",
        "something light without rice",
        "no white bread",
        "I can't choose",
        "nothing creamy",
        "no problem, show me a dosa",
        "I don't know",
        "not these, show me more",
        "nothing sweet, under three hundred",
    ],
)
def test_clear_words_get_no_question(text):
    assert unclear_allergy(text, is_spoken=True) is None


def test_typed_english_words_are_read_as_before():
    for text in ("I'm allergic to zorbans", "no pinnot", "I have an allergy", "know peanuts"):
        assert unclear_allergy(text) is None


def test_the_menu_never_sounds_like_an_allergen_that_we_can_not_read(db):
    """ "No pasta" must not start a question about pista."""
    names = " ".join(name for (name,) in db.query(Dish.name).distinct())
    for word in sorted({*re.findall(r"[a-z]{3,}", names.lower())}):
        said = f"something nice, no {word}"
        assert unclear_allergy(said, is_spoken=True) is None, said
