"""Chooses which of the matching dishes to offer first: at most three.

Search finds and ranks everything that fits. This file only decides which of those are the picks.
It never adds a dish that search didn't find, and it changes nothing in the full results.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.policy.ranking import Option, pick_dishes, rank
from app.policy.restaurant_text import clean_name
from app.policy.safety import base_name
from app.policy.wishes import LIMITS, Wishes, split_words

MOST_PICKS = 3
MILD = 2  # "mild" is spice 0 to 2

# What the picks are: different dishes, one dish at several restaurants, or versions of one dish
# at one restaurant.
Kind = Literal["dishes", "restaurants", "versions"]

DESSERTS = "Desserts"  # the cuisine. No other restaurant sells a dessert
ONLY_DESSERTS = "Only desserts match."
# Under quick picks: which of them are not within 5 minutes of the fastest dish.
TAKES_LONGER = ("This one takes longer: ", "These take longer: ")
ALL_SEEN = "You have seen every restaurant that has it. These are other sizes."


@dataclass(frozen=True)
class Picks:
    options: list[Option]
    kind: Kind = "dishes"
    more: int = 0  # how many more restaurants or versions there are
    note: str | None = None
    labels: dict[str, list[str]] = field(default_factory=dict)  # dish id to "cheapest" and so on
    added: list[Option] = field(default_factory=list)  # the picks that are not among the fastest


def choose_picks(
    fitting: list[Option],
    wishes: Wishes,
    in_one_restaurant: bool,
    seen: list[Option] = (),
    by_cuisine: bool = False,
) -> Picks:
    """`fitting` are the dishes that fit every wish. `seen` are those the person saw already."""
    if named := options_of_named_dish(fitting, wishes):
        if in_one_restaurant:
            return pick_versions(named, wishes)
        return pick_restaurants(named, wishes, seen)

    note = None
    if is_only_mild(wishes, in_one_restaurant):
        others = [option for option in fitting if option.restaurant.cuisine != DESSERTS]
        note = ONLY_DESSERTS if fitting and not others else None
        fitting = others or fitting
    ranked = rank(fitting, wishes.prefer)
    if by_cuisine:
        ranked = first_of_each(ranked, lambda option: option.restaurant.cuisine)
    picks = pick_dishes(ranked, MOST_PICKS)
    if wishes.prefer != "quick" or wishes.query:
        return Picks(picks, note=note)
    added = next_fastest(fitting, picks, by_cuisine)
    note = " ".join(part for part in (note, longer_note(added)) if part) or None
    return Picks([*picks, *added], note=note, added=added)


def next_fastest(fitting: list[Option], picks: list[Option], by_cuisine: bool) -> list[Option]:
    """ "Quick" can leave only one or two dishes. Then the next fastest ones come behind them, until
    there are three different dishes. All of `fitting` keeps every limit and food rule, so nothing
    is given up for it: when fewer fit, there are fewer."""
    added = []
    for option in sorted(rank(fitting), key=lambda one: one.eta_minutes):  # equal times: by rank
        shown = [*picks, *added]
        if len(shown) >= MOST_PICKS:
            break
        is_new = base_name(option.dish.name) not in {base_name(one.dish.name) for one in shown}
        if by_cuisine:
            is_new &= option.restaurant.cuisine not in {one.restaurant.cuisine for one in shown}
        if is_new:
            added.append(option)
    return added


def longer_note(added: list[Option]) -> str | None:
    if not added:
        return None
    names = " and ".join(clean_name(option.dish.name) for option in added)
    return f"{TAKES_LONGER[len(added) > 1]}{names}."


def first_of_each(ranked: list[Option], key) -> list[Option]:
    """The best option for each restaurant, or for each cuisine."""
    best = {}
    for option in ranked:
        best.setdefault(key(option), option)
    return list(best.values())


def is_only_mild(wishes: Wishes, in_one_restaurant: bool) -> bool:
    """ "Something mild" doesn't mean a dessert. With a dish, a cuisine or a restaurant the
    person said what they want, so nothing is left out."""
    names_food = wishes.query or wishes.cuisine or in_one_restaurant
    return wishes.spice_max is not None and wishes.spice_max <= MILD and not names_food


# One dish by its name


def options_of_named_dish(fitting: list[Option], wishes: Wishes) -> list[Option]:
    """All sizes of the one dish that the person named. Empty when they named no single dish:
    "rice" fits several dishes. "Masala dosa" is one, though "Mysore Masala Dosa" has its words.
    """
    asked = split_words(wishes.query or "")
    if not asked:
        return []
    exact = [option for option in fitting if split_words(base_name(option.dish.name)) <= asked]
    named = exact or fitting
    return named if len({base_name(option.dish.name) for option in named}) == 1 else []


def pick_restaurants(named: list[Option], wishes: Wishes, seen: list[Option]) -> Picks:
    """The best version from up to three restaurants. "Show more" gives the next three."""
    seen_places = {option.restaurant.id for option in seen}
    unseen = [option for option in named if option.restaurant.id not in seen_places]
    ranked = rank(unseen or named, wishes.prefer)
    picks = first_of_each(ranked, lambda option: option.restaurant.id)[:MOST_PICKS]
    if not unseen:
        return Picks(picks, "restaurants", note=ALL_SEEN)
    more = len({option.restaurant.id for option in unseen}) - len(picks)
    return Picks(picks, "restaurants", more, more_note(more, "restaurant"))


def more_note(more: int, thing: str) -> str | None:
    if not more:
        return None
    if thing == "restaurant":
        return "1 more restaurant has it." if more == 1 else f"{more} more restaurants have it."
    if more == 1:
        return "1 more version is on the menu."
    return f"{more} more versions are on the menu."


def pick_versions(named: list[Option], wishes: Wishes) -> Picks:
    """One restaurant can have a dish many times. Without a clue the person has to choose:
    we show the best rated, the cheapest and the fastest. "Under 300" is a clue: it decides."""
    ranked = rank(named, wishes.prefer)
    if len(named) == 1 or has_clue(wishes):
        return Picks(ranked[:1])
    if wishes.exclude_dish_ids:  # the labelled ones were shown already
        picks, labels = ranked[:MOST_PICKS], {}
    else:
        labels = label_versions(named)
        picks = ranked
        if len(named) > MOST_PICKS:
            by_id = {option.dish.id: option for option in named}
            picks = [by_id[dish_id] for dish_id in labels]
    more = len(named) - len(picks)
    return Picks(picks, "versions", more, more_note(more, "version"), labels)


def has_clue(wishes: Wishes) -> bool:
    limits = ("spice_min", "spice_max", *(name for name in LIMITS if name != "spice"))
    return bool(wishes.prefer) or any(getattr(wishes, name) is not None for name in limits)


def label_versions(named: list[Option]) -> dict[str, list[str]]:
    """A version that wins twice gets both labels. On a tie the better rated one wins."""
    ranked = rank(named)
    winners = {
        "best rated": ranked[0],
        "cheapest": rank(named, "cheapest")[0],
        "fastest": min(ranked, key=lambda option: option.eta_minutes),
    }
    labels: dict[str, list[str]] = {}
    for label, option in winners.items():
        labels.setdefault(option.dish.id, []).append(label)
    return labels
