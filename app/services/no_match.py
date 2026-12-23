"""When a search finds nothing: says what removed everything, and finds the nearest dishes."""

from collections.abc import Callable
from dataclasses import dataclass

from app.policy.ranking import Option, pick_dishes, rank
from app.policy.safety import Eater, Reason, Status, safe_alternatives
from app.policy.wishes import FILTERS, Wishes, give_up_wishes, matching, without_refused

# The food itself is given up first, so that a price or time limit is kept if possible.
FOOD_FIRST = [(), ("query",), ("query", "tags"), ("query", "tags", "cuisine"), tuple(FILTERS)]

WISH_IN_WORDS: dict[str, Callable[[Wishes], str]] = {
    "min_rating": lambda wishes: f"a restaurant rating of {wishes.min_rating:g} or above",
    "max_eta_minutes": lambda wishes: f"delivery within {wishes.max_eta_minutes} minutes",
    "max_price": lambda wishes: f"a price of ₹{wishes.max_price} or less",
    "spice": lambda wishes: "the spice level",
    "tags": lambda wishes: "the kind of dish",
    "cuisine": lambda wishes: "the cuisine",
    "query": lambda wishes: "the dish name",
}

OTHER_CAUSES = {
    "restaurant_name": "We can't find a restaurant with this name in this city.",
    "restaurant_closed": "What you asked for is from a restaurant that is closed right now.",
    "dish_unavailable": "What you asked for is not available right now.",
    "food_rules": "What you asked for doesn't fit your food rules.",
    "exclude_dish_ids": "There are no other dishes that match.",
}


@dataclass(frozen=True)
class Explanation:
    removed_by: list[str]
    message: str
    reasons: list[Reason]
    nearest: list[Option]


def can_order(option: Option) -> bool:
    """Safe, open and available. Everything we offer must pass this."""
    is_safe = option.verdict.status == Status.SAFE
    return is_safe and option.restaurant.is_open and option.dish.available


def explain_no_match(
    in_city: list[Option], in_scope: list[Option], wishes: Wishes, eater: Eater, name_found: bool
) -> Explanation:
    """`in_scope` is the named restaurant's menu, or the whole city when no name was given."""
    orderable = [option for option in without_refused(in_city, wishes) if can_order(option)]
    scope_ids = {option.dish.id for option in in_scope}
    orderable_in_scope = [option for option in orderable if option.dish.id in scope_ids]

    if not name_found:
        return other_cause("restaurant_name", nearest_dishes([orderable], wishes))

    wanted = matching(in_scope, wishes)
    if not wanted and orderable_in_scope:
        return too_many_wishes(orderable_in_scope, wishes)

    # Something matches, but it can't be ordered. Or the named restaurant offers nothing at all.
    blocked = wanted or in_scope
    pools = [orderable_in_scope, orderable]  # the same restaurant first
    cause = why_not_orderable(blocked)
    if cause != "food_rules":
        return other_cause(cause, nearest_dishes(pools, wishes))
    closest = rank(blocked)[0]
    nearest = nearest_dishes(pools, wishes, instead_of=closest, eater=eater)
    return other_cause(cause, nearest, closest.verdict.reasons)


def why_not_orderable(blocked: list[Option]) -> str:
    if any(can_order(option) for option in blocked):
        return "exclude_dish_ids"  # only "not these" stands in the way
    safe = [option for option in blocked if option.verdict.status == Status.SAFE]
    if not safe:
        return "food_rules"
    if not any(option.restaurant.is_open for option in safe):
        return "restaurant_closed"
    return "dish_unavailable"


def other_cause(cause: str, nearest: list[Option], reasons: list[Reason] = ()) -> Explanation:
    return Explanation([cause], OTHER_CAUSES[cause], list(reasons), nearest)


def too_many_wishes(options: list[Option], wishes: Wishes) -> Explanation:
    removed_by, nearest = give_up_wishes(options, wishes)
    in_words = " and ".join(WISH_IN_WORDS[name](wishes) for name in removed_by)
    message = f"Nothing matches {in_words}."
    if removed_by == ["min_rating"]:
        message += f" The highest rating we found is {nearest[0].restaurant.rating:g}."
    return Explanation(removed_by, message, [], pick_dishes(nearest))


def nearest_dishes(
    pools: list[list[Option]],
    wishes: Wishes,
    instead_of: Option | None = None,
    eater: Eater | None = None,
) -> list[Option]:
    """Up to three dishes that can be ordered and keep as many wishes as possible.

    `instead_of` is a dish that the food rules blocked. Then the most similar ones come first.
    """
    for without in FOOD_FIRST:
        for pool in pools:
            found = matching(pool, wishes, without)
            if instead_of:
                by_id = {option.dish.id: option for option in found}
                dishes = safe_alternatives(
                    [eater], [], instead_of.dish, [option.dish for option in found]
                )
                nearest = [by_id[dish.id] for dish in dishes]
            else:
                nearest = pick_dishes(rank(found, wishes.prefer))
            if nearest:
                return nearest
    return []
