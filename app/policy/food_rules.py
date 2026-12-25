"""Diets, allergens, and the words people use for them."""

import re

DIETS = ["veg", "eggetarian", "jain", "nonveg"]
# What our own website offers. Eggetarian is only for programs, such as /api/eval/token.
WEBSITE_DIETS = {"veg": "Vegetarian", "nonveg": "Non-vegetarian", "jain": "Jain"}

# The only seven allergens in the restaurants' data, and their chips on our website.
ALLERGENS = {
    "peanut": "Peanut",
    "tree_nut": "Tree nuts",
    "dairy": "Dairy",
    "gluten": "Gluten",
    "egg": "Egg",
    "soy": "Soy",
    "shellfish": "Shellfish",
}

# A missing word here means that we don't protect the person, so rather one too many.
OTHER_WORDS = {
    "peanut": ["groundnut", "moongphali", "moongfali", "mungphali", "mungfali", "singdana"],
    "tree_nut": [
        *("cashew", "cashewnut", "kaju", "almond", "badam", "pista", "pistachio", "walnut"),
        *("akhrot", "hazelnut", "pecan", "macadamia"),
    ],
    "dairy": [
        *(
            "milk",
            "doodh",
            "dudh",
            "lactose",
            "paneer",
            "curd",
            "dahi",
            "ghee",
            "butter",
            "khoya",
            "mawa",
        ),
        *("cheese", "cream", "malai", "yogurt", "yoghurt", "buttermilk", "lassi", "whey", "casein"),
    ],
    "gluten": ["wheat", "maida", "atta", "sooji", "suji", "rava", "semolina", "barley", "rye"],
    "egg": ["anda", "ande"],
    "soy": ["soya", "soybean", "soyabean", "tofu"],
    "shellfish": ["prawn", "shrimp", "jhinga", "jheenga", "crab", "lobster", "seafood"],
}

# One word to the allergens it means: {"milk": ["dairy"], "nut": ["peanut", "tree_nut"], ...}
MEANINGS = {name.replace("_", " "): [name] for name in ALLERGENS}
MEANINGS |= {word: [name] for name, words in OTHER_WORDS.items() for word in words}
MEANINGS["nut"] = ["peanut", "tree_nut"]

# People may type several allergies in one box: "peanuts, milk and sesame".
SEPARATORS = re.compile(r"[,;/&\n]|\band\b|\bor\b")


def sort_allergies(texts: list[str]) -> tuple[list[str], list[str]]:
    """Splits what a person wrote into the seven allergens and words we have no data for."""
    known: set[str] = set()
    unknown: set[str] = set()
    for text in texts:
        for part in SEPARATORS.split(text.lower()):
            words = " ".join(re.split(r"[\s_-]+", part)).strip(" .")
            if not words:
                continue
            meaning = meaning_of(words)
            if meaning:
                known.update(meaning)
            else:
                unknown.add(words)
    return sorted(known), sorted(unknown)


def meaning_of(words: str) -> list[str]:
    """The allergens in "groundnuts", "peanut oil" or "penuts". Empty: none of the seven."""
    exact = exact_meaning(words)
    if exact:
        return exact
    inside = [name for word in words.split() for name in exact_meaning(word)]
    if inside:
        return inside
    singular = words.removesuffix("s")
    return [name for known in MEANINGS if is_typo(singular, known) for name in MEANINGS[known]]


TREE_NUT = re.compile(r"\btree[ -]nuts?\b")


def allergens_in(sentence: str) -> set[str]:
    """Every one of the seven that a sentence names. "Tree nuts" doesn't also mean peanuts."""
    text = sentence.lower()
    found = {"tree_nut"} if TREE_NUT.search(text) else set()
    for word in re.findall(r"[^\W_]+", TREE_NUT.sub(" ", text)):
        found.update(exact_meaning(word))
    return found


def exact_meaning(word: str) -> list[str]:
    return MEANINGS.get(word) or MEANINGS.get(word.removesuffix("s")) or []


def is_typo(typed: str, known: str) -> bool:
    """One letter missing, added, changed or swapped. Short words are too easy to mix up."""
    if min(len(typed), len(known)) < 4:
        return False
    if len(typed) == len(known):
        wrong = [place for place in range(len(known)) if typed[place] != known[place]]
        if len(wrong) == 2:
            first, second = wrong
            is_next = second == first + 1
            return is_next and typed[first] == known[second] and typed[second] == known[first]
        return len(wrong) == 1
    shorter, longer = sorted((typed, known), key=len)
    return any(longer[:place] + longer[place + 1 :] == shorter for place in range(len(longer)))
