""" "Your usual": the dishes that a person ordered before, read from their own orders by code.

The counting rule: orders per restaurant and dish, and all sizes of a dish count together. Only
delivered orders count. One order is "last time", two or more are "your usual". Every dish is
checked again, and nothing is added without a tap.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Order, OrderItem, Profile, Restaurant
from app.policy.ranking import Option, rank
from app.policy.restaurant_text import clean_name
from app.policy.safety import base_name
from app.services.answers import DishWithRestaurant, show_dish_with_restaurant
from app.services.no_match import can_order
from app.services.search import allergy_note, load_options, why_blocked

MOST_USUALS = 2


class Usuals(BaseModel):
    kind: Literal["usual", "last_time"]
    dishes: list[DishWithRestaurant]  # 0 to 2. All of them can be ordered now
    message: str | None  # why the first one can't be offered, and what is offered in its place
    allergy_note: str | None


@dataclass(frozen=True)
class OrderedDish:
    """One dish of one restaurant, in all its sizes."""

    name: str  # without the size
    times: int
    last_dish_id: str  # the size that was ordered last
    city: str


def find_usuals(db: Session, profile: Profile) -> Usuals | None:
    ordered = ordered_dishes(db, profile)
    if not ordered:
        return None
    kind = "usual" if ordered[0].times >= 2 else "last_time"
    # Every dish on the page must be what the page says: a usual, or the last one.
    ordered = [one for one in ordered if one.times >= 2] if kind == "usual" else ordered[:1]

    options = load_options(db, profile, Restaurant.city == profile.city)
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


def ordered_dishes(db: Session, profile: Profile) -> list[OrderedDish]:
    """The one with the most orders first, then the newest."""
    query = (
        select(Order, OrderItem)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.user_id == profile.user_id, Order.cancelled_at.is_(None))
        .order_by(Order.placed_at.desc(), Order.id, OrderItem.position)
    )
    now = datetime.now(UTC)
    orders: dict[tuple, set] = {}
    newest: dict[tuple, tuple[Order, OrderItem]] = {}  # in the order of the time
    for order, item in db.execute(query):
        if now < order.placed_at + timedelta(minutes=order.eta_minutes):
            continue  # not delivered yet
        key = (order.restaurant_id, base_name(item.name))
        orders.setdefault(key, set()).add(order.id)
        newest.setdefault(key, (order, item))
    times = Counter({key: len(ids) for key, ids in orders.items()})
    return [
        OrderedDish(base_name(item.name), times[key], item.dish_id, order.city)
        for key, (order, item) in sorted(newest.items(), key=lambda one: -times[one[0]])
    ]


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
