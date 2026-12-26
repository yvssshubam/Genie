"""One search in one message of Genie's chat, and how old and new wishes come together."""

import re
from dataclasses import dataclass, field

from app.policy.allergy_words import allergies_said
from app.policy.chat_words import mentions_spice, mentions_time, names_diet
from app.policy.picks import DESSERTS
from app.policy.query_words import Asked, read_query
from app.policy.wishes import split_words
from app.services.answers import CartLine
from app.services.chat_state import Choice, Swap

# Inputs that say what kind of food it is. With one of these we search and don't ask first.
FOOD_CLUES = ("query", "restaurant_name", "cuisine")
SPICE_CLUES = ("spice_min", "spice_max")
TASTE = (*FOOD_CLUES, *SPICE_CLUES)
LIMITS = ("max_price", "max_eta_minutes", "min_rating", "prefer")
STAYS = (*LIMITS, "veg_only")  # a new wish doesn't end these
# Our own mark in a search: they said "not sweet". The search tool never gets it. tool_inputs() in
# waiter.py turns it into the ids of the desserts.
NOT_SWEET = "not_sweet"


@dataclass
class Find:
    """What was asked, what was found, and what we ask back."""

    search: dict  # inputs of the search tool, as the person meant them
    excluded: list[str] = field(default_factory=list)  # ids of dishes they saw or refused
    feeling: str | None = None  # a word that the menu can't check, such as "light"
    is_more: bool = False  # "not these" or "show more"
    refusals: int = 0
    # Ask this and show no dish: "kind", "light", "refused", or "cart" (which dish in the cart).
    question: str | None = None
    words: str = ""  # our own words for the question
    for_choosing: bool = True  # False: the AI adds the dish itself, because it was named exactly
    kept_to_budget: bool = False  # the budget was used as a price limit
    swap: Swap | None = None  # the dishes are offered in the place of one in the cart
    old: CartLine | None = None  # that dish
    from_orders: bool = False  # chosen from their past orders: `words` say why, not each dish
    answer: dict | None = None  # of the search tool
    choices: list[Choice] = field(default_factory=list)


def is_given(value: object) -> bool:
    return value is not None and value is not False and value not in ("", [], ())


# An AI may send these as the name of a dish, for "suggest something". No dish has them.
# The other way round, "chatpati chaat" is chaat: no name on the menu has this word.
CHATPATA = re.compile(r"\bchatpat[aei]\b", re.I)
NO_DISH = split_words(
    "something anything some any a an the food dish meal item nice good tasty else different other "
    "spicy mild cheap less more spicier milder cheaper hot "
    "kuch koi khana accha acha kam zyada jyada thoda teekha teekhi tikha tikhi mirch sasta saste"
)


def without_empty_query(search: dict, text: str = "") -> dict:
    """Takes out a query that names no dish, such as "something", "no onion" or "jain food gluten
    free". The food rules in it are not lost: `text` has them too, and our code reads them there.
    A query that says more than the person did stays: the search itself understands it."""
    query = CHATPATA.sub("", str(search.get("query") or "").casefold()).strip()
    if query.startswith(("no ", "without ")) or not split_words(query) - NO_DISH:
        return {name: value for name, value in search.items() if name != "query"}
    asked = read_query(query)
    if asked.has_rules and not split_words(asked.query or "") - NO_DISH and says_it(asked, text):
        others = {name: value for name, value in search.items() if name != "query"}
        return others | ({"veg_only": True} if asked.diet == "veg" else {})
    if not asked.has_rules and not split_words(asked.query or "") - NO_DISH:  # "dinner"
        return {name: value for name, value in search.items() if name != "query"}
    return {**search, "query": query} if CHATPATA.search(str(search["query"])) else search


def says_it(asked: Asked, text: str) -> bool:
    if asked.meat_only or asked.diet == "eggetarian":
        return False  # no other input of the search can hold these
    return (asked.diet is None or names_diet(text)) and {*asked.avoid} <= {*allergies_said(text)}


def without_invented_spice(now: dict, before: dict, text: str) -> dict:
    """An AI may send a spice level that nobody asked for, and then our words would claim it.
    It counts when the message is about spice, or when it is already a wish of this chat."""
    if mentions_spice(text):
        return now
    return {
        name: value
        for name, value in now.items()
        if name not in SPICE_CLUES or before.get(name) == value
    }


def without_invented_time(now: dict, before: dict, text: str) -> dict:
    """The same for "in 30 minutes". An AI also reads the older messages, and may send a time that
    was said for another order, or make one up for "quick"."""
    minutes = now.get("max_eta_minutes")
    if minutes in (None, before.get("max_eta_minutes")) or mentions_time(text, minutes):
        return now
    return {name: value for name, value in now.items() if name != "max_eta_minutes"}


def combine(before: dict, now: dict) -> dict:
    """A new wish replaces the old one of its kind. "Make it spicy" ends "mild"."""
    dropped = set()
    for group in (SPICE_CLUES, FOOD_CLUES):
        if any(name in now for name in group):
            dropped.update(group)
    if any(name in now for name in FOOD_CLUES):
        dropped.add(NOT_SWEET)  # they say now what they want
    if NOT_SWEET in now and before.get("cuisine") == DESSERTS:
        dropped.add("cuisine")
    return {name: value for name, value in before.items() if name not in dropped} | now
