"""The dishes on the two pages after log in.

Page 1: what this person ordered before. Page 2: up to three dishes picked for them and for this
time of the day. Code chooses them, and no AI is asked. Every dish was checked like in a search.
"""

from datetime import datetime

from pydantic import BaseModel

from app.policy.day_parts import part_of_day
from app.policy.home_picks import choose_for_home, name_without_size, reason_for_picks
from app.policy.ranking import Option
from app.services.answers import DishWithRestaurant, show_dish_with_restaurant
from app.services.no_match import can_order
from app.services.past_orders import OrderedLine, ordered_dishes, orders_of_each_cuisine
from app.services.search import allergy_note

MOST_OF_EACH = 2  # usuals, and dishes ordered once
HABIT_FROM = 2  # so many orders in this part of the day count more than the clock
PICKS_TITLE = "You might like"


class OrderedBefore(BaseModel):
    usuals: list[DishWithRestaurant]  # delivered two or more times
    order_again: list[DishWithRestaurant]  # delivered once
    has_more: bool  # there are ordered dishes that are in neither list


class HomePicks(BaseModel):
    title: str
    reason: str | None  # None: there is no dish
    note: str | None  # what we can truly say about the allergens
    dishes: list[DishWithRestaurant]  # 0 to 3


def ordered_before(lines: list[OrderedLine], options: list[Option], city: str) -> OrderedBefore:
    """A dish that can't be ordered now is left out, and the next one takes its place."""
    ordered = [dish for dish in ordered_dishes(lines) if dish.city == city]
    can_have = {option.dish.id: option for option in options if can_order(option)}
    usuals, once = [], []
    for dish in ordered:
        if option := can_have.get(dish.last_dish_id):
            (usuals if dish.times >= 2 else once).append(show_dish_with_restaurant(option))
    usuals, once = usuals[:MOST_OF_EACH], once[:MOST_OF_EACH]
    return OrderedBefore(
        usuals=usuals, order_again=once, has_more=len(ordered) > len(usuals) + len(once)
    )


def pick_for_home(lines: list[OrderedLine], options: list[Option], now: datetime) -> HomePicks:
    """`options` holds only what this person can order now, within their budget."""
    part = part_of_day(now)
    delivered = [line for line in lines if line.is_delivered]
    same_time = [line for line in delivered if part_of_day(line.placed_at) == part]
    has_habit = len({line.order_id for line in same_time}) >= HABIT_FROM
    course = {line.cuisine for line in same_time} if has_habit else part.cuisines

    times_ordered = orders_of_each_cuisine(delivered)
    # Also what is on its way or was cancelled: it is nothing new for them.
    ordered_names = {name_without_size(line.name) for line in lines}
    picks = choose_for_home(options, course, times_ordered, ordered_names)
    if not picks:
        return HomePicks(title=PICKS_TITLE, reason=None, note=None, dishes=[])
    order_count = len({line.order_id for line in delivered})
    return HomePicks(
        title=PICKS_TITLE,
        reason=reason_for_picks(part.words, picks, times_ordered, order_count),
        note=allergy_note(picks),
        dishes=[show_dish_with_restaurant(option) for option in picks],
    )
