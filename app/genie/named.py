"""Genie adds a dish at once only when the message names it, or picks it from the list.

The AI says which dish it wants to add. Here our code compares that with the person's own words.
When they don't fit, nothing goes into the cart: the person sees the dishes and chooses.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.genie.find import LIMITS, Find
from app.genie.list_pick import note_numbers, on_screen
from app.genie.turn import Turn
from app.genie.versions import let_them_choose, versions_left
from app.genie.waiter import heading, list_again, run_choice
from app.policy.chat_words import (
    means_not_sweet,
    mentions_sweet,
    names_swap,
    price_said,
    wants_one_more,
)
from app.policy.dish_names import (
    MenuNames,
    dishes_meant,
    is_inside,
    is_named,
    is_only_refused,
    names_place,
    other_place,
    read,
    whole_names_in,
    words_of,
)
from app.policy.hinglish_rules import minutes_said
from app.policy.how_many import Count, counts_for
from app.policy.safety import base_name
from app.services.chat_state import Choice, Swap
from app.services.profiles import require_profile
from app.services.search import (
    dessert_names,
    dish_and_place,
    find_place,
    is_sold,
    menu_names,
    names_at,
)

NOT_NAMED = (
    "Their message names no such dish, and only they can choose one. Call search_restaurants with "
    "add_it_now false."
)
UNCLEAR = "They have to choose a dish first. Show no order now."


def says_not_sweet(db: Session, text: str) -> bool:
    """Not in "not sweet, but gulab jamun is fine": a dessert that they name is what they want."""
    if not means_not_sweet(text):
        return False
    menu = menu_names(db)
    return not any(is_named(text, name, menu) for name in dessert_names(db))


def drop_refused_food(db: Session, turn: Turn, arguments: dict) -> None:
    """ "No paneer, show me something else". Paneer is no wish then: not when the AI sends it as
    the dish, and not from their last search either. The same for a dessert after "not sweet"."""
    before = turn.memory.last_search or {}
    turn.not_sweet = says_not_sweet(db, turn.text)
    if not arguments.get("query") and not before.get("query"):
        return
    menu = menu_names(db)

    def is_refused(search: dict) -> bool:
        food = search.get("query")
        if not isinstance(food, str) or not food:
            return False
        if turn.not_sweet and (mentions_sweet(food) or is_dessert(food)):
            return True
        return is_only_refused(turn.text, food, menu)

    def is_dessert(food: str) -> bool:
        return any(is_named(food, name, menu) for name in dessert_names(db))

    if is_refused(arguments):
        arguments.pop("query")
    if is_refused(before) and not names_swap(turn.text):  # "swap the paneer" is about the cart
        turn.memory.last_search = {name: before[name] for name in before if name != "query"}


def numbers_said(db: Session, turn: Turn, dish_id: str | None) -> list[Count]:
    """How many of this dish they said. Empty: no number, whatever the AI sends."""
    note_numbers(db, turn)
    found = dish_and_place(db, dish_id) if isinstance(dish_id, str) else None
    return counts_for(turn.counts, found[0]) if found else []


@dataclass
class Refused:
    """Why the dish is not added. `find`: the dishes they choose from now."""

    reason: str
    find: Find | None = None


def why_not_add(db: Session, turn: Turn, arguments: dict) -> Refused | None:
    """None: they named this dish, or picked it. It can also put the dish they picked in the place
    of another one from the list, when the AI took the wrong number."""
    dish_id = arguments.get("dish_id")
    if arguments.get("quantity") == 0 or answers_about_clearing(turn, dish_id):
        return None
    found = dish_and_place(db, dish_id) if isinstance(dish_id, str) else None
    if found is None:
        return None  # the tool explains it to the AI

    menu, shown = menu_names(db), on_screen(turn)
    meant = dishes_meant(turn.text, shown, menu)
    if dish_id in meant.clear or is_from_the_list(turn, dish_id):
        return None
    if len(meant.clear) == 1 and not meant.open and dish_id in turn.offered:
        [arguments["dish_id"]] = meant.clear
        return None
    if from_list := same_on_the_list(turn, found[0], menu):
        arguments["dish_id"] = from_list
        return None
    for find in turn.finds:  # they see it already, with the question
        if find.for_choosing and find.answer and dish_id in picks_of(find):
            return Refused(UNCLEAR, find)

    asks_which = bool(meant.open and read(turn.text, menu).mentions)
    is_swap = bool(arguments.get("replaces_dish_id"))
    is_elsewhere = other_place(turn.text, found[2], menu) is not None
    if not is_elsewhere and is_about_the_cart(turn, arguments):
        return None
    if not asks_which and is_named_dish(db, turn.text, menu, *found, is_swap):
        return ask_which_version(db, turn, menu, arguments, *found)

    if not is_swap and (find := find_that_one(db, turn, menu, *found)):
        return Refused(UNCLEAR, find)

    for find in turn.finds:
        if find.answer and dish_id in picks_of(find):
            return Refused(UNCLEAR, find)
    if meant.open:
        profile = require_profile(db, turn.user_id)
        ids = [dish.dish_id for dish in shown if dish.dish_id in meant.open]
        if find := list_again(db, profile, turn.memory, turn.cart, ids):
            return Refused(UNCLEAR, find)
    return Refused(NOT_NAMED)


def is_from_the_list(turn: Turn, dish_id: str) -> bool:
    return turn.named is not None and not turn.named.is_open and dish_id in turn.named.ids


def same_on_the_list(turn: Turn, name: str, menu: MenuNames) -> str | None:
    """They named a dish of the list, also with a short name, and the AI took another one that has
    the same words, from another restaurant."""
    words = [one.words for one in read(turn.text, menu).mentions if one.words <= {*words_of(name)}]
    same = [
        dish.dish_id
        for dish in turn.shown
        if is_from_the_list(turn, dish.dish_id)
        and any(one <= {*words_of(dish.name)} for one in words)
    ]
    return same[0] if len(same) == 1 else None


def picks_of(find: Find) -> list[str]:
    return [pick["dish_id"] for pick in find.answer["picks"]]


def ask_which_version(
    db: Session, turn: Turn, menu: MenuNames, arguments: dict, name: str, _: str, place: str
) -> Refused | None:
    """None: only one version fits what they said, and that one is added."""
    profile = require_profile(db, turn.user_id)
    # "Under 300" from an earlier message still counts, as in every search of this chat.
    before = turn.memory.last_search or {}
    kept = {limit: before[limit] for limit in LIMITS if limit in before and limit != "prefer"}
    said = limits_in(turn.text)
    for limits in (kept | said, said, {}):  # when no version keeps a limit, they see the others
        search = {"restaurant_name": place} | limits
        options = versions_left(db, profile, menu, turn.text, name, search)
        if options:
            break
    if len(options) > 1:
        find = let_them_choose(profile, name, options, search)
        keep_swap(turn, find, arguments.get("replaces_dish_id"))
        return Refused(UNCLEAR, find)
    if options:
        arguments["dish_id"] = options[0].dish.id
    return None  # none left: the tool says why it can't be ordered


def keep_swap(turn: Turn, find: Find, old_id: str | None) -> None:
    """The versions are offered in the place of a dish in the cart."""
    if old := next((item for item in turn.cart.items if item.dish_id == old_id), None):
        find.old, find.swap = old, Swap(dish_id=old.dish_id, search=find.search)


def limits_in(text: str) -> dict:
    limits = {"max_price": price_said(text), "max_eta_minutes": minutes_said(text)}
    return {name: value for name, value in limits.items() if value}


def find_that_one(
    db: Session, turn: Turn, menu: MenuNames, name: str, _: str, place: str
) -> Find | None:
    """They said "masala dosa", and the AI took a Mysore Masala Dosa, or one from another restaurant
    than they said. We look for theirs, and show the closest one when there is none."""
    there = other_place(turn.text, place, menu)
    named = [one for one in whole_names_in(turn.text, menu) if is_inside(one, name)]
    if there and is_named(turn.text, name, menu):
        named.append(base_name(name))
    if not named:
        return None
    search = {"query": named[0]} | limits_in(turn.text)
    if there or names_place(turn.text, place, menu):
        search["restaurant_name"] = there or place
    choice = Choice(label=named[0], search=search)
    profile = require_profile(db, turn.user_id)
    return run_choice(db, profile, turn.memory, turn.budget, choice)[0]


def show_all_versions(db: Session, turn: Turn, find: Find) -> None:
    """With a limit, the search gives only the best version. When more of them fit, they see all."""
    picks, place = find.answer["picks"], find.answer["named_restaurant"]
    if len(picks) != 1 or not place or "query" not in find.search or find.excluded:
        return
    profile, search = require_profile(db, turn.user_id), find.search
    menu, name = menu_names(db), picks[0]["name"]
    options = versions_left(
        db, profile, menu, turn.text, name, {**search, "restaurant_name": place["name"]}
    )
    if len(options) > 1:
        city_note = find.answer["city_note"]
        find.answer = let_them_choose(profile, name, options, search).answer
        find.answer["city_note"] = city_note


def say_not_there(db: Session, turn: Turn, find: Find) -> None:
    """The dishes are from other restaurants, because the one they named doesn't sell it."""
    menu, picks = menu_names(db), find.answer["picks"]
    named = whole_names_in(turn.text, menu)
    there = {other_place(turn.text, one["restaurant"]["name"], menu) for one in picks}
    if find.words or len(named) != 1 or len(there) != 1 or there == {None}:
        return
    [place] = there
    place_id = find_place(db, place)
    if place_id and not is_sold(db, named[0], place_id, ""):
        find.words = f"There is no {named[0]} at {place}. {heading(find)}"


def names_a_pick(db: Session, turn: Turn, find: Find) -> bool:
    """After a search: did they name one of the dishes found? If not, they choose, whatever the AI
    says about `add_it_now`."""
    picks, menu = picks_of(find), menu_names(db)
    if dishes_meant(turn.text, on_screen(turn), menu).clear.intersection(picks):
        return True
    if any(answers_about_clearing(turn, dish_id) for dish_id in picks):
        return True
    is_swap = find.old is not None
    return any(
        is_named_dish(db, turn.text, menu, *dish_and_place(db, dish_id), is_swap)
        for dish_id in picks
    )


def is_named_dish(
    db: Session, text: str, menu: MenuNames, name: str, place_id: str, place: str, is_swap: bool
) -> bool:
    """ "The dosa from Chaat Hub 1" is one dish when that restaurant has only one dosa. A swap stays
    in the same restaurant. A dish from another restaurant than they said is not theirs."""
    if not is_swap and other_place(text, place, menu):
        return False
    here = names_at(db, place_id) if is_swap or names_place(text, place, menu) else ()
    return is_named(text, name, menu, here)


def answers_about_clearing(turn: Turn, dish_id: str | None) -> bool:
    """We asked if another restaurant's food can go for exactly this dish, and "yes" is enough."""
    return turn.may_clear and dish_id in turn.clear_for


def is_about_the_cart(turn: Turn, arguments: dict) -> bool:
    """ "One more", "make the dosa two": they have chosen this dish already."""
    dish_id = arguments["dish_id"]
    if dish_id not in [item.dish_id for item in turn.cart.items]:
        return False
    was_just_added = turn.last_changed == dish_id
    return (
        dish_id not in turn.offered
        or was_just_added
        or arguments.get("mode") == "set"
        or wants_one_more(turn.text)
    )
