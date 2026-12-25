"""One search in one message of Genie's chat, and how old and new wishes come together."""

import re
from dataclasses import dataclass, field

from app.policy.wishes import split_words
from app.services.answers import CartLine
from app.services.chat_state import Choice, Swap

# Inputs that say what kind of food it is. With one of these we search and don't ask first.
FOOD_CLUES = ("query", "restaurant_name", "cuisine")
SPICE_CLUES = ("spice_min", "spice_max")
TASTE = (*FOOD_CLUES, *SPICE_CLUES)
LIMITS = ("max_price", "max_eta_minutes", "min_rating", "prefer")
STAYS = (*LIMITS, "veg_only")  # a new wish doesn't end these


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


def without_empty_query(search: dict) -> dict:
    """Takes out a query that names no dish, such as "something" or "no onion"."""
    query = CHATPATA.sub("", str(search.get("query") or "").casefold()).strip()
    if query.startswith(("no ", "without ")) or not split_words(query) - NO_DISH:
        return {name: value for name, value in search.items() if name != "query"}
    return {**search, "query": query} if CHATPATA.search(str(search["query"])) else search


def combine(before: dict, now: dict) -> dict:
    """A new wish replaces the old one of its kind. "Make it spicy" ends "mild"."""
    dropped = set()
    for group in (SPICE_CLUES, FOOD_CLUES):
        if any(name in now for name in group):
            dropped.update(group)
    return {name: value for name, value in before.items() if name not in dropped} | now
