"""Past orders in the chat: "my usual", "the same as last time" and "what should I eat?".

No AI. The dishes come from the same code as the first page. Each one is checked again: food rules,
allergies of this chat, open, on the menu, this city, and today's price. Nothing is added here.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models import Profile, Restaurant
from app.genie.find import STAYS, TASTE, Find
from app.genie.waiter import add_choices, run_choice, within_budget
from app.genie.words import kind_question, refusal
from app.policy.day_parts import moment_in
from app.policy.past_words import PastOrder, meal_said
from app.policy.picks import MOST_PICKS, Picks
from app.policy.ranking import Option
from app.policy.restaurant_text import clean_name
from app.policy.safety import Status
from app.policy.wish_tags import WISH_FIELDS
from app.policy.wishes import Wishes, matching, read_cuisine
from app.services.chat_state import ChatState, Choice
from app.services.home_dishes import pick_for_home
from app.services.no_match import OTHER_CAUSES, can_order, similar_dishes
from app.services.past_orders import OrderedDish, last_order, ordered_lines
from app.services.search import load_options, make_wishes, show_picks
from app.services.usuals import (
    MOST_USUALS,
    CheckedAgain,
    Kind,
    check_again,
    same_dish_elsewhere,
    usuals_or_last,
)

LOOKED = "Looked at your past orders"
YES_ADD_IT = "Yes, add it"

# The website reads the two with ":", see pageFromChat.js. All have a line in in_hinglish.py.
ONE = {
    "usual": "Your usual is {name} from {place}, ₹{n}.",
    "last_time": "Last time you had {name} from {place}. Today it costs ₹{n}.",
}
MORE_OF_ONE = "Last time you had {name} from {place}. Today one costs ₹{n}."
SEVERAL = {"usual": "These are your usuals:", "last_time": "Last time you had these:"}
GONE = {"usual": "Your usual is {name}.", "last_time": "Last time you had {name}."}
MOVED = "You had {name} in {place}, and you are in {city} now."
OFF_THE_MENU = "{name} is not on the menu any more."
CLOSED_NOW = "{place} is closed right now."
SOLD_OUT_NOW = "{name} from {place} is not available right now."
INSTEAD = "You could have this one instead:"
FROM_ELSEWHERE = "You could have this one instead, from a different restaurant:"
SOME_INSTEAD = "You could have one of these instead:"
WHAT_INSTEAD = "What would you like instead?"
NONE_YET = {
    "usual": "You have no delivered orders yet, so I don't know your usual.",
    "last": "You have no delivered orders yet, so I can't repeat the last one.",
}
MIGHT_LIKE = "You might like these."
MIGHT_LIKE_ONE = "You might like this one."
SENTENCES_HERE = [
    *(*ONE.values(), MORE_OF_ONE, *SEVERAL.values(), *GONE.values(), MOVED, OFF_THE_MENU),
    *(CLOSED_NOW, SOLD_OUT_NOW, INSTEAD, FROM_ELSEWHERE, SOME_INSTEAD, WHAT_INSTEAD),
    *(*NONE_YET.values(), MIGHT_LIKE, MIGHT_LIKE_ONE, LOOKED),
]


# "My usual" and "the same as last time"


def find_past_order(
    db: Session, profile: Profile, memory: ChatState, budget: int | None, wish: PastOrder
) -> Find:
    lines = ordered_lines(db, profile.user_id, datetime.now(UTC))
    if wish == "last":
        kind, ordered = "last_time", last_order(lines)
    else:
        kind, ordered = usuals_or_last(lines)
    # "Only veg today" counts in the whole chat. Their other wishes were for another dish.
    before = memory.last_search or {}
    search = {"veg_only": True} if before.get("veg_only") else {}
    if not ordered:
        return ask_first(db, profile, memory, budget, search, NONE_YET[wish])

    options = in_their_city(db, profile, search)
    checked = check_again(ordered, options, MOST_USUALS if kind == "usual" else MOST_PICKS)
    if checked.gone:
        return offer_instead(db, profile, memory, budget, search, kind, checked, options)
    return Find(
        search,
        words=what_they_had(kind, checked),
        from_orders=True,
        answer=as_answer(profile, [option for _, option in checked.there]),
        choices=yes_button(checked),
    )


def in_their_city(db: Session, profile: Profile, search: dict) -> list[Option]:
    """Every dish there, also what they can't order: so we know why."""
    at_home = Restaurant.city == profile.city
    return load_options(db, profile, at_home, veg_only=bool(search.get("veg_only")))


def as_answer(profile: Profile, options: list[Option]) -> dict:
    """In the form of a search answer, so that the same code writes the dishes."""
    options = options[:MOST_PICKS]
    # Named, or a low rating would be called "only one place has this".
    place = options[0].restaurant if len({one.restaurant.id for one in options}) == 1 else None
    return show_picks(profile, Picks(options), place).model_dump(mode="json")


def what_they_had(kind: Kind, checked: CheckedAgain) -> str:
    if len(checked.there) > 1:
        return SEVERAL[kind]
    [(ordered, option)] = checked.there
    name, place = clean_name(option.dish.name), clean_name(option.restaurant.name)
    words = ONE[kind]
    if kind == "last_time" and ordered.quantity > 1:
        words, name = MORE_OF_ONE, f"{ordered.quantity} {name}"
    return words.format(name=name, place=place, n=option.dish.price)


def yes_button(checked: CheckedAgain) -> list[Choice]:
    """Only for one dish. With more of them, they say or tap which one."""
    if len(checked.there) != 1:
        return []
    [(ordered, option)] = checked.there
    quantity = ordered.quantity if ordered.times == 1 else 1  # as many as last time
    return [add_button(option, quantity)]


def add_button(option: Option, quantity: int = 1) -> Choice:
    return Choice(label=YES_ADD_IT, how="add", dish_id=option.dish.id, quantity=quantity)


# When one of them can't be ordered any more


def offer_instead(
    db: Session,
    profile: Profile,
    memory: ChatState,
    budget: int | None,
    search: dict,
    kind: Kind,
    checked: CheckedAgain,
    options: list[Option],
) -> Find:
    """Why it is gone comes first. Then the same dish from somewhere else, or a similar one."""
    why = [why_gone(profile, ordered, option) for ordered, option in checked.gone]
    first = checked.gone[0][0]
    has_moved = first.city != profile.city  # "You had it in Bengaluru" says "last time" already
    if len(why) == 1 and not checked.there and (kind == "usual" or not has_moved):
        why.insert(0, GONE[kind].format(name=clean_name(first.name)))
    same = [same_dish_elsewhere(options, ordered.name) for ordered, _ in checked.gone]
    offered = [option for _, option in checked.there] + [option for option in same if option]
    if not offered:
        offered = similar(checked.gone[0], options, budget)
    offered = list({option.dish.id: option for option in offered}.values())
    if not offered:
        return ask_first(db, profile, memory, budget, search, " ".join(why), WHAT_INSTEAD)

    heading, choices = SOME_INSTEAD, []
    if len(offered) == 1:
        old = checked.gone[0][1]
        is_elsewhere = old is None or old.restaurant.id != offered[0].restaurant.id
        heading = FROM_ELSEWHERE if same[0] and is_elsewhere else INSTEAD
        choices = [add_button(offered[0])]
    return Find(
        search,
        words=" ".join([*dict.fromkeys(why), heading]),
        from_orders=True,
        answer=as_answer(profile, offered),
        choices=choices,
    )


def why_gone(profile: Profile, ordered: OrderedDish, option: Option | None) -> str:
    name = clean_name(ordered.name)
    if ordered.city != profile.city:
        return MOVED.format(name=name, place=ordered.city, city=profile.city)
    if option is None:
        return OFF_THE_MENU.format(name=name)
    if option.verdict.status != Status.SAFE:
        reasons = [{"fact": reason.fact} for reason in option.verdict.reasons]
        return refusal(name, reasons) or OTHER_CAUSES["food_rules"]
    place = clean_name(option.restaurant.name)
    if not option.restaurant.is_open:
        return CLOSED_NOW.format(place=place)
    return SOLD_OUT_NOW.format(name=name, place=place)


def similar(
    gone: tuple[OrderedDish, Option | None], options: list[Option], budget: int | None
) -> list[Option]:
    ordered, old = gone
    wishes = Wishes(query=ordered.name, cuisine=ordered.cuisine, max_price=budget)
    return similar_dishes([one for one in options if can_order(one)], wishes, [old] if old else [])


# "What should I eat?"


def find_for_them(
    db: Session, profile: Profile, memory: ChatState, budget: int | None, text: str
) -> tuple[Find, bool]:
    """The same dishes and the same reason as "You might like" on the website. What this chat knows
    already, such as "mild", still counts. Also says if the usual budget was the limit."""
    before = (memory.last_search if memory.asked is None else memory.asked) or {}
    kept = {name: before[name] for name in (*STAYS, *WISH_FIELDS) if name in before}
    now = datetime.now(UTC)
    lines = ordered_lines(db, profile.user_id, now)
    if not any(line.is_delivered for line in lines):
        if memory.asked is None and not any(name in kept for name in TASTE):
            return ask_first(db, profile, memory, budget, kept), False
        return search_for_them(db, profile, memory, budget, kept)  # we asked already

    kept.pop("prefer", None)  # "quick" and "cheapest" put a list in order. These picks have theirs
    search, used_budget = within_budget(kept, budget)
    wishes = read_cuisine(make_wishes(search))
    options = {option.dish.id: option for option in in_their_city(db, profile, kept)}
    fitting = matching([option for option in options.values() if can_order(option)], wishes)
    if meal := meal_said(text):
        now = moment_in(meal, now)
    home = pick_for_home(lines, fitting, now)
    if not home.dishes:
        return search_for_them(db, profile, memory, budget, kept)
    picks = [options[dish.dish_id] for dish in home.dishes]
    is_one = len(picks) == 1
    find = Find(
        kept,
        words=f"{MIGHT_LIKE_ONE if is_one else MIGHT_LIKE} {home.reason}",
        kept_to_budget=used_budget,
        from_orders=True,
        answer=as_answer(profile, picks),
        choices=[add_button(picks[0])] if is_one else [],
    )
    return find, used_budget


def search_for_them(
    db: Session, profile: Profile, memory: ChatState, budget: int | None, kept: dict
) -> tuple[Find, bool]:
    """As after "anything is fine"."""
    return run_choice(db, profile, memory, budget, Choice(label="", how="anything", search=kept))


def ask_first(
    db: Session,
    profile: Profile,
    memory: ChatState,
    budget: int | None,
    search: dict,
    why: str = "",
    question: str = "",
) -> Find:
    """One question with buttons, and no dish. `why`: what we say before it."""
    find = Find(search, question="kind")
    add_choices(db, profile, memory, budget, find)
    labels = [choice.label for choice in find.choices]
    question = question or kind_question(labels, has_limits=bool(search))
    find.words = " ".join(part for part in (why, question) if part)
    return find
