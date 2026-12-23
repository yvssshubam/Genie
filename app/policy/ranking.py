"""Puts dishes in order and takes the best three. Only safe dishes may be passed in."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from app.policy.safety import Dish, Verdict, base_name

QUICK_WINDOW_MINUTES = 5


class RatedDish(Dish, Protocol):
    rating: float
    available: bool


class Restaurant(Protocol):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool


@dataclass(frozen=True)
class Option:
    """One dish that a person might order, with everything we need to compare it."""

    dish: RatedDish
    restaurant: Restaurant
    eta_minutes: float  # not rounded: cooking time plus travel time
    verdict: Verdict

    @property
    def rating(self) -> float:
        """Restaurant and dish rating together. The sum gives the same order as the average.

        Rounded, because 4.6 + 4.9 and 4.7 + 4.8 must count as equal.
        """
        return round(self.restaurant.rating + self.dish.rating, 1)


def rank(options: Iterable[Option], prefer: str | None = None) -> list[Option]:
    """Best rated first, then faster, then cheaper.

    "quick" first keeps only dishes within 5 minutes of the fastest one.
    "cheapest" puts the price before the rating.
    """
    options = list(options)
    if prefer == "quick" and options:
        fastest = min(option.eta_minutes for option in options)
        options = [
            option
            for option in options
            if round(option.eta_minutes - fastest, 6) <= QUICK_WINDOW_MINUTES
        ]

    def order(option: Option) -> tuple:
        price_first = option.dish.price if prefer == "cheapest" else 0
        # The id is last, so the same question always gets the same answer.
        return (
            price_first,
            -option.rating,
            option.eta_minutes,
            option.dish.price,
            option.dish.id,
        )

    return sorted(options, key=order)


def pick_dishes(ranked: Iterable[Option], limit: int = 3) -> list[Option]:
    """The first three different dishes. Sizes of one dish count as the same dish."""
    picks = []
    names = set()
    for option in ranked:
        name = base_name(option.dish.name)
        if name in names:
            continue
        names.add(name)
        picks.append(option)
        if len(picks) == limit:
            break
    return picks
