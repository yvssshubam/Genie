"""Turning a person's allergy words into the dataset's names. No database needed."""

import pytest

from app.policy.food_rules import ALLERGENS, sort_allergies
from app.seed import read_json

WORDS = {
    "peanut": ["peanut", "peanuts", "Groundnut", "groundnuts", "moongphali", "singdana"],
    "dairy": ["dairy", "milk", "lactose", "PANEER", "curd", "dahi", "ghee", "butter", "khoya"],
    "tree_nut": [
        *("tree_nut", "tree nut", "Tree-Nuts", "cashew", "cashews", "kaju"),
        *("almond", "badam", "pista", "walnut", "akhrot"),
    ],
    "gluten": ["gluten", "wheat", "maida", "atta", "sooji"],
    "shellfish": ["shellfish", "prawn", "prawns", "jhinga", "crab"],
    "soy": ["soy", "soya"],
    "egg": ["egg", "eggs", "anda"],
    "fish": ["fish", "machli"],
}


@pytest.mark.parametrize(
    ("word", "allergen"), [(word, name) for name, words in WORDS.items() for word in words]
)
def test_words_become_the_datasets_names(word, allergen):
    assert sort_allergies([word]) == ([allergen], [])


@pytest.mark.parametrize("word", ["nuts", "nut", " NUTS "])
def test_nuts_means_both_kinds(word):
    assert sort_allergies([word]) == (["peanut", "tree_nut"], [])


def test_an_unknown_word_is_kept_never_ignored():
    assert sort_allergies(["Sesame"]) == ([], ["sesame"])


def test_a_phrase_we_do_not_fully_know_is_kept_whole():
    assert sort_allergies(["peanut oil"]) == ([], ["peanut oil"])


def test_one_text_with_several_allergies_is_split():
    text = "peanuts, milk and  sesame / eggs; mustard & crab\nkiwi or soya"
    assert sort_allergies([text]) == (
        ["dairy", "egg", "peanut", "shellfish", "soy"],
        ["kiwi", "mustard", "sesame"],
    )


def test_repeats_and_empty_parts_are_dropped():
    assert sort_allergies(["milk", "curd", " ", ",", "til", "TIL"]) == (["dairy"], ["til"])


def test_we_know_every_allergen_in_the_dataset():
    in_dataset = {name for dish in read_json("dishes.json") for name in dish["allergens"]}
    # Fish is not in the dataset's lists, but people can be allergic to it.
    assert set(ALLERGENS) == in_dataset | {"fish"}
