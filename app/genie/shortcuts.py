"""The short wishes under the talk box, such as "Something spicy" and "Cheaper".

The page sends their words with how="tapped". Then our code knows exactly what is meant, and no AI
reads them. The same words typed go to the AI, like all other messages.
"""

import re

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Dish
from app.genie.swap import MOST_SPICE, changed_swap, compared
from app.genie.waiter import ANYTHING, plan
from app.policy.chat_words import compares, plain_words
from app.policy.picks import MILD
from app.policy.restaurant_text import CUISINES
from app.services.chat_state import ChatState, Choice

FIXED = {
    "something spicy": {"spice_min": 4},
    "something mild": {"spice_max": MILD},
    # the button of the weather offer: see talkLines.js
    "show me something spicy": {"spice_min": 4},
    "show me something mild": {"spice_max": MILD},
    "something sweet": {"cuisine": "Desserts"},
    **{name.casefold(): {"cuisine": name} for name in CUISINES},
}
WITH_A_NUMBER = [
    (re.compile(r"under ₹(\d{1,5})"), "max_price"),
    (re.compile(r"ready in (\d{1,3}) minutes"), "max_eta_minutes"),
]

# The same as "Something mild", in Hinglish. A microphone may write Hindi letters.
KAM_TEEKHA = re.compile(r"kuch kam (?:teekh|tikh)[ai] (?:dikhao|दिखाओ)")


def read_button_words(memory: ChatState, text: str) -> Choice | None:
    """ "Kuch kam teekha dikhao", typed or said, is the same as "Something mild". An AI could take
    it for a dish, for "mildly spicy", or for "less spicy" than the last list. Only while they
    look for another dish in place of one in the cart, it does mean less spicy than that one."""
    is_swap = memory.swap and not memory.swap.anywhere
    if is_swap or not KAM_TEEKHA.fullmatch(plain_words(text)):
        return None
    return new_wish(memory, "Something mild", FIXED["something mild"])


def read_shortcut(db: Session, memory: ChatState, text: str) -> Choice | None:
    """None: these are no words of a shortcut, so the AI reads them."""
    words = " ".join(text.casefold().split())
    if words == ANYTHING.casefold():
        return Choice(label=text, how="anything")
    if wish := FIXED.get(words) or wish_with_number(words):
        return new_wish(memory, text, wish)
    if words == "faster" or compares(words) and len(plain_words(words).split()) <= 2:
        return change_of_the_list(memory, text, words)
    if is_a_dish(db, words):
        return new_wish(memory, text, {"query": text})
    return None


def wish_with_number(words: str) -> dict | None:
    for pattern, name in WITH_A_NUMBER:
        if found := pattern.fullmatch(words):
            return {name: max(1, int(found[1]))}
    return None


def new_wish(memory: ChatState, text: str, wish: dict) -> Choice:
    """Together with the earlier wishes that still count, as for a typed message."""
    return Choice(label=text, search=plan(memory, text, wish).search)


def change_of_the_list(memory: ChatState, text: str, words: str) -> Choice | None:
    """Compared with the dishes on the screen."""
    if not memory.results:
        return None
    new, than = ({"prefer": "quick"}, []) if words == "faster" else ({}, compares(words))
    if memory.swap and not memory.swap.anywhere:
        return Choice(label=text, how="swap", swap=changed_swap(memory, new, than))
    prices = sorted(dish.price for dish in memory.results)
    spice = max(dish.spice_level for dish in memory.results)
    wish = compared(new, than, prices[len(prices) // 2], spice)
    if wish.get("spice_max", 0) < 0 or wish.get("spice_min", 0) > MOST_SPICE:
        return None
    return Choice(label=text, search=plan(memory, text, wish, last="change").search)


def is_a_dish(db: Session, words: str) -> bool:
    """The whole name of a dish, without its size."""
    name = words.replace("\\", "").replace("%", "").replace("_", "")
    same = or_(Dish.name.ilike(name), Dish.name.ilike(f"{name} (%)"))
    return bool(name) and db.scalar(select(Dish.id).where(same).limit(1)) is not None
