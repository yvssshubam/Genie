"""Reads and writes the cart's rows. The rules about what may go in are in cart.py."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import Cart, CartItem, Restaurant


def find_cart(db: Session, user_id: UUID) -> Cart | None:
    """Only for reading. None: this person never had a cart."""
    return db.scalar(select(Cart).filter_by(user_id=user_id))


def lock_cart(db: Session, user_id: UUID) -> Cart:
    """Makes other changes to this cart wait until this one is saved. Every write starts here."""
    # Two first adds at the same moment: the second one waits here, then finds the first one's row.
    db.execute(
        insert(Cart).values(user_id=user_id).on_conflict_do_nothing(index_elements=["user_id"])
    )
    query = select(Cart).filter_by(user_id=user_id).with_for_update()
    # populate_existing: never trust a copy that was read before the lock.
    return db.scalars(query, execution_options={"populate_existing": True}).one()


def load_quantities(db: Session, cart: Cart) -> dict[str, int]:
    """Dish id to quantity, in the order the dishes were added."""
    query = (
        select(CartItem.dish_id, CartItem.quantity)
        .filter_by(cart_id=cart.id)
        .order_by(CartItem.added_at, CartItem.dish_id)
    )
    return {dish_id: quantity for dish_id, quantity in db.execute(query)}


def save_quantities(
    db: Session, cart: Cart, restaurant_id: str | None, quantities: dict[str, int]
) -> None:
    """Makes the locked cart hold exactly this. The version goes up if something changed."""
    if quantities == load_quantities(db, cart):
        return
    rows = {row.dish_id: row for row in db.scalars(select(CartItem).filter_by(cart_id=cart.id))}
    for dish_id, row in rows.items():
        if dish_id not in quantities:
            db.delete(row)
    for dish_id, quantity in quantities.items():
        if dish_id in rows:
            rows[dish_id].quantity = quantity
        else:
            db.add(CartItem(cart_id=cart.id, dish_id=dish_id, quantity=quantity))
    cart.restaurant_id = restaurant_id if quantities else None
    cart.version += 1
    db.flush()


def save_chat_allergies(db: Session, cart: Cart, allergies: list[str]) -> None:
    """Saves the locked cart's list. The version goes up if something changed."""
    if allergies != cart.avoid_allergens:
        cart.avoid_allergens = allergies
        cart.version += 1
        db.flush()


def close_previews(db: Session, cart: Cart) -> None:
    """The locked cart gets a new version, so no yes to an earlier preview counts any more."""
    cart.version += 1
    db.flush()


def cart_city(db: Session, cart: Cart) -> str | None:
    """The city of the restaurant in the cart. None when the cart is empty."""
    return db.scalar(select(Restaurant.city).filter_by(id=cart.restaurant_id))


def chat_allergies(db: Session, user_id: UUID) -> list[str]:
    """Allergies said in the chat. The profile's own allergies are not in this list."""
    return db.scalar(select(Cart.avoid_allergens).filter_by(user_id=user_id)) or []
