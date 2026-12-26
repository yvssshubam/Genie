"""The pages of the open menu on the website: the first one, and one for each cuisine.

They only read. Every dish went through the same checks as in search_restaurants, so nothing here
can be a dish that the cart would refuse.
"""

from datetime import UTC, datetime

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Profile, Restaurant
from app.policy.ranking import Option, rank
from app.policy.restaurant_text import CUISINES, clean_name
from app.policy.safety import base_name
from app.policy.wishes import Wishes, matching
from app.services.answers import DishWithRestaurant, show_dish_with_restaurant
from app.services.home_dishes import HomePicks, OrderedBefore, ordered_before, pick_for_home
from app.services.no_match import can_order
from app.services.past_orders import ordered_lines
from app.services.search import allergy_note, load_options
from app.services.usuals import Usuals, find_usuals

DISHES_ON_THE_FIRST_PAGE = 6


class DishToAskFor(BaseModel):
    """A dish by its name, without its size. A tap asks Twiggy to find a good one."""

    name: str
    from_price: int  # the lowest price that this person can order it for now


class FirstPage(BaseModel):
    dishes: list[DishToAskFor]
    cuisines: list[str]  # those with at least one dish for this person, whatever it costs
    open_restaurants: int
    ordered: OrderedBefore  # the first page
    picks: HomePicks  # the second page. Without a dish it shows `dishes`
    # With the reason when a usual can't be ordered. None: no delivered order yet
    usuals: Usuals | None


class CuisinePage(BaseModel):
    best: DishWithRestaurant | None  # None: nothing here fits this person now
    dishes: list[DishToAskFor]
    note: str | None  # what we can truly say about the allergens


def first_page(db: Session, profile: Profile, now: datetime | None = None) -> FirstPage:
    now = now or datetime.now(UTC)
    options = load_options(db, profile, Restaurant.city == profile.city)
    ranked = rank([option for option in options if can_order(option)])
    affordable = within_budget(profile, ranked)
    lines = ordered_lines(db, profile.user_id, now)
    has_a_dish = {option.restaurant.cuisine for option in ranked}
    by_cuisine: dict[str, list[Option]] = {}
    for option in affordable:
        if option.restaurant.cuisine in CUISINES:
            by_cuisine.setdefault(option.restaurant.cuisine, []).append(option)
    is_open = select(func.count()).select_from(Restaurant).filter_by(is_open=True)
    return FirstPage(
        dishes=by_turns(list(by_cuisine.values()))[:DISHES_ON_THE_FIRST_PAGE],
        cuisines=[name for name in CUISINES if name in has_a_dish],
        open_restaurants=db.scalar(is_open.filter_by(city=profile.city)),
        ordered=ordered_before(lines, options, profile.city),
        picks=pick_for_home(lines, affordable, now),
        usuals=find_usuals(profile, lines, options),
    )


def cuisine_page(db: Session, profile: Profile, cuisine: str) -> CuisinePage:
    """Everything of this cuisine that they can order. The budget hides nothing here."""
    ranked = dishes_that_fit(db, profile, Restaurant.cuisine == cuisine)
    if not ranked:
        return CuisinePage(best=None, dishes=[], note=None)
    best = base_name(ranked[0].dish.name)
    others = [option for option in ranked if base_name(option.dish.name) != best]
    return CuisinePage(
        best=show_dish_with_restaurant(ranked[0]),
        dishes=names_with_prices(others),
        note=allergy_note(ranked),
    )


def dishes_that_fit(db: Session, profile: Profile, *conditions: object) -> list[Option]:
    """All dishes that they can order now, the best first."""
    options = load_options(db, profile, Restaurant.city == profile.city, *conditions)
    return rank([option for option in options if can_order(option)])


def within_budget(profile: Profile, options: list[Option]) -> list[Option]:
    """What we suggest ourselves keeps to the usual budget, like a rough wish in the chat."""
    return matching(options, Wishes(max_price=profile.budget))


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
