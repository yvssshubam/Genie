"""When a search finds nothing: says why, and what may be offered instead.

Only the same food or something similar is offered. When there is neither, the answer names
the cuisines that this person can order in the city, and no dish at all.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from app.policy.dish_types import dish_types_in
from app.policy.ranking import Option, pick_dishes, rank
from app.policy.restaurant_text import CUISINES
from app.policy.safety import Reason, Status, base_name
from app.policy.wishes import (
    FOOD,
    LIMITS,
    Wishes,
    give_up_limits,
    matching,
    split_words,
    without_refused,
)

LIMIT_IN_WORDS: dict[str, Callable[[Wishes], str]] = {
    "min_rating": lambda wishes: f"a restaurant rating of {wishes.min_rating:g} or above",
    "max_eta_minutes": lambda wishes: f"delivery within {wishes.max_eta_minutes} minutes",
    "max_price": lambda wishes: f"a price of ₹{wishes.max_price} or less",
    "spice": lambda wishes: "the spice level",
}

# What is different about the nearest dish.
DIFFERENCE: dict[str, Callable[[Option], str]] = {
    "min_rating": lambda one: f"The highest rating we found is {one.restaurant.rating:g}.",
    "max_eta_minutes": lambda one: f"The nearest takes {round(one.eta_minutes)} minutes.",
    "max_price": lambda one: f"The nearest costs ₹{one.dish.price}.",
    "spice": lambda one: f"The nearest has Spice {one.dish.spice_level}.",
}

OTHER_CAUSES = {
    "restaurant_name": "We can't find a restaurant with this name in this city.",
    "restaurant_closed": "What you asked for is from a restaurant that is closed right now.",
    "dish_unavailable": "What you asked for is not available right now.",
    "food_rules": "What you asked for doesn't fit your food rules.",
    "exclude_dish_ids": "There are no other dishes that match.",
}

# What the assistant should do now.
OFFER = (
    "First say clearly why what they asked for can't be ordered, or what is different. Then "
    "offer the dishes in alternatives. Add one only after they choose it."
)
ASK_FOR_A_CUISINE = (
    "Say clearly why what they asked for isn't available. Name the cuisines in "
    "available_cuisines and ask one question: which one would they like? "
    "Don't suggest a dish until they answer."
)
NOTHING_AT_ALL = (
    "Say clearly why, and that nothing here can be ordered with their food rules right now."
)


# For each food wish: all the other filters, so that it can be checked alone.
FILTERS_EXCEPT = {name: [other for other in (*LIMITS, *FOOD) if other != name] for name in FOOD}


@dataclass(frozen=True)
class Explanation:
    removed_by: list[str]
    message: str
    reasons: list[Reason]
    offers: list[Option]
    blocked_dish: str | None = None  # untrusted text: clean it before you show it


def can_order(option: Option) -> bool:
    """Safe, open and available. Everything we offer must pass this."""
    is_safe = option.verdict.status == Status.SAFE
    return is_safe and option.restaurant.is_open and option.dish.available


def available_cuisines(options: list[Option]) -> list[str]:
    """The cuisines with at least one dish that this person can order now."""
    found = {option.restaurant.cuisine for option in options if can_order(option)}
    return [cuisine for cuisine in CUISINES if cuisine in found]


def next_step(has_offers: bool, cuisines: list[str]) -> str:
    if has_offers:
        return OFFER
    return ASK_FOR_A_CUISINE if cuisines else NOTHING_AT_ALL


def explain_no_match(
    in_city: list[Option], in_scope: list[Option], wishes: Wishes, city: str, name_found: bool
) -> Explanation:
    """`in_scope` is the named restaurant's menu, or the whole city when no name was given."""
    orderable = [option for option in without_refused(in_city, wishes) if can_order(option)]
    if not name_found:
        return other_cause("restaurant_name", orderable, wishes)

    same_food = matching(in_scope, wishes, without=LIMITS)
    if not same_food:
        return food_not_there(in_city, orderable, wishes, city)

    same_food_ids = {option.dish.id for option in same_food}
    can_have = [option for option in orderable if option.dish.id in same_food_ids]
    only_refused = any(can_order(option) for option in matching(in_scope, wishes))
    if can_have and not only_refused:
        return too_many_limits(can_have, wishes)

    # The food is there, but none of it can be ordered.
    cause = "exclude_dish_ids" if only_refused else why_not_orderable(same_food)
    reasons = shared_reasons(same_food) if cause == "food_rules" else []
    explained = other_cause(cause, orderable, wishes, reasons, blocked=same_food)
    return replace(explained, blocked_dish=name_of(same_food, reasons) if reasons else None)


def why_not_orderable(blocked: list[Option]) -> str:
    if any(can_order(option) for option in blocked):
        return "exclude_dish_ids"  # only "not these" stands in the way
    safe = [option for option in blocked if option.verdict.status == Status.SAFE]
    if not safe:
        return "food_rules"
    if not any(option.restaurant.is_open for option in safe):
        return "restaurant_closed"
    return "dish_unavailable"


def shared_reasons(blocked: list[Option]) -> list[Reason]:
    """What rules out every one of these dishes, or else what rules out the best of them."""
    best = rank(blocked)[0].verdict.reasons
    shared = [
        reason for reason in best if all(reason in option.verdict.reasons for option in blocked)
    ]
    return shared or best


def name_of(blocked: list[Option], reasons: list[Reason]) -> str | None:
    """The dish that these reasons are true for. None when they are about several dishes."""
    if not all(reason in option.verdict.reasons for option in blocked for reason in reasons):
        return rank(blocked)[0].dish.name  # shared_reasons() took the best one's
    names = {base_name(option.dish.name) for option in blocked}
    return names.pop() if len(names) == 1 else None


def too_many_limits(options: list[Option], wishes: Wishes) -> Explanation:
    """The food can be ordered, but not with this price, time, spice level or rating."""
    removed_by, nearest = give_up_limits(options, wishes)
    in_words = " and ".join(LIMIT_IN_WORDS[name](wishes) for name in removed_by)
    differences = [
        DIFFERENCE[name](nearest[0]) for name in removed_by if LIMITS[name](nearest[0], wishes)
    ]
    message = " ".join([f"No dish you can order matches {in_words}.", *differences])
    return Explanation(removed_by, message, [], pick_dishes(nearest))


def food_not_there(
    in_city: list[Option], orderable: list[Option], wishes: Wishes, city: str
) -> Explanation:
    """The cuisine or the dish that they asked for is not sold here."""
    missing = [name for name in FOOD if not matching(in_city, wishes, FILTERS_EXCEPT[name])]
    if missing:
        # The dish itself says the most, so it is explained first.
        message = NOT_SOLD[missing[-1]](wishes, city)
    elif matching(in_city, wishes, without=LIMITS):
        missing = [name for name in FOOD if getattr(wishes, name)]
        message = "This restaurant doesn't have what you asked for."
    else:
        missing = ["cuisine"]
        message = f"No dish in {city} is all of what you asked for."
    if "query" not in missing:  # the dish is sold here, only not as this cuisine
        wishes = replace(wishes, cuisine=None) if wishes.query else wishes
    return Explanation(missing, message, [], offers(orderable, wishes))


def food_of(cuisine: str) -> str:
    """ "Chinese food", but "desserts" and "street food"."""
    if cuisine in ("Desserts", "Street Food"):
        return cuisine.lower()
    return f"{cuisine} food"


NOT_SOLD: dict[str, Callable[[Wishes, str], str]] = {
    "cuisine": lambda wishes, city: f"No restaurant in {city} has {food_of(wishes.cuisine)}.",
    "query": lambda wishes, city: f"No restaurant in {city} has a dish with this name.",
}


def other_cause(
    cause: str,
    orderable: list[Option],
    wishes: Wishes,
    reasons: list[Reason] = (),
    blocked: list[Option] = (),
) -> Explanation:
    found = offers(orderable, wishes, blocked)
    return Explanation([cause], OTHER_CAUSES[cause], list(reasons), found)


def offers(orderable: list[Option], wishes: Wishes, blocked: list[Option] = ()) -> list[Option]:
    """Up to three dishes: the same food if there is any, else similar food."""
    same_food = matching(orderable, wishes, without=LIMITS)
    if same_food:
        fitting = rank(matching(same_food, wishes), wishes.prefer)
        return pick_dishes(fitting or give_up_limits(same_food, wishes)[1])
    return similar_dishes(orderable, wishes, blocked)


def similar_dishes(
    orderable: list[Option], wishes: Wishes, blocked: list[Option] = ()
) -> list[Option]:
    """First the same type of dish, then the same cuisine. Their limits still count.

    `blocked` holds the dishes they asked for that can't be ordered.
    """
    asked = wishes.query or ""
    types = dish_types_in(asked)
    if asked:
        types |= {name for option in blocked for name in dish_types_in(option.dish.name)}
    cuisines = {wishes.cuisine, *(option.restaurant.cuisine for option in blocked)}

    def is_same_type(option: Option) -> bool:
        return bool(types & dish_types_in(option.dish.name))

    def shared_words(option: Option) -> int:
        return len(split_words(asked) & split_words(base_name(option.dish.name)))

    fitting = rank(matching(orderable, wishes, without=FOOD), wishes.prefer)
    same_type = [option for option in fitting if is_same_type(option)]
    same_type.sort(key=shared_words, reverse=True)  # keeps the ranking when equally many
    same_cuisine = [option for option in fitting if option.restaurant.cuisine in cuisines]
    return pick_dishes([*same_type, *same_cuisine])
