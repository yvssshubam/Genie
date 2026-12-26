"""Placing an order, its status, and cancelling it."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import site_url
from app.db.models import Order, OrderItem, Preview
from app.policy.approval import ApprovalMode
from app.policy.order_status import can_cancel, status_after
from app.services.cart_rows import lock_cart, save_quantities
from app.services.chat_rows import add_order_message
from app.services.errors import AppError
from app.services.order_answers import OrderAnswer, OrderLine, OrderList, OrderPage, PlacedOrder
from app.services.previews import (
    ApprovalMethod,
    approve,
    check_address,
    check_approval,
    check_still_true,
    lock_preview,
    order_of,
)

LISTED_ORDERS = 20


def place_order(
    db: Session, user_id: UUID, confirmation_id: str | None, mode: ApprovalMode
) -> PlacedOrder:
    """Makes exactly one order from a preview. Call it inside one transaction.

    When the same id comes twice at the same moment, the second one waits for the cart. Then it
    finds the first one's order and gives that back.
    """
    if not confirmation_id:
        raise AppError(
            400,
            "CONFIRMATION_REQUIRED",
            "An order needs the confirmation id of a preview.",
            next_step="Call preview_order and show the person what it returns.",
        )
    cart = lock_cart(db, user_id)
    preview = lock_preview(db, user_id, confirmation_id)
    if preview is None:
        raise AppError(
            404,
            "CONFIRMATION_INVALID",
            "This confirmation id is not from one of your previews.",
            next_step="Call preview_order to get a confirmation id.",
        )
    order = order_of(db, preview)
    if order:  # even when the preview has expired: a retry must never look like a failure
        return PlacedOrder(**order_values(db, order), already_placed=True)

    check_still_true(db, cart, preview)
    check_address(preview)
    check_approval(db, preview, mode)
    order = save_order(db, preview)
    add_order_message(db, preview, order)
    save_quantities(db, cart, None, {})  # raises the version, so other previews stop working
    return PlacedOrder(**order_values(db, order), already_placed=False)


def approve_and_place(
    db: Session,
    user_id: UUID,
    confirmation_id: str,
    method: ApprovalMethod = "page",
    reasons: list[str] | None = None,
) -> PlacedOrder:
    """A person's yes. If placing fails, the approval is not saved either."""
    approve(db, user_id, confirmation_id, method, reasons)
    return place_order(db, user_id, confirmation_id, "human")


def save_order(db: Session, preview: Preview) -> Order:
    """Copies the preview: the person said yes to exactly these names, prices and address."""
    order = Order(
        user_id=preview.user_id,
        preview_id=preview.id,
        restaurant_id=preview.restaurant_id,
        restaurant_name=preview.restaurant_name,
        city=preview.city,
        total=preview.total,
        prep_minutes=preview.prep_minutes,
        eta_minutes=preview.eta_minutes,
        address_text=preview.address_text,
        deliver_to=preview.deliver_to,
    )
    db.add(order)
    db.flush()  # gives the order its id
    for position, item in enumerate(preview.items):
        db.add(
            OrderItem(
                order_id=order.id,
                position=position,
                dish_id=item["dish_id"],
                name=item["name"],
                price=item["price"],
                quantity=item["quantity"],
            )
        )
    db.flush()
    return order


def track_order(db: Session, user_id: UUID, order_id: str) -> OrderAnswer:
    return OrderAnswer(**order_values(db, require_order(db, user_id, order_id)))


def order_page(db: Session, user_id: UUID, order_id: str) -> OrderPage:
    order = require_order(db, user_id, order_id)
    return OrderPage(**order_values(db, order), address_text=order.address_text)


def list_orders(db: Session, user_id: UUID) -> OrderList:
    query = select(Order).filter_by(user_id=user_id).order_by(Order.placed_at.desc(), Order.id)
    rows = db.scalars(query.limit(LISTED_ORDERS)).all()
    return OrderList(orders=[OrderAnswer(**order_values(db, order)) for order in rows])


def count_active_orders(db: Session, user_id: UUID) -> int:
    """Placed, and neither cancelled nor delivered."""
    arrives_at = Order.placed_at + func.make_interval(0, 0, 0, 0, 0, Order.eta_minutes)
    query = select(func.count()).select_from(Order).filter_by(user_id=user_id, cancelled_at=None)
    return db.scalar(query.where(arrives_at > func.now()))


def cancel_order(db: Session, user_id: UUID, order_id: str) -> OrderAnswer:
    """Only before the cooking starts. Cancelling twice gives the same answer."""
    order = require_order(db, user_id, order_id, lock=True)
    status = status_of(db, order)
    if status != "CANCELLED":
        if not can_cancel(status):
            raise AppError(
                409,
                "TOO_LATE_TO_CANCEL",
                "It is too late to cancel: the restaurant has started this order.",
                order_status=status,
            )
        order.cancelled_at = func.now()
        db.flush()
    return OrderAnswer(**order_values(db, order))


def require_order(db: Session, user_id: UUID, order_id: str, lock: bool = False) -> Order:
    """Someone else's order gives the same answer as one that doesn't exist."""
    not_found = AppError(404, "ORDER_NOT_FOUND", "We can't find this order.")
    try:
        query = select(Order).filter_by(id=UUID(order_id), user_id=user_id)
    except ValueError:
        raise not_found from None
    order = db.scalar(query.with_for_update() if lock else query)
    if order is None:
        raise not_found
    return order


def status_of(db: Session, order: Order) -> str:
    # The database's clock, for both times. Two servers may not agree on the time.
    return status_at(order, db.scalar(select(func.now())))


def status_at(order: Order, now: datetime) -> str:
    if order.cancelled_at:
        return "CANCELLED"
    since = now - order.placed_at
    return status_after(since.total_seconds() / 60, order.prep_minutes, order.eta_minutes)


def order_url(order_id: str) -> str:
    """The link alone gives no access: the page needs the login of the same person."""
    return f"{site_url()}/orders/{order_id}"


def order_values(db: Session, order: Order) -> dict:
    status = status_of(db, order)
    rows = db.scalars(select(OrderItem).filter_by(order_id=order.id).order_by(OrderItem.position))
    return {
        "order_id": str(order.id),
        "status": status,
        "can_cancel": can_cancel(status),
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "city": order.city,
        "items": [
            OrderLine(
                dish_id=row.dish_id,
                name=row.name,
                price=row.price,
                quantity=row.quantity,
                line_total=row.price * row.quantity,
            )
            for row in rows
        ],
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "deliver_to": order.deliver_to,
        "placed_at": order.placed_at,
    }
