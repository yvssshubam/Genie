""" "Does rasmalai have nuts?", answered from the restaurants' lists and never by the AI.

The AI gets no allergen lists, so it could only guess, and a wrong "no" can hurt somebody.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Dish, Restaurant
from app.genie.words import list_words
from app.policy.chat_words import asks_what_is_in, chosen_number, plain_words
from app.policy.food_rules import ALLERGENS, allergens_in
from app.policy.restaurant_text import clean_name
from app.policy.safety import ALLERGEN_NOTE, base_name
from app.services.cart import view_cart
from app.services.chat_state import ChatState
from app.services.profiles import require_profile


def answer_about_allergens(db: Session, user_id, memory: ChatState, text: str) -> str | None:
    """None: this is no such question, or we don't know which dish is meant."""
    if not asks_what_is_in(text):
        return None
    words = plain_words(text)
    name = named_dish(db, words)
    # "Does the paneer tikka salad have nuts?" asks about nuts, and not about paneer.
    asked = allergens_in(words.replace(name.casefold(), " ") if name else words)
    if not asked:
        return None
    if name:
        found = {name: allergens_of_all(db, require_profile(db, user_id).city, name)}
    else:
        found = allergens_by_id(db, dishes_meant(db, user_id, memory, text))
    if not found:
        return None
    lines = [say_what_is_in(dish, lists, asked) for dish, lists in found.items()]
    return "\n".join([*lines, ALLERGEN_NOTE])


def named_dish(db: Session, words: str) -> str | None:
    """The longest dish name in the message, without its size: "Paneer Tikka Salad"."""
    names = {base_name(name) for name in db.scalars(select(Dish.name).distinct())}
    inside = [name for name in names if name.casefold() in words]
    return max(inside, key=len, default=None)


def allergens_of_all(db: Session, city: str, name: str) -> list[list[str]]:
    """The list of each dish with this name: in the person's city, or else everywhere."""
    query = select(Dish.name, Dish.allergens, Restaurant.city)
    query = query.join(Restaurant, Restaurant.id == Dish.restaurant_id)
    rows = [row for row in db.execute(query) if base_name(row.name) == name]
    here = [row for row in rows if row.city == city]
    return [row.allergens for row in here or rows]


def dishes_meant(db: Session, user_id, memory: ChatState, text: str) -> list[str]:
    """ "Does it have nuts?": the dishes on the screen, or those in the cart."""
    shown = [dish.dish_id for dish in memory.results]
    if number := chosen_number(text, len(shown)):
        return [shown[number - 1]]
    return shown or [item.dish_id for item in view_cart(db, user_id).items]


def allergens_by_id(db: Session, dish_ids: list[str]) -> dict[str, list[list[str]]]:
    found: dict[str, list[list[str]]] = {}
    for dish_id in dish_ids:
        dish = db.get_one(Dish, dish_id)
        found.setdefault(clean_name(dish.name), []).append(dish.allergens)
    return found


def say_what_is_in(name: str, lists: list[list[str]], asked: set[str]) -> str:
    """ "Rasmalai lists tree nuts. No listed peanut." Never "it has none"."""
    everywhere, nowhere, somewhere = [], [], []
    for allergen, label in ALLERGENS.items():
        if allergen not in asked:
            continue
        with_it = sum(allergen in one for one in lists)
        place = everywhere if with_it == len(lists) else somewhere if with_it else nowhere
        place.append(label.lower())
    parts = []
    if everywhere:
        parts.append(f"{name} lists {list_words(everywhere, 'and')}.")
    if somewhere:
        parts.append(f"{name} lists {list_words(somewhere, 'and')} at some restaurants.")
    if nowhere:
        parts.append(f"No listed {list_words(nowhere)} in {name}.")
    return " ".join(parts)
