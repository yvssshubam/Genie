"""What one person has ordered, read once for everything that the first page says about it."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Order, OrderItem, Restaurant
from app.policy.safety import base_name


@dataclass(frozen=True)
class OrderedLine:
    """One line of an order."""

    order_id: UUID
    restaurant_id: str
    cuisine: str
    city: str
    dish_id: str
    name: str  # with the size, as it was ordered
    placed_at: datetime
    is_delivered: bool  # False: cancelled, or still on its way


@dataclass(frozen=True)
class OrderedDish:
    """One dish of one restaurant, in all its sizes."""

    name: str  # without the size
    times: int
    last_dish_id: str  # the size that was ordered last
    city: str


def ordered_lines(db: Session, user_id: UUID, now: datetime) -> list[OrderedLine]:
    """The newest order first. Only this person's own orders."""
    query = (
        select(Order, OrderItem, Restaurant.cuisine)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(Order.user_id == user_id)
        .order_by(Order.placed_at.desc(), Order.id, OrderItem.position)
    )
    return [
        OrderedLine(
            order_id=order.id,
            restaurant_id=order.restaurant_id,
            cuisine=cuisine,
            city=order.city,
            dish_id=item.dish_id,
            name=item.name,
            placed_at=order.placed_at,
            is_delivered=order.cancelled_at is None
            and now >= order.placed_at + timedelta(minutes=order.eta_minutes),
        )
        for order, item, cuisine in db.execute(query)
    ]


def ordered_dishes(lines: Iterable[OrderedLine]) -> list[OrderedDish]:
    """What was delivered: the dish with the most orders first, then the newest."""
    orders: dict[tuple, set] = {}
    newest: dict[tuple, OrderedLine] = {}  # in the order of the time
    for line in lines:
        if not line.is_delivered:
            continue
        key = (line.restaurant_id, base_name(line.name))
        orders.setdefault(key, set()).add(line.order_id)
        newest.setdefault(key, line)
    return [
        OrderedDish(base_name(line.name), len(orders[key]), line.dish_id, line.city)
        for key, line in sorted(newest.items(), key=lambda one: -len(orders[one[0]]))
    ]


def orders_of_each_cuisine(lines: Iterable[OrderedLine]) -> Counter[str]:
    """How many different orders had food of each cuisine."""
    return Counter(cuisine for _, cuisine in {(line.order_id, line.cuisine) for line in lines})
