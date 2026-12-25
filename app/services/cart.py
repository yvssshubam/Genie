"""The cart. Only a safe dish, that can be ordered now, gets in.

The website and the MCP tools both use these functions. Each one is called inside one
transaction, so an error leaves the cart as it was.
"""

from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import Cart, Dish, Profile, Restaurant
from app.policy.food_rules import sort_allergies
from app.policy.ranking import Option
from app.policy.restaurant_text import clean_name
from app.policy.safety import Status, base_name
from app.policy.wishes import Wishes
from app.services.answers import (
    CartAfterRemoval,
    CartAnswer,
    show_cart_line,
    show_dish_with_restaurant,
    show_reasons,
    show_restaurant,
)
from app.services.cart_rows import (
    find_cart,
    load_quantities,
    lock_cart,
    save_chat_allergies,
    save_quantities,
)
from app.services.chat_rows import note_genie_only
from app.services.errors import AppError
from app.services.no_match import (
    available_cuisines,
    can_order,
    next_step,
    similar_dishes,
)
from app.services.profiles import require_profile
from app.services.search import allergy_note, city_note, load_options, why_blocked

MAX_PER_DISH = 50
MAX_ITEMS = 100


def view_cart(db: Session, user_id: UUID) -> CartAnswer:
    """The cart now. Every dish is checked again: rules, prices and menus can change."""
    profile = require_profile(db, user_id)
    cart = find_cart(db, user_id)
    if cart is None:
        cart = Cart(user_id=user_id, version=1, avoid_allergens=[])  # only to show, never saved
        return show_cart(db, profile, cart, {})
    return show_cart(db, profile, cart, load_quantities(db, cart))


def add_to_cart(
    db: Session,
    user_id: UUID,
    dish_id: str,
    quantity: int | None = None,
    mode: Literal["add", "set"] = "add",
    replaces_dish_id: str | None = None,
    replace_cart: bool = False,
) -> CartAnswer:
    """Adds a dish, sets its quantity, or puts it in the place of another one.

    "set" with quantity 0 takes the dish out. Without a quantity, a swap keeps the old one,
    and anything else means 1. `replace_cart` is the yes to clearing another restaurant's food.
    """
    if mode not in ("add", "set"):
        raise ValueError(f"unknown mode: {mode}")
    check_quantity(quantity, may_be_zero=mode == "set" and replaces_dish_id is None)
    profile = require_profile(db, user_id)
    cart = lock_cart(db, user_id)
    quantities = load_quantities(db, cart)

    if quantity == 0:
        take_out(quantities, dish_id)
        save_quantities(db, cart, cart.restaurant_id, quantities)
        return show_cart(db, profile, cart, quantities)

    old_quantity = take_out(quantities, replaces_dish_id) if replaces_dish_id else 1
    dish = require_orderable(db, profile, dish_id)
    if cart.restaurant_id not in (None, dish.restaurant_id):
        if not replace_cart:
            raise restaurant_conflict(db, cart, dish)
        quantities = {}

    already_there = quantities.get(dish_id, 0) if mode == "add" else 0
    quantities[dish_id] = already_there + (quantity or old_quantity)
    check_limits(quantities, dish_id)
    save_quantities(db, cart, dish.restaurant_id, quantities)
    return show_cart(db, profile, cart, quantities)


def remember_allergies(
    db: Session, user_id: UUID, words: list[str], *, from_genie: bool = False
) -> bool:
    """Saves allergies said in a chat. They are only added here, so rules only get stricter.
    True when one of them is new.

    `from_genie`: said in our own chat. "Only this chat" can end such an allergy, but never one
    that another app gave too, before or after it.

    Call it in its own transaction, before adding a dish. If the dish is refused, that
    transaction is undone, and the allergy must not be lost with it.
    """
    require_profile(db, user_id)
    cart = lock_cart(db, user_id)
    before = cart.avoid_allergens
    known, _ = sort_allergies([*before, *words])  # only the seven are saved
    save_chat_allergies(db, cart, known)
    if from_genie:
        note_genie_only(db, user_id, add=[name for name in known if name not in before])
    else:
        note_genie_only(db, user_id, remove=sort_allergies(words)[0])
    return known != before


def remove_chat_allergy(db: Session, user_id: UUID, allergy: str) -> CartAfterRemoval:
    """Only for the ✕ on the cart page. Never call it from an MCP tool or because of a message.

    The profile's own allergies are not touched.
    """
    profile = require_profile(db, user_id)
    cart = lock_cart(db, user_id)
    save_chat_allergies(db, cart, [name for name in cart.avoid_allergens if name != allergy])
    note_genie_only(db, user_id, remove=[allergy])
    answer = show_cart(db, profile, cart, load_quantities(db, cart))
    in_profile = [*(profile.allergens or []), *profile.other_allergies]
    return CartAfterRemoval(**answer.model_dump(), still_in_food_rules=allergy in in_profile)


def clear_cart(db: Session, user_id: UUID) -> CartAnswer:
    """Takes all dishes out. The allergies said in the chat stay."""
    profile = require_profile(db, user_id)
    cart = lock_cart(db, user_id)
    save_quantities(db, cart, None, {})
    return show_cart(db, profile, cart, {})


def check_quantity(quantity: int | None, may_be_zero: bool) -> None:
    if quantity is None:
        return
    lowest = 0 if may_be_zero else 1
    # type() and not isinstance(): in Python, True also counts as an int.
    if type(quantity) is not int or not lowest <= quantity <= MAX_PER_DISH:
        raise quantity_limit(f"The quantity must be a whole number from 1 to {MAX_PER_DISH}.")


def check_limits(quantities: dict[str, int], dish_id: str) -> None:
    if quantities[dish_id] > MAX_PER_DISH:
        raise quantity_limit(f"A cart can hold at most {MAX_PER_DISH} of one dish.")
    if sum(quantities.values()) > MAX_ITEMS:
        raise quantity_limit(f"A cart can hold at most {MAX_ITEMS} items.")


def quantity_limit(message: str) -> AppError:
    return AppError(422, "QUANTITY_LIMIT", message)


def take_out(quantities: dict[str, int], dish_id: str) -> int:
    """Removes a dish and says how many there were."""
    if dish_id not in quantities:
        raise AppError(404, "DISH_NOT_IN_CART", "This dish is not in your cart.")
    return quantities.pop(dish_id)


def require_orderable(db: Session, profile: Profile, dish_id: str) -> Dish:
    """The dish, or an error that says why not and offers the closest dishes that can be ordered."""
    options = load_options(db, profile, Dish.id == dish_id)
    if not options:
        raise AppError(404, "DISH_NOT_FOUND", "We can't find this dish.")
    option = options[0]
    if can_order(option):
        return option.dish

    reasons = why_blocked(option)
    is_safe = option.verdict.status == Status.SAFE
    raise AppError(
        409,
        reasons[0].code if is_safe else "DISH_BLOCKED",
        " ".join(["You can't add this dish.", *(reason.message for reason in reasons)]),
        dish_name=clean_name(base_name(option.dish.name)),
        verdict=option.verdict.status.value,
        reasons=[reason.model_dump() for reason in show_reasons(reasons)],
        **offer_instead(db, profile, option),
    )


def offer_instead(db: Session, profile: Profile, blocked: Option) -> dict:
    """Up to three similar dishes, or the cuisines to choose from. Nothing is added here."""
    in_city = load_options(db, profile, Restaurant.city == blocked.restaurant.city)
    orderable = [option for option in in_city if can_order(option)]
    same_place = [one for one in orderable if one.restaurant.id == blocked.restaurant.id]
    # The same restaurant first, because a cart holds food from one restaurant.
    wishes = Wishes(query=base_name(blocked.dish.name))
    similar = similar_dishes(same_place, wishes, [blocked])
    similar = similar or similar_dishes(orderable, wishes, [blocked])
    if similar:
        return {
            "alternatives": [show_dish_with_restaurant(one).model_dump() for one in similar],
            "allergy_note": allergy_note(similar),
        }
    cuisines = available_cuisines(in_city)
    return {
        "alternatives": [],
        "available_cuisines": cuisines,
        "next_step": next_step(False, cuisines),
    }


def restaurant_conflict(db: Session, cart: Cart, dish: Dish) -> AppError:
    old_name, new_name = (
        clean_name(db.get_one(Restaurant, restaurant_id).name)
        for restaurant_id in (cart.restaurant_id, dish.restaurant_id)
    )
    return AppError(
        409,
        "CART_RESTAURANT_CONFLICT",
        "Your cart has food from another restaurant. Clear it and add this dish instead?",
        cart_restaurant=old_name,
        new_restaurant=new_name,
    )


def show_cart(db: Session, profile: Profile, cart: Cart, quantities: dict[str, int]) -> CartAnswer:
    options = load_options(db, profile, Dish.id.in_(quantities)) if quantities else []
    by_id = {option.dish.id: option for option in options}
    restaurant = options[0].restaurant if options else None
    return CartAnswer(
        version=cart.version,
        restaurant=show_restaurant(restaurant) if restaurant else None,
        items=[
            show_cart_line(by_id[dish_id], quantity, why_blocked(by_id[dish_id]))
            for dish_id, quantity in quantities.items()
        ],
        item_count=sum(quantities.values()),
        total=sum(by_id[dish_id].dish.price * number for dish_id, number in quantities.items()),
        can_order=bool(options) and all(can_order(option) for option in options),
        city_note=city_note(profile, restaurant.city) if restaurant else None,
        allergy_note=allergy_note(options),
        avoid_allergens=cart.avoid_allergens,
    )
