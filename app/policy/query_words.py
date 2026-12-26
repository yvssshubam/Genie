"""Finds the dish in what an AI sends as a dish name: "jain dosa, no nuts" is "dosa".

People say their diet and allergies in the same breath as the food, and an AI may send all of it as
the name of a dish. No dish is called "jain food gluten free", so the search would wrongly say that
nobody sells it. Here such words become food rules for this one search. They can only make the
saved rules stricter, never looser. Words that we don't know stay: "pizza" is still not sold.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass

from app.policy.allergy_words import (
    AFTER_ALLERGY,
    AFTER_FOOD,
    AFTER_MAT,
    BEFORE_ALLERGY,
    BEFORE_SE,
    EATS,
    HINDI_SMALL,
    IS,
    IS_WANTED,
    JOINERS,
    NAHI,
    NO,
    NOT,
    SMALL,
    VERBS,
    WHO,
    WITHOUT,
    allergens_of,
    allergies_said,
    is_allergy,
    split,
)
from app.policy.chat_words import asks_for_jain
from app.policy.safety import base_name
from app.policy.wishes import split_words

# From the loosest to the strictest. Each one allows only dishes that the one before it allows.
DIETS_BY_STRICTNESS = ["nonveg", "eggetarian", "veg", "jain"]

# They name no dish and no taste. A test checks that no dish on the menu has one of them.
MEALS = set("food foods meal meals dish dishes item items thing things option options".split())
MEALS |= set("breakfast brunch lunch dinner supper today tonight something anything".split())
MEALS |= set("some any a an the for to of in with and or me us my i we want need get give".split())
MEALS |= set("please pls only just strictly pure proper diet friendly style".split())
MEALS |= set("khana khane khaana kuch koi cheez wala wali wale ka ki ke ko mein hai ho".split())
MEALS |= set("mujhe hamein chahiye dikhao dena de aaj raat dopahar subah shaam sirf bas".split())

DIET_WORDS = {"jain", "veg", "vegetarian", "vegetarians", "veggie", "shakahari", "eggetarian"}

# Beside an allergy, these are only the sentence around it: "I am allergic to", "nahi khata".
ALLERGY_TALK = AFTER_ALLERGY | AFTER_FOOD | AFTER_MAT | BEFORE_ALLERGY | BEFORE_SE | EATS
ALLERGY_TALK |= HINDI_SMALL | IS | IS_WANTED | JOINERS | NAHI | NO | NOT | SMALL | VERBS
ALLERGY_TALK |= WHO | WITHOUT | {"free", "from", "na", "am", "i'm", "im", "hoon", "hu", "hun", "se"}

SAYS_NO = NO | WITHOUT | NOT | NAHI | {"free", "na"}

NO_MEAT = re.compile(
    r"\b(?:no|not|without|bina|avoid) (?:any )?(?:meat|non ?veg(?:etarian)?)\b|\bmeatless\b"
    r"|\bmeat free\b|\b(?:meat|non ?veg) (?:nahi|mat|na)\b"
)
MEAT = re.compile(r"\b(?:non|not) ?(?:veg|vegetarian)\b|\bmeat\b")
NOT_ONLY_VEG = re.compile(r"\b(?:non|not) ?(?:veg(?:etarian)?|jain)\b")
VEG = re.compile(r"\b(?:veg|vegetarians?|veggie|shakahari)\b")


@dataclass(frozen=True)
class Asked:
    """What a dish name really held."""

    query: str | None  # the dish. None: they named none
    diet: str | None = None  # for this search. It counts only if it is stricter than the saved one
    meat_only: bool = False
    avoid: tuple[str, ...] = ()  # allergens, on top of the saved ones

    @property
    def has_rules(self) -> bool:
        return bool(self.diet or self.meat_only or self.avoid)


def read_query(query: str | None, menu: Collection[str] = ()) -> Asked:
    """`menu` holds the names of all dishes. The words of a real name are never taken out: "egg
    fried rice without egg" is still about Egg Fried Rice."""
    words = [word for word in split(query or "") if word[0].isalnum()]
    avoid = allergies_said(query or "")
    extra = MEALS | DIET_WORDS | (ALLERGY_TALK if avoid else set())
    if any(word not in extra for word in words) and not avoid:
        asked = split_words(query)
        if any(asked <= split_words(name) for name in menu):
            return Asked(query)  # "veg biryani" is a part of "Veg Dum Biryani"

    left = [word for place, word in enumerate(words) if not is_avoided(words, place, avoid)]
    singular = {word.removesuffix("s") for word in left}
    names = [split_words(base_name(name)) for name in menu]
    dish = max((name for name in names if name <= singular), key=len, default=set())
    diet, meat_only = read_diet(" ".join(one for one in left if one.removesuffix("s") not in dish))
    left = NOT_ONLY_VEG.sub(" ", NO_MEAT.sub(" ", " ".join(left))).split()
    kept = [one for one in left if one.removesuffix("s") in dish or one not in extra | {"meat"}]
    if kept == words:
        return Asked(query)
    return Asked(" ".join(kept) or None, diet, meat_only, tuple(avoid))


def is_avoided(words: list[str], place: int, avoid: Collection[str]) -> bool:
    """True at both "egg" in "eggless biryani, no egg", and never in "egg fried rice". The word is
    only taken out where the sentence around it says that they can't have it."""
    named = set(allergens_of(words[place]))
    if is_allergy(words[place]) and avoid:
        return True
    if not named or not named <= {*avoid}:
        return False
    before, after = place - 1, place + 1
    while before >= 0 and is_between(words[before]) and words[before] not in SAYS_NO:
        before -= 1
    while after < len(words) and is_between(words[after]) and words[after] not in SAYS_NO:
        after += 1
    around = [words[one] for one in (before, after) if 0 <= one < len(words)]
    return any(one in SAYS_NO or is_allergy(one) for one in around)


def is_between(word: str) -> bool:
    return word in ALLERGY_TALK or bool(allergens_of(word))


def read_diet(words: str) -> tuple[str | None, bool]:
    """(the diet they named, only dishes with meat or fish)."""
    if asks_for_jain(words):
        return "jain", False
    if NO_MEAT.search(words):
        return "veg", False
    has_meat, rest = bool(MEAT.search(words)), MEAT.sub(" ", words)
    if VEG.search(rest):
        return (None, False) if has_meat else ("veg", False)  # "veg or non veg": both are fine
    if "eggetarian" in rest.split():
        return "eggetarian", False
    return None, has_meat


def stricter_diet(saved: str | None, said: str | None) -> str | None:
    """A diet that was never chosen stays so: then no dish is known to be safe."""
    if saved is None or said is None:
        return saved
    return max(saved, said, key=DIETS_BY_STRICTNESS.index)
