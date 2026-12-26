""" "Your usual": the dishes that a person ordered before, read from their own orders by code.

The counting rule: orders per restaurant and dish, and all sizes of a dish count together. Only
delivered orders count. One order is "last time", two or more are "your usual". Every dish is
checked again, and nothing is added without a yes.
"""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel

from app.db.models import Profile
from app.policy.ranking import Option, rank
from app.policy.restaurant_text import clean_name
from app.policy.safety import base_name
from app.services.answers import DishWithRestaurant, show_dish_with_restaurant
from app.services.no_match import can_order
from app.services.past_orders import OrderedDish, OrderedLine, ordered_dishes
from app.services.search import allergy_note, why_blocked

MOST_USUALS = 2
Kind = Literal["usual", "last_time"]


class Usuals(BaseModel):
    kind: Kind
    dishes: list[DishWithRestaurant]  # 0 to 2. All of them can be ordered now
    message: str | None  # why the first one can't be offered, and what is offered in its place
    allergy_note: str | None


def find_usuals(profile: Profile, lines: list[OrderedLine], options: list[Option]) -> Usuals | None:
    """`options` holds every dish in this person's city, also what they can't order."""
    kind, ordered = usuals_or_last(lines)
    if not ordered:
        return None
    by_id = {option.dish.id: option for option in options}
    offered, message = [], None
    first = by_id.get(ordered[0].last_dish_id)
    if first is None or not can_order(first):
        other = same_dish_elsewhere(options, ordered[0].name)
        message = why_not(profile, ordered[0], first, other)
        offered = [other] if other else []
    for one in ordered:
        option = by_id.get(one.last_dish_id)
        if option and can_order(option) and option not in offered:
            offered.append(option)
    offered = offered[:MOST_USUALS]
    return Usuals(
        kind=kind,
        dishes=[show_dish_with_restaurant(option) for option in offered],
        message=message,
        allergy_note=allergy_note(offered),
    )


def usuals_or_last(lines: list[OrderedLine]) -> tuple[Kind, list[OrderedDish]]:
    """Every dish must be what we call it: a usual, or else the last one."""
    ordered = ordered_dishes(lines)
    if usuals := [one for one in ordered if one.times >= 2]:
        return "usual", usuals
    return "last_time", ordered[:1]


@dataclass
class CheckedAgain:
    """For the chat: which of these dishes can be ordered now, and which can't."""

    there: list[tuple[OrderedDish, Option]] = field(default_factory=list)
    # Without an option: it is in another city, or not on the menu any more.
    gone: list[tuple[OrderedDish, Option | None]] = field(default_factory=list)


def check_again(ordered: list[OrderedDish], options: list[Option], most: int) -> CheckedAgain:
    """Goes on until `most` of them can be ordered. `options`: every dish in this person's city."""
    by_id, checked = {option.dish.id: option for option in options}, CheckedAgain()
    for one in ordered:
        if len(checked.there) == most:
            break
        option = by_id.get(one.last_dish_id)
        if option and can_order(option):
            checked.there.append((one, option))
        elif len(checked.gone) < most:
            checked.gone.append((one, option))
    return checked


def same_dish_elsewhere(options: list[Option], name: str) -> Option | None:
    same = [one for one in options if base_name(one.dish.name) == name and can_order(one)]
    return rank(same)[0] if same else None


def why_not(
    profile: Profile, dish: OrderedDish, option: Option | None, other: Option | None
) -> str:
    """ "Lemon Rice has peanut, so I can't offer it." With what comes in its place."""
    name = clean_name(dish.name)
    if dish.city != profile.city:
        if other is None:
            return f"I found no {name} for you in {profile.city}."
        return f"You had {name} in {dish.city}. This one is from a different restaurant."
    if option is None:
        reason = "is not on the menu any more"
    else:
        blocked = why_blocked(option)[0]
        reason = blocked.fact or {
            "RESTAURANT_CLOSED": f"is not possible: {clean_name(option.restaurant.name)} is closed",
            "DISH_UNAVAILABLE": "is not available right now",
        }.get(blocked.code, "doesn't fit your food rules")
    words = f"{name} {reason}."
    return f"{words} This one is a different {name}." if other else words
