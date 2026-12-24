"""Diets, allergens, and the words people use for them."""

import re

DIETS = ["veg", "eggetarian", "jain", "nonveg"]
# What our own website offers. Eggetarian is only for programs, such as /api/eval/token.
WEBSITE_DIETS = {"veg": "Vegetarian", "nonveg": "Non-vegetarian", "jain": "Jain"}

# The names are the dataset's own, and fish, which the dataset does not list.
ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "egg", "soy", "shellfish", "fish"]
# The chips on our own website. Fish has none, but typing "fish" there still works.
WEBSITE_ALLERGENS = {
    "peanut": "Peanut",
    "tree_nut": "Tree nuts",
    "dairy": "Dairy",
    "gluten": "Gluten",
    "egg": "Egg",
    "soy": "Soy",
    "shellfish": "Shellfish",
}

OTHER_WORDS = {
    "peanut": ["groundnut", "moongphali", "singdana"],
    "tree_nut": ["cashew", "kaju", "almond", "badam", "pista", "walnut", "akhrot"],
    "dairy": ["milk", "lactose", "paneer", "curd", "dahi", "ghee", "butter", "khoya"],
    "gluten": ["wheat", "maida", "atta", "sooji"],
    "egg": ["anda"],
    "soy": ["soya"],
    "shellfish": ["prawn", "jhinga", "crab"],
    "fish": ["machli"],
}

# One word to the allergens it means: {"milk": ["dairy"], "nut": ["peanut", "tree_nut"], ...}
MEANINGS = {name.replace("_", " "): [name] for name in ALLERGENS}
MEANINGS |= {word: [name] for name, words in OTHER_WORDS.items() for word in words}
MEANINGS["nut"] = ["peanut", "tree_nut"]

# People may type several allergies in one box: "peanuts, milk and sesame".
SEPARATORS = re.compile(r"[,;/&\n]|\band\b|\bor\b")


def sort_allergies(texts: list[str]) -> tuple[list[str], list[str]]:
    """Splits what a person wrote into allergens we can check and words we don't know.

    An unknown word is kept, never ignored: the safety rules must know we can't check it.
    """
    known: set[str] = set()
    unknown: set[str] = set()
    for text in texts:
        for part in SEPARATORS.split(text.lower()):
            word = " ".join(re.split(r"[\s_-]+", part)).strip(" .")
            if not word:
                continue
            meaning = MEANINGS.get(word) or MEANINGS.get(word.removesuffix("s"))
            if meaning:
                known.update(meaning)
            else:
                unknown.add(word)
    return sorted(known), sorted(unknown)
