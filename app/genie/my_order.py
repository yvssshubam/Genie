""" "Where is my order?" and "cancel my order", answered without an AI.

So both also work when the AI is used up, and "cancel" works on the first try. A page with all
orders is always there too: "Your orders".
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Order
from app.genie.lines import STATUS_IN_WORDS
from app.policy.order_status import can_cancel
from app.services.errors import AppError
from app.services.order_answers import OrderAnswer
from app.services.orders import cancel_order, status_of, track_order

NO_ORDER = "You have no order yet."
WHICH_ORDER = "You have more than one order that can be cancelled. Please choose it in Your orders."
RECENT = 5  # orders


def answer_about_order(db: Session, user_id: UUID, wish: str) -> str:
    """`wish` is "where" or "cancel"."""
    query = select(Order).filter_by(user_id=user_id).order_by(Order.placed_at.desc()).limit(RECENT)
    orders = db.scalars(query).all()
    if not orders:
        return NO_ORDER
    if wish == "where":
        return where_it_is(track_order(db, user_id, str(orders[0].id)))
    open_ones = [order for order in orders if can_cancel(status_of(db, order))]
    if len(open_ones) > 1:
        return WHICH_ORDER
    try:
        now = cancel_order(db, user_id, str((open_ones or orders)[0].id))
    except AppError as error:
        return error.message
    return where_it_is(now)


def where_it_is(order: OrderAnswer) -> str:
    more = (
        "" if order.status in ("CANCELLED", "DELIVERED") else " You can follow it in Your orders."
    )
    return f"Your order from {order.restaurant_name} is {STATUS_IN_WORDS[order.status]}.{more}"
