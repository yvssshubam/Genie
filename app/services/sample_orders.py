"""A few past orders for "Try the demo", so that the visitor sees "your usual".

They are samples: nobody ordered or cooked them. They are made from dishes that fit the food rules
that the visitor just saved, and they are already delivered.
"""

from datetime import timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Preview, Profile
from app.policy.ranking import Option
from app.policy.restaurant_text import clean_name
from app.policy.safety import base_name
from app.services.cart_rows import lock_cart
from app.services.menu_pages import dishes_that_fit, within_budget
from app.services.orders import save_order

LIKED = ("Masala Dosa", "Kadai Paneer")  # when they fit. Else the best rated dishes
DAYS_AGO = (3, 5, 9, 12)  # the two dishes by turns, so each one was ordered twice
NO_ADDRESS = "Sample address"


def add_sample_orders(db: Session, profile: Profile) -> None:
    dishes = pick_dishes(within_budget(profile, dishes_that_fit(db, profile)))
    if not dishes:
        return
    cart = lock_cart(db, profile.user_id)
    for turn, days_ago in enumerate(DAYS_AGO[: 2 * len(dishes)]):
        preview = sample_preview(profile, cart.id, dishes[turn % len(dishes)])
        db.add(preview)
        db.flush()
        order = save_order(db, preview)
        order.placed_at = func.now() - timedelta(days=days_ago)
    db.flush()


def pick_dishes(ranked: list[Option]) -> list[Option]:
    """Two different dishes."""
    best: dict[str, Option] = {}
    for option in ranked:
        best.setdefault(base_name(option.dish.name), option)
    liked = [best[name] for name in LIKED if name in best]
    others = [option for option in best.values() if option not in liked]
    return [*liked, *others][:2]


def sample_preview(profile: Profile, cart_id: object, option: Option) -> Preview:
    """Every order belongs to a preview. This one has expired, so it can never be used."""
    dish, restaurant = option.dish, option.restaurant
    return Preview(
        user_id=profile.user_id,
        cart_id=cart_id,
        cart_version=0,
        profile_version=profile.version,
        restaurant_id=restaurant.id,
        restaurant_name=clean_name(restaurant.name),
        city=restaurant.city,
        items=[
            {
                "dish_id": dish.id,
                "name": clean_name(dish.name),
                "price": dish.price,
                "quantity": 1,
                "line_total": dish.price,
                "spice_level": dish.spice_level,
            }
        ],
        total=dish.price,
        prep_minutes=dish.prep_minutes,
        eta_minutes=round(option.eta_minutes),
        notes=[],
        approval_reasons=[],
        address_text=profile.address_text or NO_ADDRESS,
        deliver_to=f"Home, {profile.city}",
        question=None,
        expires_at=func.now() - timedelta(days=1),
    )
