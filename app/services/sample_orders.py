"""A few past orders for "Try the demo", so that the visitor sees what a known guest sees.

They are samples: nobody ordered or cooked them. They fit the food rules that the visitor just
saved, and they are already delivered.
"""

from datetime import datetime, time, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Preview, Profile
from app.policy.day_parts import INDIA
from app.policy.ranking import Option
from app.policy.restaurant_text import clean_name
from app.policy.safety import base_name
from app.services.cart_rows import lock_cart
from app.services.menu_pages import dishes_that_fit, within_budget
from app.services.orders import save_order

# Priya's orders: the dish, how many days ago, and the time in India. A part of the day with two or
# more orders has only cuisines that fit it anyway, so "You might like" follows the clock.
MASALA_DOSA = "D2118"  # (Large), Sweet Corner 85
KADAI_PANEER = "D1815"  # (Regular), Tadka Cafe 73
PANI_PURI = "D2721"  # (Special), Urban Junction 109
HAKKA_NOODLES = "D0472"  # (Regular), Royal Co 19
GULAB_JAMUN = "D0751"  # Biryani Express 31
PRIYAS_ORDERS = [
    (PANI_PURI, 1, time(17, 30)),
    (MASALA_DOSA, 2, time(9, 0)),
    (KADAI_PANEER, 3, time(20, 0)),
    (MASALA_DOSA, 5, time(9, 30)),
    (HAKKA_NOODLES, 6, time(13, 0)),
    (KADAI_PANEER, 8, time(13, 30)),
    (MASALA_DOSA, 9, time(8, 45)),
    (GULAB_JAMUN, 12, time(22, 0)),
]

# With other food rules or in another city: two dishes by turns, so each one was ordered twice.
LIKED = ("Masala Dosa", "Kadai Paneer")  # when they fit. Else the best rated dishes
OTHER_ORDERS = [(3, time(20, 0)), (5, time(9, 0)), (9, time(13, 0)), (12, time(17, 30))]
NO_ADDRESS = "Sample address"


def add_sample_orders(db: Session, profile: Profile) -> None:
    orders = choose_orders(within_budget(profile, dishes_that_fit(db, profile)))
    if not orders:
        return
    cart = lock_cart(db, profile.user_id)
    today = datetime.now(INDIA).date()
    for option, days_ago, clock in orders:
        preview = sample_preview(profile, cart.id, option)
        db.add(preview)
        db.flush()
        order = save_order(db, preview)
        order.placed_at = datetime.combine(today - timedelta(days=days_ago), clock, INDIA)
    db.flush()


def choose_orders(ranked: list[Option]) -> list[tuple[Option, int, time]]:
    by_id = {option.dish.id: option for option in ranked}
    if all(dish_id in by_id for dish_id, _, _ in PRIYAS_ORDERS):
        return [(by_id[dish_id], days_ago, clock) for dish_id, days_ago, clock in PRIYAS_ORDERS]
    dishes = pick_dishes(ranked)
    return [
        (dishes[turn % len(dishes)], days_ago, clock)
        for turn, (days_ago, clock) in enumerate(OTHER_ORDERS[: 2 * len(dishes)])
    ]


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
