"""Chooses the dishes of "You might like" and writes the line under the title.

Pure rules: the caller passes only dishes that this person can order now, within their budget.
"""

from collections.abc import Collection, Mapping

from app.policy.ranking import Option, rank
from app.policy.restaurant_text import CUISINES, clean_name
from app.policy.safety import base_name

MOST_PICKS = 3


def name_without_size(name: str) -> str:
    return base_name(clean_name(name))


def choose_for_home(
    options: list[Option],
    course: Collection[str],
    times_ordered: Mapping[str, int],
    ordered_names: Collection[str],
) -> list[Option]:
    """Up to three dishes with different names, none of them ordered before.

    `course` has the cuisines that fit now, `times_ordered` the number of orders of each cuisine.
    """
    by_cuisine: dict[str, list[Option]] = {}
    for option in rank(options):
        if option.restaurant.cuisine in CUISINES:
            by_cuisine.setdefault(option.restaurant.cuisine, []).append(option)
    # Most ordered first. sorted() keeps the order of equal ones: the better best dish first.
    cuisines = sorted(by_cuisine, key=lambda name: -times_ordered.get(name, 0))

    picks: list[Option] = []
    used = set(ordered_names)

    def take_best(cuisine: str) -> bool:
        """The best dish of this cuisine that isn't used yet. False when there is none."""
        if len(picks) == MOST_PICKS:
            return False
        for option in by_cuisine[cuisine]:
            name = name_without_size(option.dish.name)
            if name not in used:
                used.add(name)
                picks.append(option)
                return True
        return False

    # What fits now: one dish of each cuisine, then the next one of each.
    while any([take_best(name) for name in cuisines if name in course]):
        pass
    # Still not three: the other cuisines, one after the other.
    for name in cuisines:
        while name not in course and take_best(name):
            pass
    return picks


def reason_for_picks(
    words: str, picks: list[Option], times_ordered: Mapping[str, int], order_count: int
) -> str:
    """ "For dinner, based on your North Indian and Chinese orders." Only what is true."""
    shown = list(dict.fromkeys(option.restaurant.cuisine for option in picks))
    known = [name for name in shown if times_ordered.get(name)]
    if not known:
        return f"{words}, the best rated that fit your food rules."
    if len(known) < len(shown):
        orders = "last order" if order_count == 1 else "orders"
        return f"{words}, based on your {orders} and top ratings."
    orders = "order" if order_count == 1 else "orders"
    return f"{words}, based on your {in_words(known)} {orders}."


def in_words(names: list[str]) -> str:
    """ "A", "A and B", "A, B and C"."""
    *most, last = names
    return f"{', '.join(most)} and {last}" if most else last
