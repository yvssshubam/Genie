"""Genie as the waiter: when to ask, what to search, and what to say about the dishes found.

The AI only turns words into inputs of the search tool. Here our code decides everything else.
So the same message always gets the same dishes, in the same order, with true reasons.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.db.models import Profile
from app.genie.words import (
    NOT_ON_THE_MENU,
    OPINIONS,
    WHICH_ONE,
    dish_line,
    kind_question,
    list_words,
    low_rating_words,
    reason_for,
)
from app.policy.chat_words import means_mildly_spicy, names_diet
from app.policy.picks import MILD
from app.services.chat import ChatState, Choice, ShownDish
from app.services.search import make_wishes, search_restaurants, which_can_be_found

# Inputs that say what kind of food it is. With one of these we search and don't ask first.
FOOD_CLUES = ("query", "restaurant_name", "cuisine")
SPICE_CLUES = ("spice_min", "spice_max")
LIMITS = ("max_price", "max_eta_minutes", "min_rating", "prefer")

MILDLY_SPICY = {"spice_min": 2, "spice_max": 3}

ANYTHING = "Anything is fine"
NOT_THESE = Choice(label="Not these", how="more")
SHOW_MORE = Choice(label="Show more", how="more")
MOST_REFUSALS = 2  # after two rounds of "not these" we ask what is wrong


@dataclass
class Find:
    """One search in one message: what was asked, what was found, and what we ask back."""

    search: dict  # inputs of the search tool, as the person meant them
    excluded: list[str] = field(default_factory=list)  # ids of dishes they saw or refused
    feeling: str | None = None  # a word that the menu can't check, such as "light"
    is_more: bool = False  # "not these" or "show more"
    refusals: int = 0
    question: str | None = None  # "kind", "light" or "refused": ask this and show no dish
    for_choosing: bool = True  # False: the AI adds the dish itself, because it was named exactly
    answer: dict | None = None  # of the search tool
    choices: list[Choice] = field(default_factory=list)


# Before the search


def is_given(value: object) -> bool:
    return value is not None and value is not False and value not in ("", [], ())


def combine(before: dict, now: dict) -> dict:
    """A new wish replaces the old one of its kind. "Make it spicy" ends "mild"."""
    dropped = set()
    for group in (SPICE_CLUES, FOOD_CLUES):
        if any(name in now for name in group):
            dropped.update(group)
    return {name: value for name, value in before.items() if name not in dropped} | now


def plan(
    memory: ChatState, text: str, arguments: dict, feeling: str | None = None, last: str = "new"
) -> Find:
    """Reads what the AI made of the message. `last`: "new" is a new wish, "change" keeps the
    last search and changes it, "more" wants other dishes for it."""
    now = {name: value for name, value in arguments.items() if is_given(value)}
    excluded = list(now.pop("exclude_dish_ids", []))
    if means_mildly_spicy(text):
        now |= MILDLY_SPICY
    if memory.asked is not None:
        before = memory.asked  # they answer our question: the limits they gave still count
    else:
        before = memory.last_search if last != "new" and memory.last_search else {}
    find = Find(combine(before, now), excluded, feeling)
    if last == "more" and memory.seen:
        find.is_more = True
        find.excluded += memory.seen
        find.refusals = memory.refusals + (memory.picks_are == "dishes")
        if find.refusals > MOST_REFUSALS:
            find.question = "refused"
    elif should_ask(memory, text, find):
        about_light = "light" in (feeling, memory.asked_about)
        find.question = "light" if about_light else "kind"
    return find


def should_ask(memory: ChatState, text: str, find: Find) -> bool:
    """Only when there is nothing to search for. Never twice, unless they answer with another
    word that the menu can't check."""
    if any(name in find.search for name in (*FOOD_CLUES, *SPICE_CLUES)) or names_diet(text):
        return False
    if find.feeling:
        return True
    return memory.asked is None and not any(name in find.search for name in LIMITS)


def within_budget(search: dict, budget: int | None) -> tuple[dict, bool]:
    """A rough wish without a price keeps to the budget. A dish asked for by name is always
    shown: if it costs more, the person gets the second question before the order."""
    if budget is None or search.get("max_price") or search.get("query"):
        return search, False
    return {**search, "max_price": budget}, True


def tool_inputs(find: Find, budget: int | None) -> tuple[dict, bool]:
    """What the search tool gets, and whether the usual budget was used."""
    search, used_budget = within_budget(find.search, budget)
    if find.excluded:
        # The tool takes at most 50. The newest are the ones they would notice.
        search = {**search, "exclude_dish_ids": list(dict.fromkeys(find.excluded))[-50:]}
    return search, used_budget


# A tap on a button, or its words typed: no AI


def run_choice(
    db: Session, profile: Profile, memory: ChatState, budget: int | None, choice: Choice
) -> tuple[Find, bool]:
    if choice.how == "ask":
        limits = {name: memory.last_search[name] for name in LIMITS if name in memory.last_search}
        find = Find(limits, question="kind")
    elif choice.how == "more":
        find = plan(memory, "", choice.search, last="more")
    else:
        find = Find(choice.search)
    used_budget = False
    if not find.question:
        inputs, used_budget = tool_inputs(find, budget)
        answer = search_restaurants(
            db,
            profile,
            make_wishes(inputs),
            inputs.get("city"),
            inputs.get("restaurant_name"),
            bool(inputs.get("veg_only")),
            by_cuisine=choice.how == "anything",
        )
        find.answer = answer.model_dump(mode="json")
    add_choices(db, profile, memory, budget, find)
    return find, used_budget


# The buttons for our question. Each one leads to at least one dish.


def add_choices(
    db: Session, profile: Profile, memory: ChatState, budget: int | None, find: Find
) -> None:
    if not asks_about_kind(find) and find.question != "refused":
        return
    if find.question == "refused":
        wanted = after_refusals(memory)
    elif "light" in (find.feeling, find.question):
        wanted = instead_of_light(find)
    else:
        wanted = by_kind(find.search)
    searches = [tool_inputs(Find(one.search, find.excluded), budget)[0] for one in wanted]
    found = which_can_be_found(db, profile, searches)
    find.choices = [one for one, is_there in zip(wanted, found, strict=True) if is_there]
    if find.question == "refused":
        find.choices.append(Choice(label="Wrong kind", how="ask"))
    else:
        find.choices.append(Choice(label=ANYTHING, how="anything", search=find.search))


def asks_about_kind(find: Find) -> bool:
    """True when we ask what they like: with no dishes, or below the dishes for "light"."""
    has_picks = bool(find.answer and find.answer["picks"])
    return find.question in ("kind", "light") or (has_picks and find.feeling in OPINIONS)


def by_kind(search: dict) -> list[Choice]:
    choices = []
    if not any(name in search for name in SPICE_CLUES):
        choices.append(Choice(label="Mild", search={**search, "spice_max": MILD}))
        choices.append(Choice(label="Spicy", search={**search, "spice_min": 4}))
    if not any(name in search for name in FOOD_CLUES):
        choices.append(Choice(label="Sweet", search={**search, "cuisine": "Desserts"}))
    return choices


def instead_of_light(find: Find) -> list[Choice]:
    """ "Light" offers only what the data can answer."""
    shown = find.answer["picks"] if find.answer else []
    choices = []
    highest = max(dish["spice_level"] for dish in shown) - 1 if shown else MILD
    if highest >= 0:
        milder = combine(find.search, {"spice_max": highest})
        choices.append(Choice(label="Less spicy", search=milder))
    if "cuisine" not in find.search:
        healthy = {**find.search, "cuisine": "Healthy"}
        choices.append(Choice(label="From a Healthy restaurant", search=healthy))
    return choices


def after_refusals(memory: ChatState) -> list[Choice]:
    search, shown = memory.last_search or {}, memory.results
    choices = []
    if shown and (highest := max(dish.spice_level for dish in shown)) > 0:
        milder = combine(search, {"spice_max": highest - 1})
        choices.append(Choice(label="Too spicy", how="more", search=milder))
    if shown:
        middle = sorted(dish.price for dish in shown)[len(shown) // 2]
        cheaper = {**search, "max_price": max(1, middle - 1)}
        choices.append(Choice(label="Too expensive", how="more", search=cheaper))
    return choices


# The answer


def needs_the_person(memory: ChatState, find: Find) -> bool:
    """True when the person has to answer before anything goes into the cart."""
    if find.for_choosing or find.question or find.answer["picks_are"] == "versions":
        return True
    first = find.answer["picks"][:1]
    return bool(first) and bool(unsaid_low_ratings(memory, first))


def write_answer(memory: ChatState, finds: list[Find]) -> str:
    """All the dishes and the question. Also saves what "the second one" and "not these" mean."""
    memory.results, memory.choices = [], []
    parts, question = [], ""
    for find in finds:
        words, question = words_for_question(memory, find) if find.question else (None, "")
        if words is None:
            words, question = words_for_dishes(memory, find)
        memory.choices += find.choices
        parts += words
    if len(finds) > 1 and memory.results:
        question = "Which ones would you like?"
    return "\n\n".join(part for part in (*parts, question) if part)


def words_for_question(memory: ChatState, find: Find) -> tuple[list[str], str]:
    """Our question, and no dish."""
    if find.question == "refused":
        memory.refusals = 0
        return [], "What was wrong with them?"
    memory.asked_about = "light" if find.question == "light" else None
    memory.asked = find.search
    memory.last_search, memory.seen, memory.refusals = None, [], 0
    if find.question == "light":
        return [NOT_ON_THE_MENU[find.feeling or "light"]], "What does light mean for you?"
    has_limits = any(name in find.search for name in LIMITS)
    question = kind_question([one.label for one in find.choices], has_limits)
    says_why = find.feeling in ("calories", "other")
    return [NOT_ON_THE_MENU[find.feeling]] if says_why else [], question


def words_for_dishes(memory: ChatState, find: Find) -> tuple[list[str], str]:
    answer = find.answer
    memory.asked = None
    if find.feeling is None:
        memory.asked_about = None
    if answer["restaurant_not_found"] or answer["no_match"]:
        return words_for_nothing(memory, find)

    parts = [answer["city_note"], heading(find)]
    parts.append(dish_lines(memory, find, answer["picks"]))
    parts.append(answer["picks_note"])
    parts += closing_notes(memory, answer, answer["picks"])
    question = WHICH_ONE if len(answer["picks"]) > 1 else "Shall I add it to your cart?"
    if find.feeling:
        parts.append(NOT_ON_THE_MENU[find.feeling])
    if find.feeling == "light":
        question = "What does light mean for you?"
    elif find.feeling in OPINIONS:
        question = kind_question([one.label for one in find.choices], has_limits=True)
    if answer["more"]:
        find.choices.append(SHOW_MORE)
    elif answer["picks_are"] == "dishes" and not find.feeling:
        find.choices.append(NOT_THESE)
    return parts, question


def heading(find: Find) -> str:
    answer = find.answer
    picks, place = answer["picks"], answer["named_restaurant"]
    if answer["picks_are"] == "versions":
        return f"{place['name']} has more than one version:"
    if answer["picks_are"] == "restaurants" and len(picks) > 1:
        return "These restaurants have it:"
    if place and not any(name in find.search for name in ("query", *SPICE_CLUES)):
        # They may have asked what the restaurant recommends. The data has no recommendations.
        return f"These are the top rated dishes at {place['name']} that fit you:"
    if len(picks) == 1:
        return "I found one dish that fits:"
    return f"Here are {len(picks)} dishes that fit:"


def dish_lines(memory: ChatState, find: Find, dishes: list[dict]) -> str:
    """The numbered dishes. They become "the first one" and "the second one"."""
    ids = [dish["dish_id"] for dish in dishes]
    memory.seen = [*memory.seen, *ids] if find.is_more else ids
    memory.refusals = find.refusals
    memory.last_search = find.search
    memory.picks_are = find.answer["picks_are"]
    # The first pick is the best rated of all, unless some dishes were left out before it.
    is_ranked = not find.excluded and not find.answer["no_match"]
    lines = []
    for index, dish in enumerate(dishes):
        memory.results.append(shown_dish(dish))
        reason = reason_for(dish, find.search, is_best=is_ranked and index == 0)
        lines.append(dish_line(len(memory.results), dish, reason))
    return "\n".join(lines)


def shown_dish(dish: dict) -> ShownDish:
    return ShownDish(
        dish_id=dish["dish_id"],
        name=dish["name"],
        price=dish["price"],
        restaurant_id=dish["restaurant"]["restaurant_id"],
        restaurant_name=dish["restaurant"]["name"],
        spice_level=dish["spice_level"],
    )


def unsaid_low_ratings(memory: ChatState, dishes: list[dict]) -> list[dict]:
    return [
        dish
        for dish in dishes
        if dish["restaurant"]["low_rating"]
        and dish["restaurant"]["restaurant_id"] not in memory.low_ratings_said
    ]


def closing_notes(memory: ChatState, answer: dict, dishes: list[dict]) -> list[str]:
    """What has to be said once: a low rating, and what we know about the allergens."""
    notes = []
    if low := unsaid_low_ratings(memory, dishes):
        only_place = answer["restaurant_count"] == 1 and not answer["named_restaurant"]
        notes.append(low_rating_words(low, only_place))
        said = [dish["restaurant"]["restaurant_id"] for dish in low]
        memory.low_ratings_said += dict.fromkeys(said)
    if answer["allergy_note"] != memory.allergy_note_said:
        memory.allergy_note_said = answer["allergy_note"]
        notes.append(answer["allergy_note"])
    return notes


def words_for_nothing(memory: ChatState, find: Find) -> tuple[list[str], str]:
    """Why it can't be ordered comes first, always. Then similar dishes, or no dish at all and
    one question about the cuisine."""
    answer, no_match = find.answer, find.answer["no_match"]
    parts, question = [answer["city_note"]], ""
    kept = (*LIMITS, "city", "veg_only")
    limits = {name: find.search[name] for name in kept if name in find.search}

    if missing := answer["restaurant_not_found"]:
        parts.append(f"I can't find {missing['asked']} in {answer['city']}.")
        if elsewhere := missing["in_other_city"]:
            parts.append(f"There is one in {elsewhere}, but that is far from {answer['city']}.")
        elif similar := missing["did_you_mean"]:
            question = f"Did you mean {list_words([place_words(one) for one in similar])}?"
            find.choices += [
                Choice(label=one["name"], search={**find.search, "restaurant_name": one["name"]})
                for one in similar
                if one["is_open"]
            ]
    else:
        why = [reason["message"] for reason in no_match["reasons"]]
        parts.append(" ".join([no_match["message"], *why]))

    if dishes := no_match["alternatives"]:
        if question:
            parts += [question, "Or choose one of these:"]
            question = ""
        else:
            parts.append("You could have one of these instead:")
            question = "Would you like one of these?"
        parts.append(dish_lines(memory, find, dishes))
        parts += closing_notes(memory, answer, dishes)
        return parts, question

    memory.last_search, memory.seen, memory.refusals = find.search, [], 0
    if cuisines := no_match["available_cuisines"]:
        parts.append(f"What you can order in {answer['city']}: {list_words(cuisines, 'and')}.")
        question = question or "Which one would you like?"
        find.choices += [
            Choice(label=cuisine, search={**limits, "cuisine": cuisine}) for cuisine in cuisines
        ]
    elif not question:
        question = "Nothing here fits your food rules right now."
    return parts, question


def place_words(place: dict) -> str:
    closed = ", closed right now" if not place["is_open"] else ""
    return f"{place['name']} ({place['cuisine']}, rated {place['rating']}{closed})"
