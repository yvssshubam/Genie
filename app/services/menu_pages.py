"""The pages of the open menu on the website: the first one, and one for each cuisine.

They only read. Every dish went through the same checks as in search_restaurants, so nothing here
can be a dish that the cart would refuse.
"""

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Profile, Restaurant
from app.policy.ranking import Option, rank
from app.policy.restaurant_text import CUISINES, clean_name
from app.policy.safety import base_name
from app.policy.wishes import Wishes, matching
from app.services.answers import DishWithRestaurant, show_dish_with_restaurant
from app.services.no_match import can_order
from app.services.search import allergy_note, load_options
from app.services.usuals import Usuals, find_usuals

DISHES_ON_THE_FIRST_PAGE = 6
DISHES_UNDER_THE_BEST = 4


class DishToAskFor(BaseModel):
    """A dish by its name, without its size. A tap asks Twiggy to find a good one."""

    name: str
    from_price: int  # the lowest price that this person can order it for now


class FirstPage(BaseModel):
    dishes: list[DishToAskFor]
    cuisines: list[str]  # only those with at least one dish for this person
    open_restaurants: int
    usuals: Usuals | None  # None: no delivered order yet


class CuisinePage(BaseModel):
    best: DishWithRestaurant | None  # None: nothing here fits this person now
    dishes: list[DishToAskFor]
    note: str | None  # what we can truly say about the allergens


def first_page(db: Session, profile: Profile) -> FirstPage:
    ranked = dishes_that_fit(db, profile)
    by_cuisine: dict[str, list[Option]] = {}
    for option in ranked:
        if option.restaurant.cuisine in CUISINES:
            by_cuisine.setdefault(option.restaurant.cuisine, []).append(option)
    is_open = select(func.count()).select_from(Restaurant).filter_by(is_open=True)
    return FirstPage(
        dishes=by_turns(list(by_cuisine.values()))[:DISHES_ON_THE_FIRST_PAGE],
        cuisines=[name for name in CUISINES if name in by_cuisine],
        open_restaurants=db.scalar(is_open.filter_by(city=profile.city)),
        usuals=find_usuals(db, profile),
    )


def cuisine_page(db: Session, profile: Profile, cuisine: str) -> CuisinePage:
    ranked = dishes_that_fit(db, profile, Restaurant.cuisine == cuisine)
    if not ranked:
        return CuisinePage(best=None, dishes=[], note=None)
    best = base_name(ranked[0].dish.name)
    others = [option for option in ranked if base_name(option.dish.name) != best]
    return CuisinePage(
        best=show_dish_with_restaurant(ranked[0]),
        dishes=names_with_prices(others)[:DISHES_UNDER_THE_BEST],
        note=allergy_note(ranked),
    )


def dishes_that_fit(db: Session, profile: Profile, *conditions: object) -> list[Option]:
    """The best first. Like a rough wish in the chat, they keep to the usual budget."""
    options = load_options(db, profile, Restaurant.city == profile.city, *conditions)
    orderable = [option for option in options if can_order(option)]
    return rank(matching(orderable, Wishes(max_price=profile.budget)))


def names_with_prices(ranked: list[Option]) -> list[DishToAskFor]:
    """Each dish once, in the order of its best version."""
    lowest: dict[str, int] = {}
    for option in ranked:
        name, price = clean_name(base_name(option.dish.name)), option.dish.price
        lowest[name] = min(price, lowest.get(name, price))
    return [DishToAskFor(name=name, from_price=price) for name, price in lowest.items()]


def by_turns(cuisines: list[list[Option]]) -> list[DishToAskFor]:
    """The best dish of each cuisine, then the second one of each. So the page shows many kinds
    of food, and not six times the same one."""
    # From all of them together: the lowest price counts wherever the dish is sold.
    prices = {
        dish.name: dish for dish in names_with_prices([one for part in cuisines for one in part])
    }
    lists = [[dish.name for dish in names_with_prices(part)] for part in cuisines]
    longest = max((len(names) for names in lists), default=0)
    turns = [names[turn] for turn in range(longest) for names in lists if turn < len(names)]
    return [prices[name] for name in dict.fromkeys(turns)]
