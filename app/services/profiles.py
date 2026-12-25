"""A person's food rules and delivery place."""

from typing import Literal, NamedTuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import Cart, Profile, User
from app.policy.food_rules import sort_allergies
from app.policy.location import CITY_POINTS, nearest_city
from app.policy.safety import Eater
from app.services.cart_rows import cart_city, lock_cart, save_quantities
from app.services.errors import AppError


class Point(NamedTuple):
    lat: float
    lng: float
    location_source: Literal["default", "device"]


def city_centre(city: str) -> Point:
    return Point(*CITY_POINTS[city], "default")


def city_near(lat: float, lng: float) -> str:
    """The city a current location is in. Nothing is saved here."""
    found = nearest_city(lat, lng)
    if found is None:
        *first_cities, last_city = CITY_POINTS
        raise AppError(
            422,
            "OUTSIDE_DELIVERY_AREA",
            f"Twiggy delivers only in {', '.join(first_cities)} and {last_city}. "
            "Pick one of these to look around.",
        )
    return found


def device_point(city: str, lat: float, lng: float) -> Point:
    """Checks a current location against the city on the form, and never changes that city."""
    found = city_near(lat, lng)
    if found != city:
        raise AppError(
            409,
            "CITY_MISMATCH",
            f"You picked {city}, but your current location is in {found}. Which one should we use?",
            picked_city=city,
            location_city=found,
        )
    return Point(lat, lng, "device")


def is_set_up(profile: Profile | None) -> bool:
    """Accounts from before the setup page have a row, but maybe no diet."""
    return profile is not None and profile.diet is not None


def find_profile(db: Session, user_id: UUID) -> Profile | None:
    """The profile, or None until the person has finished "Set up your profile"."""
    profile = db.get(Profile, user_id)
    return profile if is_set_up(profile) else None


def change_profile(profile: Profile, **new_values: object) -> None:
    """Saves the new values. The version goes up by one when something really changed."""
    if all(getattr(profile, name) == value for name, value in new_values.items()):
        return
    for name, value in new_values.items():
        setattr(profile, name, value)
    profile.version += 1


def not_set_up() -> AppError:
    return AppError(409, "PROFILE_NOT_SET_UP", "Please set up your profile first.")


def require_profile(db: Session, user_id: UUID) -> Profile:
    """The profile, for pages and tools that can't work without one."""
    profile = find_profile(db, user_id)
    if profile is None:
        raise not_set_up()
    return profile


def eater_of(profile: Profile) -> Eater:
    """This person's food rules, in the form the safety rules need."""
    return Eater(profile.diet, profile.allergens, profile.other_allergies)


def save_name(db: Session, user_id: UUID, name: str) -> None:
    """The name belongs to the account, not to the food rules, so no preview is cancelled."""
    db.get_one(User, user_id).name = name


def lock_profile(db: Session, user_id: UUID) -> Profile:
    """Reads the profile and makes other changes to it wait until this one is saved."""
    profile = db.get(Profile, user_id, with_for_update=True)
    if not is_set_up(profile):
        raise not_set_up()
    return profile


def allergies_not_clear() -> AppError:
    return AppError(422, "ALLERGIES_NOT_CLEAR", 'Choose your allergies, or choose "No allergies".')


def read_allergies(no_allergies: bool, allergies: list[str]) -> list[str] | None:
    """The allergens to save. None means "not answered".

    An allergy outside the seven is not saved: the restaurants' data doesn't cover it.
    """
    allergens, others = sort_allergies(allergies)
    if no_allergies and (allergens or others):
        raise allergies_not_clear()
    return allergens or ([] if no_allergies else None)


def set_up_profile(
    db: Session,
    user_id: UUID,
    diet: str,
    city: str,
    no_allergies: bool,
    allergies: list[str],
    budget: int | None,
    address_text: str,
    point: Point,
) -> Profile:
    """Saves the first profile. Later changes go through the two functions below."""
    # There may be no profile row to lock yet, so the user row is locked instead.
    db.get_one(User, user_id, with_for_update=True)
    profile = db.get(Profile, user_id)
    if is_set_up(profile):
        raise AppError(
            409, "ALREADY_SET_UP", "Your profile is already set up. Change it in My food rules."
        )
    values = {
        "diet": diet,
        "allergens": read_allergies(no_allergies, allergies),
        "other_allergies": [],
        "budget": budget,
        "city": city,
        "address_text": address_text or None,
        **point._asdict(),
    }
    if profile is None:
        profile = Profile(user_id=user_id, version=1, **values)
        db.add(profile)
    else:
        change_profile(profile, **values)
    return profile


def save_food_rules(
    db: Session,
    user_id: UUID,
    diet: str,
    no_allergies: bool,
    allergies: list[str],
    budget: int | None,
) -> Profile:
    allergens = read_allergies(no_allergies, allergies)
    profile = lock_profile(db, user_id)
    if allergens is None and profile.allergens is not None:
        # An emptied form must not quietly take an allergy away.
        raise allergies_not_clear()
    change_profile(
        profile,
        diet=diet,
        allergens=allergens,
        budget=budget,
    )
    return profile


def add_allergens(db: Session, user_id: UUID, allergens: list[str]) -> None:
    """Only for a tap on "Save to my food rules" in the chat. It adds, and changes nothing else."""
    profile = lock_profile(db, user_id)
    change_profile(profile, allergens=sorted({*(profile.allergens or []), *allergens}))


def save_location(
    db: Session,
    user_id: UUID,
    city: str,
    address_text: str,
    new_point: Point | None,
    clear_cart: bool = False,
) -> Profile:
    """Without a new point, the saved one is kept. In a new city it can't be: use the centre."""
    # The cart is locked before the profile here and in give_address. Two requests that lock them
    # in a different order could wait for each other forever.
    cart = lock_cart(db, user_id)
    profile = lock_profile(db, user_id)
    if city != profile.city:
        leave_cart_behind(db, cart, city, clear_cart)
        new_point = new_point or city_centre(city)
    point_values = new_point._asdict() if new_point else {}
    change_profile(profile, city=city, address_text=address_text or None, **point_values)
    return profile


def leave_cart_behind(db: Session, cart: Cart, new_city: str, clear_cart: bool) -> None:
    """Food from another city than the new one is cleared, but only after a yes."""
    old_city = cart_city(db, cart)
    if old_city in (None, new_city):  # empty, or food that is already from the new city
        return
    if not clear_cart:
        raise AppError(
            409,
            "CART_FROM_OTHER_CITY",
            f"Your cart is from {old_city}. Clear it and switch to {new_city}?",
            cart_city=old_city,
            new_city=new_city,
        )
    save_quantities(db, cart, None, {})
