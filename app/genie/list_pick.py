"""A dish that the person names from the list on the screen.

Our own code takes it when the message says nothing else: see take_from_list() in turn.py. When the
AI has to read the message, the AI is told which dish it is, and can't search for it once more.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.policy.dish_names import Shown, read, words_of
from app.policy.how_many import adds_to_it, counts_for, counts_in, still_counting
from app.policy.list_words import Named, named_on_list, normal_one
from app.services.answers import CartLine
from app.services.chat_state import ShownDish
from app.services.search import menu_names

if TYPE_CHECKING:  # turn.py uses this file
    from app.genie.turn import Turn


def on_screen(turn: Turn) -> list[Shown]:
    return [shown(dish) for dish in turn.shown]


def shown(dish: ShownDish) -> Shown:
    return Shown(dish.dish_id, dish.name, dish.restaurant_name, dish.price, dish.spice_level)


def read_name(db: Session, turn: Turn) -> Named | None:
    return named_on_list(turn.text, on_screen(turn), menu_names(db)) if turn.shown else None


def normal_instead(db: Session, turn: Turn) -> tuple[CartLine, str] | None:
    """The dish that our last message put in the cart, and the name of the normal one."""
    old = next((one for one in turn.cart.items if one.dish_id == turn.last_changed), None)
    name = normal_one(turn.text, old.name, menu_names(db)) if old else None
    return (old, name) if name else None


def note_numbers(db: Session, turn: Turn) -> None:
    """Once for each message: its own numbers, and the earlier ones that still count."""
    if turn.counts is not None:
        return
    menu, earlier = menu_names(db), turn.memory.counts
    new = counts_in(turn.text, menu)
    kept = still_counting(earlier, turn.text, new, menu, on_screen(turn))
    if len(kept) < len(earlier):
        turn.quantity = turn.memory.pending_quantity = None  # it was that number
    turn.counts = turn.memory.counts = [*kept, *new]


def numbers_for(db: Session, turn: Turn, names: list[str]) -> set[int]:
    """How many they want. Empty: they said no number. Two numbers: it isn't clear."""
    note_numbers(db, turn)
    said = {one.number for name in names for one in counts_for(turn.counts, name)}
    return said or ({turn.quantity} if turn.quantity else set())


def is_in_the_cart(turn: Turn, dish_id: str) -> bool:
    return any(item.dish_id == dish_id for item in turn.cart.items)


def wants_more_of_it(turn: Turn, numbers: set[int]) -> bool:
    return bool(numbers) or adds_to_it(turn.text)


# What the AI reads, when the message says more than the name


def note_for_the_ai(turn: Turn) -> str | None:
    if turn.named is None:
        return None
    numbers = [n for n, dish in enumerate(turn.shown, 1) if dish.dish_id in turn.named.ids]
    if turn.named.is_open:
        dishes = " or ".join(f"dish {number}" for number in numbers)
        return (
            f"In the newest message the person names {dishes}. Call add_to_cart with the first of "
            "them: the page then asks which one. Don't search for it."
        )
    dishes = " and ".join(f"dish {number}" for number in numbers)
    return (
        f"In the newest message the person names {dishes} from your list. When they want it, call "
        "add_to_cart with its dish_id. Don't search for it."
    )


def why_no_search(db: Session, turn: Turn, arguments: dict) -> str | None:
    """The AI searches for a dish that they just named from the list. It is told so once."""
    if turn.named is None or turn.told_to_add or arguments.get("swap_out"):
        return None
    menu, query = menu_names(db), arguments.get("query")
    if isinstance(query, str) and query:
        words = [one.words for one in read(query, menu).mentions]
        names = [dish.name for dish in turn.shown if dish.dish_id in turn.named.ids]
        if not any(one <= {*words_of(name)} for one in words for name in names):
            return None  # the other dish of "masala dosa and a gulab jamun"
    elif len(read(turn.text, menu).mentions) > 1:
        return None
    turn.told_to_add = True
    return note_for_the_ai(turn)
