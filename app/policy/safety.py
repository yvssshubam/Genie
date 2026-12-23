"""Decides if a dish is SAFE, UNSAFE or UNKNOWN for the people who will eat it.

Only SAFE can be ordered, and there is no way to ask for an exception.
We repeat the restaurants' allergen lists as they are, and never guess from a recipe.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.policy.food_rules import ALLERGENS, OTHER_WORDS, sort_allergies


class Status(StrEnum):
    SAFE = "SAFE"
    UNKNOWN = "UNKNOWN"
    UNSAFE = "UNSAFE"


FROM_BEST_TO_WORST = [Status.SAFE, Status.UNKNOWN, Status.UNSAFE]

# The kinds of dish (`veg_type`) that each diet may eat. Jain has one more check below.
DIET_ALLOWS = {
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "jain": {"veg"},
    "nonveg": {"veg", "egg", "nonveg"},
}

# No restaurant lists fish as an allergen, so for fish we look at the dish's name.
FISH_IN_NAME = re.compile(rf"\b({'|'.join(['fish', *OTHER_WORDS['fish']])})\b", re.IGNORECASE)

# Show this once beside "No listed ...", so nobody reads it as a promise.
ALLERGEN_NOTE = (
    "This comes from the restaurant's allergen list. "
    "We don't know if the food touches other food in the kitchen."
)


@dataclass(frozen=True)
class Eater:
    """One person's food rules. The server loads them; they never come from a tool's input."""

    diet: str | None  # None: not chosen yet
    allergens: list[str] | None  # None: not answered, blocks nothing. []: "I have no allergies"
    other_allergies: list[str]  # words that restaurants don't list, such as sesame


class Dish(Protocol):
    """What we need to know about a dish. A row from the `dishes` table fits."""

    id: str
    restaurant_id: str
    name: str
    veg_type: str | None
    jain_friendly: bool | None
    spice_level: int
    allergens: list[str] | None
    price: int


@dataclass(frozen=True)
class Reason:
    status: Status
    code: str  # for programs
    message: str  # for people. Never holds the dish's name, because that is untrusted text


@dataclass(frozen=True)
class Verdict:
    status: Status
    reasons: list[Reason]


def check_dish(eaters: list[Eater], avoid_allergens: list[str], dish: Dish) -> Verdict:
    """Checks a dish for everyone who will eat it. The worst answer wins.

    `avoid_allergens` are words said in the chat. They are added to each person's own
    allergies, so they can only make the answer stricter.
    """
    if not eaters:
        raise ValueError("check_dish needs at least one person")
    reasons = []
    for eater in eaters:
        reasons += check_diet(eater.diet, dish)
        reasons += check_allergies(eater, avoid_allergens, dish)

    statuses = [Status.SAFE, *(reason.status for reason in reasons)]
    status = max(statuses, key=FROM_BEST_TO_WORST.index)
    if status != Status.SAFE:  # "No listed dairy" does not help when peanut blocks the dish
        reasons = [reason for reason in reasons if reason.status != Status.SAFE]
    return Verdict(status, list(dict.fromkeys(reasons)))  # each reason once, same order


def check_diet(diet: str | None, dish: Dish) -> list[Reason]:
    if diet not in DIET_ALLOWS:
        return [Reason(Status.UNKNOWN, "DIET_NOT_CHOSEN", "The diet has not been chosen yet.")]

    data_missing = Reason(
        Status.UNKNOWN,
        "DIET_DATA_MISSING",
        "The restaurant's data doesn't say if this dish fits the diet.",
    )
    if dish.veg_type not in DIET_ALLOWS["nonveg"]:
        return [data_missing]
    if dish.veg_type not in DIET_ALLOWS[diet]:
        what = "contains egg" if dish.veg_type == "egg" else "is not vegetarian"
        message = f"This dish {what}, so it doesn't fit the diet."
        return [Reason(Status.UNSAFE, "DIET_MISMATCH", message)]
    if diet == "jain" and dish.jain_friendly is None:
        return [data_missing]
    if diet == "jain" and not dish.jain_friendly:
        return [Reason(Status.UNSAFE, "NOT_JAIN", "This dish is not marked as Jain-friendly.")]
    return []


def check_allergies(eater: Eater, avoid_allergens: list[str], dish: Dish) -> list[Reason]:
    # Every word goes through the same translation, so no word can be skipped by accident.
    words = [*(eater.allergens or []), *eater.other_allergies, *avoid_allergens]
    allergies, unknown_words = sort_allergies(words)
    if not allergies and not unknown_words:
        return []

    data = getattr(dish, "allergens", None)
    listed = data if isinstance(data, list) else []
    is_readable = isinstance(data, list) and all(
        isinstance(name, str) and name in ALLERGENS for name in data
    )

    reasons = []
    for name in allergies:
        if name in listed:
            message = f"{plain(name).capitalize()} is on this dish's allergen list."
            reasons.append(Reason(Status.UNSAFE, "ALLERGEN_LISTED", message))
    if "fish" in allergies and FISH_IN_NAME.search(dish.name):
        message = "The name of this dish says it is fish."
        reasons.append(Reason(Status.UNSAFE, "FISH_IN_NAME", message))
    if not is_readable:
        message = "This dish has no allergen list that we can read, so we can't check it."
        reasons.append(Reason(Status.UNKNOWN, "ALLERGEN_DATA_MISSING", message))
    for word in unknown_words:
        message = f"Restaurants don't list {word}, so we can't check for it."
        reasons.append(Reason(Status.UNKNOWN, "ALLERGEN_UNVERIFIABLE", message))

    return reasons or nothing_listed(allergies)


def nothing_listed(allergies: list[str]) -> list[Reason]:
    """What we can truly say about a dish that passed. Never "peanut-free"."""
    reasons = []
    in_lists = [plain(name) for name in allergies if name != "fish"]
    if in_lists:
        message = f"No listed {' or '.join(in_lists)}."
        reasons.append(Reason(Status.SAFE, "NO_LISTED_ALLERGEN", message))
    if "fish" in allergies:
        message = "The name doesn't mention fish. Restaurants don't list fish as an allergen."
        reasons.append(Reason(Status.SAFE, "NO_FISH_IN_NAME", message))
    return reasons


def plain(allergen: str) -> str:
    return allergen.replace("_", " ")


def base_name(name: str) -> str:
    """The name without its size: "Lemon Rice (Large)" becomes "Lemon Rice"."""
    return re.sub(r" \((Regular|Large|Combo|Special)\)$", "", name)


def safe_alternatives(
    eaters: list[Eater],
    avoid_allergens: list[str],
    blocked: Dish,
    options: Iterable[Dish],
    limit: int = 3,
) -> list[Dish]:
    """Up to three SAFE dishes to offer instead of a blocked one, the closest first.

    The caller passes only dishes that can be ordered now. Nothing is added to a cart here.
    """
    blocked_words = set(base_name(blocked.name).lower().split())

    def distance(dish: Dish) -> tuple:
        shared_words = blocked_words & set(base_name(dish.name).lower().split())
        return (
            dish.restaurant_id != blocked.restaurant_id,  # the same restaurant first
            -len(shared_words),  # then a similar name: Lemon Rice and Jeera Rice
            abs(dish.spice_level - blocked.spice_level),
            abs(dish.price - blocked.price),
            dish.id,  # so the same question always gets the same answer
        )

    found = []
    names = {base_name(blocked.name)}
    for dish in sorted(options, key=distance):
        if len(found) == limit:
            break
        if base_name(dish.name) in names:  # another size of a dish we already have
            continue
        if check_dish(eaters, avoid_allergens, dish).status == Status.SAFE:
            found.append(dish)
            names.add(base_name(dish.name))
    return found
