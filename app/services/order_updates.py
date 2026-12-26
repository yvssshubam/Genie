"""What the chat says about an order by itself: accepted, being prepared, out for delivery,
delivered or cancelled. Our own code writes these lines, never an AI.

Nothing is saved: the status comes from the time (see order_status.py), so the line does too. A
saved line would also become the last message of the chat, and a yes counts only for that one.
"""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Order
from app.policy.day_parts import INDIA
from app.policy.hinglish import Language
from app.policy.in_hinglish import say_in
from app.policy.order_status import is_active, reached_after
from app.services.chat_rows import newest_conversation
from app.services.chat_state import read_state
from app.services.order_answers import OrderUpdate, OrderUpdates
from app.services.orders import LISTED_ORDERS, order_values, status_at
from app.services.sessions import SESSION_LIFETIME

LINES = {
    "ACCEPTED": "The restaurant accepted your order: {}.",
    "PREPARING": "Your order is being prepared: {}.",
    "OUT_FOR_DELIVERY": "Your order is out for delivery: {}.",
    "DELIVERED": "Your order was delivered: {}.",
    "CANCELLED": "Your order was cancelled: {}.",
}

Statuses = list[tuple[Order, str]]


def recent_orders(db: Session, user_id: UUID) -> Statuses:
    """The orders on their way, and those that ended since a page can be open: a login lives 7 days.
    So a laptop that slept still hears that its order arrived. The newest first, in one query: the
    stream asks this every 3 seconds."""
    arrives_at = Order.placed_at + func.make_interval(0, 0, 0, 0, 0, Order.eta_minutes)
    query = (
        select(Order, func.now())
        .filter_by(user_id=user_id)
        .where(arrives_at > func.now() - SESSION_LIFETIME)
        .order_by(Order.placed_at.desc(), Order.id)
        .limit(LISTED_ORDERS)
    )
    return [(order, status_at(order, now)) for order, now in db.execute(query)]


def show_updates(db: Session, user_id: UUID, recent: Statuses) -> OrderUpdates:
    chat = newest_conversation(db, user_id)
    language: Language = read_state(chat).language if chat else "english"
    values = [order_values(db, order) for order, _ in recent]
    names = [dishes_in_short([item.name for item in one["items"]]) for one in values]
    updates = []
    for place, (order, status) in enumerate(recent):
        others = [
            (names[at], other.restaurant_name)
            for at, (other, its_status) in enumerate(recent)
            if at != place and is_active(its_status)
        ]
        food = names[place] + which_one(order, names[place], others)
        line = line_for(language, status, food)
        updates.append(OrderUpdate(**values[place], line=line, since=began_at(order, status)))
    return OrderUpdates(orders=updates)


def dishes_in_short(names: list[str]) -> str:
    return ", ".join(names) if len(names) <= 2 else f"{names[0]} + {len(names) - 1} more"


def which_one(order: Order, dishes: str, others: list[tuple[str, str]]) -> str:
    """While another order is on its way: the restaurant, and the time when that is the same too."""
    if not others:
        return ""
    if (dishes, order.restaurant_name) not in others:
        return f" ({order.restaurant_name})"
    clock = f"{order.placed_at.astimezone(INDIA):%I:%M %p}".lstrip("0")
    return f" ({order.restaurant_name}, {clock})"


def line_for(language: Language, status: str, food: str) -> str | None:
    return say_in(language, LINES[status].format(food)) if status in LINES else None


def began_at(order: Order, status: str) -> datetime:
    if status == "CANCELLED":
        return order.cancelled_at
    minutes = reached_after(status, order.prep_minutes, order.eta_minutes)
    return order.placed_at + timedelta(minutes=minutes)
