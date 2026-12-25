"""The hidden admin page. It shows how often Genie was misused, and marks a dish as sold out."""

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import admin_emails
from app.db.models import Dish, Restaurant, User
from app.policy.restaurant_text import clean_name
from app.services.errors import AppError
from app.services.flags import FlagCount, count_flags

MOST_DISHES = 30


class DishState(BaseModel):
    dish_id: str
    name: str
    price: int
    restaurant: str
    city: str
    available: bool


class DishStates(BaseModel):
    dishes: list[DishState]


class AdminPage(BaseModel):
    flags: list[FlagCount]
    sold_out: list[DishState]


def require_admin(db: Session, user_id: UUID) -> None:
    """Everybody else gets the same answer as for a page that doesn't exist."""
    if db.get_one(User, user_id).email not in admin_emails():
        raise AppError(404, "NOT_FOUND", "This page is not here.")


def admin_page(db: Session) -> AdminPage:
    return AdminPage(flags=count_flags(db), sold_out=read_dishes(db, Dish.available.is_(False)))


def find_dishes(db: Session, words: str) -> DishStates:
    """By a part of the name, or by the exact id."""
    fits = or_(Dish.name.icontains(words, autoescape=True), Dish.id == words.upper())
    return DishStates(dishes=read_dishes(db, fits, MOST_DISHES))


def read_dishes(db: Session, condition, limit: int | None = None) -> list[DishState]:
    query = select(Dish, Restaurant).join(Restaurant, Restaurant.id == Dish.restaurant_id)
    rows = db.execute(query.where(condition).order_by(Dish.name, Dish.id).limit(limit))
    return [
        DishState(
            dish_id=dish.id,
            name=clean_name(dish.name),
            price=dish.price,
            restaurant=clean_name(restaurant.name),
            city=restaurant.city,
            available=dish.available,
        )
        for dish, restaurant in rows
    ]


def set_available(db: Session, dish_id: str, available: bool) -> None:
    """Counts for everybody at once: search, carts and previews read it each time."""
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise AppError(404, "DISH_NOT_FOUND", "There is no dish with this id.")
    dish.available = available
    db.flush()
