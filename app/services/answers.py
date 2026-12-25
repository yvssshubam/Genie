"""What search and menus give back, to the website and to the MCP tools.

Every text from a restaurant is cleaned here, in one place. A description has no field at all,
so it can't be returned by accident.
"""

from pydantic import BaseModel, Field

from app.db.models import Restaurant
from app.policy.food_rules import ALLERGENS
from app.policy.picks import Kind
from app.policy.ranking import Option
from app.policy.restaurant_text import clean_cuisine, clean_hours, clean_name
from app.policy.safety import Reason

LOW_RATING_BELOW = 3.5


class RestaurantInfo(BaseModel):
    restaurant_id: str
    name: str
    summary: str  # our own line, used instead of the restaurant's description
    city: str
    cuisine: str
    rating: float
    low_rating: bool
    is_open: bool
    open_hours: str | None  # only for showing; is_open decides


class DishInfo(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: str
    spice_level: int  # 0 to 5
    allergens: list[str]
    rating: float
    eta_minutes: int  # in another city: measured from the middle of that city


class DishWithRestaurant(DishInfo):
    restaurant: RestaurantInfo
    labels: list[str]  # "best rated", "cheapest", "fastest": only for versions of one dish


class ReasonInfo(BaseModel):
    code: str
    message: str
    fact: str = ""  # such as "has peanut", to be written after the dish's name


class BlockedDish(DishInfo):
    reasons: list[ReasonInfo]


class RestaurantMatch(BaseModel):
    restaurant: RestaurantInfo
    dishes: list[DishInfo]  # the best few
    match_count: int  # how many dishes match here in total


class RestaurantNotFound(BaseModel):
    asked: str
    did_you_mean: list[RestaurantInfo]
    in_other_city: str | None  # set when this exact name exists in another city


class NoMatch(BaseModel):
    removed_by: list[str]  # what left nothing over, such as "max_price" or "food_rules"
    message: str
    reasons: list[ReasonInfo]  # why the food rules blocked it; empty for other causes
    blocked_dish: str | None = None  # the dish that the reasons are about, when it is one dish
    alternatives: list[DishWithRestaurant]  # the same or similar food that can be ordered
    available_cuisines: list[str]  # only when there are no alternatives
    next_step: str  # what the assistant should do now


class SearchAnswer(BaseModel):
    # Only for a person's assistant, such as Claude, and only when a shown dish is above the budget.
    budget_note: str | None = Field(default=None, exclude_if=lambda note: note is None)
    city: str
    in_your_city: bool
    city_note: str | None  # set when this is not the person's own city
    allergy_note: str | None
    picks: list[DishWithRestaurant]  # 0 to 3, the best first
    picks_are: Kind  # different dishes, or one dish at several restaurants, or its versions
    more: int  # how many more restaurants or versions have that one dish
    picks_note: str | None  # to be said with the picks
    restaurants: list[RestaurantMatch]
    restaurant_count: int  # how many restaurants match; only the first few are listed
    dish_count: int = 0  # how many dishes match in all these restaurants, each size counted
    list_is_shortened: bool = False  # restaurants doesn't hold all of those dishes
    named_restaurant: RestaurantInfo | None
    restaurant_not_found: RestaurantNotFound | None
    no_match: NoMatch | None


class MenuAnswer(BaseModel):
    restaurant: RestaurantInfo
    in_your_city: bool
    city_note: str | None  # set when this is not the person's own city
    allergy_note: str | None
    picks: list[DishWithRestaurant]  # only filled when a filter was given
    dishes: list[DishInfo]
    blocked_dishes: list[BlockedDish]


class CartLine(DishInfo):
    quantity: int
    line_total: int
    reasons: list[ReasonInfo]  # why it can't be ordered now; empty when it can


class CartAnswer(BaseModel):
    version: int  # goes up on every change
    restaurant: RestaurantInfo | None  # None: the cart is empty
    items: list[CartLine]
    item_count: int
    total: int  # whole rupees, from the prices in the database
    can_order: bool  # not empty, and nothing in it is blocked
    city_note: str | None  # set when the restaurant is not in the person's own city
    allergy_note: str | None
    avoid_allergens: list[str]  # said in the chat, on top of the profile


class CartAfterRemoval(CartAnswer):
    """The answer after a chat allergy was removed on the cart page."""

    still_in_food_rules: bool  # the profile has it too, so it still blocks dishes


class ListedRestaurant(RestaurantInfo):
    # Its best rated dish that fits the food rules, only to choose a picture. None: no such dish
    picture_dish: str | None
    pictures: list[str]  # up to three such dishes, each name once and without its size


class RestaurantList(BaseModel):
    city: str
    restaurants: list[ListedRestaurant]


def show_restaurant(restaurant: Restaurant) -> RestaurantInfo:
    cuisine = clean_cuisine(restaurant.cuisine)
    return RestaurantInfo(
        restaurant_id=restaurant.id,
        name=clean_name(restaurant.name),
        summary=f"{cuisine} restaurant in {restaurant.city}, rated {restaurant.rating}",
        city=restaurant.city,
        cuisine=cuisine,
        rating=restaurant.rating,
        low_rating=restaurant.rating < LOW_RATING_BELOW,
        is_open=restaurant.is_open,
        open_hours=clean_hours(restaurant.open_hours),
    )


def dish_values(option: Option) -> dict:
    dish = option.dish
    return {
        "dish_id": dish.id,
        "name": clean_name(dish.name),
        "price": dish.price,
        "veg_type": dish.veg_type,
        "spice_level": dish.spice_level,
        "allergens": [name for name in dish.allergens if name in ALLERGENS],
        "rating": dish.rating,
        "eta_minutes": round(option.eta_minutes),
    }


def show_dish(option: Option) -> DishInfo:
    return DishInfo(**dish_values(option))


def show_dish_with_restaurant(
    option: Option, labels: list[str] | None = None
) -> DishWithRestaurant:
    return DishWithRestaurant(
        **dish_values(option),
        restaurant=show_restaurant(option.restaurant),
        labels=labels or [],
    )


def show_blocked_dish(option: Option, reasons: list[Reason]) -> BlockedDish:
    return BlockedDish(
        **dish_values(option),
        reasons=show_reasons(reasons),
    )


def show_cart_line(option: Option, quantity: int, reasons: list[Reason]) -> CartLine:
    return CartLine(
        **dish_values(option),
        quantity=quantity,
        line_total=option.dish.price * quantity,
        reasons=show_reasons(reasons),
    )


def show_reasons(reasons: list[Reason]) -> list[ReasonInfo]:
    return [
        ReasonInfo(code=reason.code, message=reason.message, fact=reason.fact) for reason in reasons
    ]
