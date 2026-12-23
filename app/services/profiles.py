"""A person's food rules and delivery place."""

from typing import Literal, NamedTuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Profile
from app.policy.food_rules import sort_allergies
from app.policy.location import CITY_POINTS, nearest_city
from app.services.errors import AppError


class Point(NamedTuple):
    lat: float
    lng: float
    location_source: Literal["default", "device"]


def city_centre(city: str) -> Point:
    return Point(*CITY_POINTS[city], "default")


def device_point(city: str, lat: float, lng: float) -> Point:
    """Checks a current location against the picked city. The server never picks one itself."""
    found = nearest_city(lat, lng)
    if found is None:
        *first_cities, last_city = CITY_POINTS
        raise AppError(
            422,
            "OUTSIDE_DELIVERY_AREA",
            f"Twiggy delivers only in {', '.join(first_cities)} and {last_city}. "
            "Pick one of these to look around.",
        )
    if found != city:
        raise AppError(
            409,
            "CITY_MISMATCH",
            f"You picked {city}, but your current location is in {found}. Which one should we use?",
            picked_city=city,
            location_city=found,
        )
    return Point(lat, lng, "device")


def create_profile(db: Session, user_id: UUID, city: str, address_text: str, point: Point) -> None:
    """Diet and allergies stay empty until the person chooses them."""
    db.add(Profile(user_id=user_id, city=city, address_text=address_text, **point._asdict()))


def get_profile(db: Session, user_id: UUID) -> Profile:
    return db.get_one(Profile, user_id)


def change_profile(profile: Profile, **new_values: object) -> None:
    """Saves the new values. The version goes up by one when something really changed."""
    if all(getattr(profile, name) == value for name, value in new_values.items()):
        return
    for name, value in new_values.items():
        setattr(profile, name, value)
    profile.version += 1


def lock_profile(db: Session, user_id: UUID) -> Profile:
    """Reads the profile and makes other changes to it wait until this one is saved."""
    return db.scalars(select(Profile).where(Profile.user_id == user_id).with_for_update()).one()


def save_food_rules(
    db: Session,
    user_id: UUID,
    diet: str,
    no_allergies: bool,
    allergies: list[str],
    budget: int | None,
) -> Profile:
    allergens, other_allergies = sort_allergies(allergies)
    has_allergies = bool(allergens or other_allergies)
    if has_allergies == no_allergies:  # both chosen, or neither
        raise AppError(
            422, "ALLERGIES_NOT_CLEAR", 'Choose your allergies, or choose "I have no allergies".'
        )
    profile = lock_profile(db, user_id)
    change_profile(
        profile,
        diet=diet,
        allergens=allergens,
        other_allergies=other_allergies,
        budget=budget,
    )
    return profile


def save_location(
    db: Session, user_id: UUID, city: str, address_text: str, new_point: Point | None
) -> Profile:
    """Without a new point, the saved one is kept. In a new city it can't be: use the centre."""
    profile = lock_profile(db, user_id)
    if new_point is None and city != profile.city:
        new_point = city_centre(city)
    point_values = new_point._asdict() if new_point else {}
    change_profile(profile, city=city, address_text=address_text, **point_values)
    return profile
