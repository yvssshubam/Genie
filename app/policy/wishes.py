"""What the person asked for: a dish, a price, a time and so on.

Each filter answers "how far is this dish from the wish?". Zero means that it fits. So the
same small function can filter dishes and also find the nearest ones when nothing fits.
"""

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, replace

from app.policy.ranking import Option, rank
from app.policy.restaurant_text import CUISINES
from app.policy.safety import base_name


@dataclass(frozen=True)
class Wishes:
    query: str | None = None  # words from the dish's name
    cuisine: str | None = None
    spice_min: int | None = None
    spice_max: int | None = None
    max_price: int | None = None
    max_eta_minutes: int | None = None
    min_rating: float | None = None  # for the restaurant's rating
    prefer: str | None = None  # "quick" or "cheapest": an order, not a filter
    exclude_dish_ids: tuple[str, ...] = ()

    def has_filter(self) -> bool:
        return self != Wishes()


def over(value: float, limit: float | None) -> float:
    """How far the value is above the limit."""
    return 0 if limit is None else max(0, value - limit)


def under(value: float, limit: float | None) -> float:
    return 0 if limit is None else max(0, limit - value)


def query_gap(option: Option, wishes: Wishes) -> float:
    """Every word must be in the dish's name. "dosas" also finds "dosa"."""
    asked = split_words(wishes.query or "")
    return len(asked - split_words(option.dish.name))


def split_words(text: str) -> set[str]:
    words = text.lower().replace("(", " ").replace(")", " ").split()
    return {word.removesuffix("s") for word in words}


# Words for a cuisine that are not its name. All desserts are sold by Desserts restaurants.
CUISINE_WORDS = {"sweet": "Desserts", "dessert": "Desserts", "snack": "Street Food"}
CUISINE_WORDS |= {"meetha": "Desserts", "mithai": "Desserts", "nashta": "Street Food"}


def read_cuisine(wishes: Wishes) -> Wishes:
    """An AI may send "chinese food" or "sweet" as a dish name. It means the cuisine, so search
    for that."""
    words = split_words(wishes.query or "") - {"food"}
    if len(words) == 1 and (cuisine := CUISINE_WORDS.get(*words)):
        words = split_words(cuisine) - {"food"}
    for cuisine in CUISINES:
        if words == split_words(cuisine) - {"food"} and wishes.cuisine in (None, cuisine):
            return replace(wishes, query=None, cuisine=cuisine)
    return wishes


def cuisine_gap(option: Option, wishes: Wishes) -> float:
    return 0 if wishes.cuisine in (None, option.restaurant.cuisine) else 1


def spice_gap(option: Option, wishes: Wishes) -> float:
    level = option.dish.spice_level
    return under(level, wishes.spice_min) + over(level, wishes.spice_max)


Gap = Callable[[Option, Wishes], float]

# When nothing fits, these are given up in this order.
LIMITS: dict[str, Gap] = {
    "min_rating": lambda option, wishes: under(option.restaurant.rating, wishes.min_rating),
    "max_eta_minutes": lambda option, wishes: over(option.eta_minutes, wishes.max_eta_minutes),
    "max_price": lambda option, wishes: over(option.dish.price, wishes.max_price),
    "spice": spice_gap,
}
# The food itself. It is never given up quietly for something else.
FOOD: dict[str, Gap] = {
    "cuisine": cuisine_gap,
    "query": query_gap,
}
FILTERS = LIMITS | FOOD


def without_refused(options: list[Option], wishes: Wishes) -> list[Option]:
    """Leaves out the dishes the person said no to ("not these").

    Other sizes of those dishes go too, unless the person asked for that dish by name.
    """
    refused_ids = set(wishes.exclude_dish_ids)
    refused_names = {
        base_name(option.dish.name)
        for option in options
        if option.dish.id in refused_ids and not wishes.query
    }
    return [
        option
        for option in options
        if option.dish.id not in refused_ids and base_name(option.dish.name) not in refused_names
    ]


def matching(
    options: Iterable[Option], wishes: Wishes, without: Collection[str] = ()
) -> list[Option]:
    """The options that fit every wish, except the ones named in `without`."""
    checks = [gap for name, gap in FILTERS.items() if name not in without]
    return [option for option in options if all(gap(option, wishes) == 0 for gap in checks)]


def give_up_limits(options: list[Option], wishes: Wishes) -> tuple[list[str], list[Option]]:
    """Which limits left nothing over, and the nearest dishes when those are given up.

    `options` are all the right food. Tries to give up one limit. Only if that never helps,
    gives up more and more of them.
    """
    names = list(LIMITS)
    attempts = [[name] for name in names] + [names[:count] for count in range(2, len(names) + 1)]
    for given_up in attempts:
        found = matching(options, wishes, without=given_up)
        if found:
            # Only name the limits that really stood in the way.
            blockers = [
                name for name in given_up if any(LIMITS[name](one, wishes) for one in found)
            ]
            nearest = sorted(  # sorted() keeps the ranking for dishes that are equally near
                rank(found),
                key=lambda option: [LIMITS[name](option, wishes) for name in blockers],
            )
            return blockers, nearest
    return [], []
