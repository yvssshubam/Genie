"""Genie as the waiter: when to ask, what to search, and what to say about the dishes found.

The AI only turns words into inputs of the search tool. Here our code decides everything else.
So the same message always gets the same dishes, in the same order, with true reasons.
"""

from sqlalchemy.orm import Session

from app.db.models import Profile
from app.genie.find import (
    FOOD_CLUES,
    LIMITS,
    NOT_SWEET,
    SPICE_CLUES,
    STAYS,
    TASTE,
    Find,
    combine,
    is_given,
)
from app.genie.swap import find_instead
from app.genie.words import (
    ASK_ELSEWHERE,
    NOT_ON_THE_MENU,
    NOT_SURE_WHICH,
    ONLY_SWEET,
    OPINIONS,
    WHICH_ONE,
    dish_line,
    for_all,
    kind_question,
    list_words,
    low_rating_words,
    nothing_instead,
    reason_for,
    refusal,
    swap_heading,
)
from app.policy.allergy_words import allergies_said
from app.policy.chat_words import (
    means_chatpata,
    means_light_food,
    means_mild,
    means_mildly_spicy,
    means_not_spicy,
    names_diet,
    names_spice,
    names_sweet,
    narrows,
    wants_more,
)
from app.policy.dish_names import is_inside, whole_names_in
from app.policy.picks import DESSERTS, MILD, TAKES_LONGER
from app.policy.restaurant_text import CUISINES
from app.policy.wish_tags import WISH_FIELDS
from app.policy.wishes import Wishes, read_cuisine, split_words
from app.services.answers import CartAnswer
from app.services.cart import view_cart
from app.services.chat_state import ChatState, Choice, ShownDish, keep_list
from app.services.search import (
    desserts_in,
    is_sold,
    make_wishes,
    menu_names,
    search_restaurants,
    show_again,
    which_can_be_found,
)

MILDLY_SPICY = {"spice_min": 2, "spice_max": 3}
SPICY = {"spice_min": 4}

ANYTHING = "Anything is fine"
NOT_THESE = Choice(label="Not these", how="more")
SHOW_MORE = Choice(label="Show more", how="more")
KEEP_IT = Choice(label="Keep it", how="keep")
MOST_REFUSALS = 2  # after two rounds of "not these" we ask what is wrong


# Before the search


def plan(
    memory: ChatState, text: str, arguments: dict, feeling: str | None = None, last: str = "new"
) -> Find:
    """Reads what the AI made of the message. `last`: "new" is a new wish, "change" keeps the
    last search and changes it, "more" wants other dishes for it. The AI often gets this wrong,
    so its answer counts only where the words of the message don't tell. A button has no text."""
    now = {name: value for name, value in arguments.items() if is_given(value)}
    excluded = list(now.pop("exclude_dish_ids", []))
    now, before = by_cuisine_name(now), by_cuisine_name(memory.last_search or {})
    if text:
        now = without_repeats(now, before, text)
        if means_mildly_spicy(text) and not (is_dessert(now) and names_sweet(text)):
            now |= MILDLY_SPICY
            if feeling == "light" and not means_light_food(text):
                feeling = None
        elif means_not_spicy(text):
            now["spice_max"] = min(now.get("spice_max", MILD), MILD)
            now.pop("spice_min", None)
        elif means_chatpata(text) and not any(name in now for name in TASTE):
            now |= SPICY
        if means_mild(text) and "spice_max" in now:
            now.pop("spice_min", None)
        last = read_last(text, now, last)
    if memory.asked is not None:
        before = memory.asked  # they answer our question: the limits they gave still count
    elif last == "new":
        # "Suggest something" says nothing new, so the wishes of this chat still count.
        says_what = feeling or any(name in now for name in TASTE)
        stays = STAYS if says_what else (*STAYS, *WISH_FIELDS, NOT_SWEET)
        before = {name: value for name, value in before.items() if name in stays}
    find = Find(one_taste(before, now, text), excluded, feeling)
    if last == "more" and memory.seen:
        find.is_more = True
        find.excluded += memory.seen
        find.refusals = memory.refusals + (memory.picks_are == "dishes")
        if find.refusals > MOST_REFUSALS:
            find.question = "refused"
    elif should_ask(memory, text, find, has_limits=any(name in now for name in LIMITS)):
        about_light = "light" in (feeling, memory.asked_about)
        find.question = "light" if about_light else "kind"
    return find


def by_cuisine_name(search: dict) -> dict:
    """An AI may send "dessert" as a dish name. It means the cuisine."""
    wishes = read_cuisine(Wishes(query=search.get("query"), cuisine=search.get("cuisine")))
    if "query" not in search or wishes.query:
        return search
    others = {name: value for name, value in search.items() if name != "query"}
    return {**others, "cuisine": wishes.cuisine}


def is_dessert(search: dict) -> bool:
    return search.get("cuisine") == DESSERTS


def is_named(name: str, search: dict, text: str) -> bool:
    """True when the message itself holds this wish."""
    if name in SPICE_CLUES:
        return names_spice(text)
    if name == "cuisine" and is_dessert(search):
        return names_sweet(text)
    return bool(split_words(str(search[name])) & split_words(text))


def without_repeats(now: dict, before: dict, text: str) -> dict:
    """An AI may send the old taste again beside the new one. What this message doesn't name,
    and was there before, is dropped. If nothing else is left, it was no repeat."""
    repeated = {
        name
        for name in TASTE
        if name in now and now[name] == before.get(name) and not is_named(name, now, text)
    }
    if all(name in repeated for name in TASTE if name in now):
        return now
    return {name: value for name, value in now.items() if name not in repeated}


def read_last(text: str, now: dict, said_by_ai: str) -> str:
    """Is this a new wish, or a follow-up to the dishes on the screen?"""
    if wants_more(text):
        return "more"
    if narrows(text):
        return "change"
    if any(name in now for name in TASTE):
        return "new"  # a new taste, dish, cuisine or restaurant
    if said_by_ai == "new" and any(name in now for name in STAYS):
        return "change"  # only "under 200": the list gets shorter
    return said_by_ai


def one_taste(before: dict, now: dict, text: str) -> dict:
    """The old wishes with the new ones. A dessert and a spice level stay together only when
    one message asked for both. Else the newer one counts."""
    search = combine(before, now)
    has_spice = any(name in search for name in SPICE_CLUES)
    if not (is_dessert(search) and has_spice):
        return search
    if is_dessert(before) and any(name in before for name in SPICE_CLUES):
        return search  # an earlier message asked for both, and this one only changes it
    new_spice, new_dessert = any(name in now for name in SPICE_CLUES), is_dessert(now)
    if new_spice and new_dessert:
        if names_spice(text) == names_sweet(text):
            return search
        new_spice = names_spice(text)
    dropped = ("cuisine",) if new_spice else SPICE_CLUES
    return {name: value for name, value in search.items() if name not in dropped}


def should_ask(memory: ChatState, text: str, find: Find, has_limits: bool) -> bool:
    """Only when there is nothing to search for. Never twice, unless they answer with another
    word that the menu can't check."""
    if any(name in find.search for name in TASTE) or names_diet(text) or allergies_said(text):
        return False
    if find.feeling:
        return True
    return memory.asked is None and not has_limits


def within_budget(search: dict, budget: int | None) -> tuple[dict, bool]:
    """A rough wish without a price keeps to the budget. A dish asked for by name is always
    shown: if it costs more, the person gets the second question before the order."""
    if budget is None or search.get("max_price") or search.get("query"):
        return search, False
    return {**search, "max_price": budget}, True


def tool_inputs(db: Session, profile: Profile, find: Find, budget: int | None) -> tuple[dict, bool]:
    """What the search tool gets, and whether the usual budget was used."""
    search, used_budget = within_budget(find.search, budget)
    find.kept_to_budget = used_budget
    excluded = find.excluded
    if NOT_SWEET in search:
        search = {name: value for name, value in search.items() if name != NOT_SWEET}
        city, place = search.get("city") or profile.city, search.get("restaurant_name")
        excluded = [*excluded, *desserts_in(db, city, place, search.get("query"))]
    if excluded:
        # The tool takes at most 50. The newest are the ones they would notice.
        search = {**search, "exclude_dish_ids": list(dict.fromkeys(excluded))[-50:]}
    return search, used_budget


# A tap on a button, or its words typed: no AI


def run_choice(
    db: Session, profile: Profile, memory: ChatState, budget: int | None, choice: Choice
) -> tuple[Find, bool]:
    if choice.how == "ask":
        limits = {name: memory.last_search[name] for name in LIMITS if name in memory.last_search}
        find = Find(limits, question="kind")
    elif choice.how == "swap":
        find = find_instead(memory, choice.swap, view_cart(db, profile.user_id))
    elif choice.how == "more" and memory.swap and not memory.swap.anywhere:
        find = find_instead(memory, memory.swap, view_cart(db, profile.user_id), is_more=True)
    elif choice.how == "more":
        find = plan(memory, "", choice.search, last="more")
        find.swap = memory.swap
    else:
        find = Find(choice.search)
    if choice.quantity:
        memory.pending_quantity = choice.quantity
    used_budget = False
    if not find.question:
        inputs, used_budget = tool_inputs(db, profile, find, budget)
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
        say_closest(db, find, choice.search.get("query") or "")
    add_choices(db, profile, memory, budget, find)
    return find, used_budget


# The buttons for our question. Each one leads to at least one dish.


def add_choices(
    db: Session, profile: Profile, memory: ChatState, budget: int | None, find: Find
) -> None:
    if find.old and find.answer and not find.answer["picks"]:
        find.choices += instead_of_swapping(db, profile, budget, find)
        return
    if not asks_about_kind(find) and find.question != "refused":
        return
    if find.question == "refused":
        wanted = after_refusals(memory)
    elif "light" in (find.feeling, find.question):
        wanted = instead_of_light(find)
    else:
        wanted = by_kind(find.search)
    searches = [
        tool_inputs(db, profile, Find(one.search, find.excluded), budget)[0] for one in wanted
    ]
    found = which_can_be_found(db, profile, searches)
    find.choices = [one for one, is_there in zip(wanted, found, strict=True) if is_there]
    if find.question == "refused":
        find.choices.append(Choice(label="Wrong kind", how="ask"))
    else:
        find.choices.append(Choice(label=ANYTHING, how="anything", search=find.search))


def instead_of_swapping(
    db: Session, profile: Profile, budget: int | None, find: Find
) -> list[Choice]:
    """No dish here can take the place of the old one. Another restaurant would mean another
    cart, so we only ask, and only when it has something."""
    not_here = ("restaurant_name", "city")
    search = {name: value for name, value in find.search.items() if name not in not_here}
    if not which_can_be_found(db, profile, [tool_inputs(db, profile, Find(search), budget)[0]])[0]:
        return []
    quantity = find.old.quantity
    label = "Look at another restaurant"
    return [KEEP_IT, Choice(label=label, search=search, quantity=quantity)]


def asks_about_kind(find: Find) -> bool:
    """True when we ask what they like: with no dishes, or below the dishes for "light"."""
    has_picks = bool(find.answer and find.answer["picks"])
    return find.question in ("kind", "light") or (has_picks and find.feeling in OPINIONS)


def by_kind(search: dict) -> list[Choice]:
    choices = []
    if not any(name in search for name in SPICE_CLUES):
        choices.append(Choice(label="Mild", search={**search, "spice_max": MILD}))
        choices.append(Choice(label="Spicy", search={**search, "spice_min": 4}))
    if not any(name in search for name in (*FOOD_CLUES, NOT_SWEET)):
        choices.append(Choice(label="Sweet", search={**search, "cuisine": "Desserts"}))
    return choices


def opening_choices() -> list[Choice]:
    """The pictures on an empty chat page. They work like all other buttons: no AI reads a tap."""
    cuisines = [Choice(label=name, search={"cuisine": name}) for name in CUISINES]
    return [*by_kind({}), Choice(label=ANYTHING, how="anything"), *cuisines]


def opening_labels(db: Session, profile: Profile, budget: int | None) -> list[str]:
    """Only the pictures that lead to at least one dish for this person."""
    choices = opening_choices()
    searches = [tool_inputs(db, profile, Find(one.search), budget)[0] for one in choices]
    found = which_can_be_found(db, profile, searches)
    return [one.label for one, is_there in zip(choices, found, strict=True) if is_there]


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


def search_again(
    db: Session, profile: Profile, memory: ChatState, budget: int | None
) -> tuple[Find, bool]:
    """After a wish was removed on the page. The dishes for a swap stay dishes for a swap."""
    if memory.swap and not memory.swap.anywhere:
        return run_choice(
            db, profile, memory, budget, Choice(label="", how="swap", swap=memory.swap)
        )
    search = memory.last_search or {}
    how = "search" if any(name in search for name in (*TASTE, *LIMITS)) else "ask"
    return run_choice(db, profile, memory, budget, Choice(label="", how=how, search=search))


def after_refusals(memory: ChatState) -> list[Choice]:
    search, shown = memory.last_search or {}, memory.results
    choices = []
    if shown and (highest := max(dish.spice_level for dish in shown)) > 0:
        milder = combine(search, {"spice_max": highest - 1})
        choices.append(Choice(label="Too spicy", how="more", search=milder))
    if shown:
        middle = sorted(dish.price for dish in shown)[len(shown) // 2]
        cheaper = {**search, "max_price": max(1, middle - 1)}
        choices.append(Choice(label="Something cheaper", how="more", search=cheaper))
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
    memory.results, memory.choices, memory.swap = [], [], None
    parts, question = [], ""
    for find in finds:
        words, question = words_for_question(memory, find) if find.question else (None, "")
        if words is None:
            words, question = words_for_dishes(memory, find)
        memory.choices += find.choices
        parts += words
    keep_list(memory)
    if len(finds) > 1 and memory.results:
        question = "Which ones would you like?"
    return "\n\n".join(part for part in (*parts, question) if part)


def words_for_question(memory: ChatState, find: Find) -> tuple[list[str], str]:
    """Our question, and no dish."""
    if find.question == "cart":
        return [], find.words
    if find.question == "refused":
        memory.refusals = 0
        return [], "What was wrong with them?"
    memory.asked_about = "light" if find.question == "light" else None
    memory.asked = find.search
    memory.last_search, memory.seen, memory.refusals = None, [], 0
    if find.question == "light":
        return [NOT_ON_THE_MENU[find.feeling or "light"]], "What does light mean for you?"
    has_limits = any(name in find.search for name in LIMITS)
    question = find.words or kind_question([one.label for one in find.choices], has_limits)
    says_why = find.feeling in ("calories", "ingredient", "other")
    return [NOT_ON_THE_MENU[find.feeling]] if says_why else [], question


def words_for_dishes(memory: ChatState, find: Find) -> tuple[list[str], str]:
    answer = find.answer
    memory.asked = None
    if find.feeling is None:
        memory.asked_about = None
    if find.old and not answer["picks"]:
        return words_for_no_swap(memory, find)
    if answer["restaurant_not_found"] or answer["no_match"]:
        return words_for_nothing(memory, find)

    # The first pick is the best of all, unless some dishes were left out before it.
    wishes = {} if find.old or find.from_orders else find.search
    if any(words in (answer["picks_note"] or "") for words in TAKES_LONGER):
        # Not all are among the fastest. The note below them says which ones take longer.
        wishes = {name: value for name, value in wishes.items() if name != "prefer"}
    reasons = [
        reason_for(dish, wishes, index == 0 and not find.excluded)
        for index, dish in enumerate(answer["picks"])
    ]
    first_line = heading(find)
    if len(reasons) > 1 and len(set(reasons)) == 1 and reasons[0]:
        first_line = f"{first_line.removesuffix(':')}, all {for_all(reasons[0])}:"
        reasons = []  # said once, for all of them
    parts = [answer["city_note"], first_line]
    parts.append(dish_lines(memory, find, answer["picks"], reasons))
    parts.append(answer["picks_note"])
    parts += closing_notes(memory, answer, answer["picks"])
    only_one = "Shall I swap it?" if find.old else "Shall I add it to your cart?"
    question = WHICH_ONE if len(answer["picks"]) > 1 else only_one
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
    if find.words:
        return find.words
    if answer["picks_are"] == "versions":
        return f"{place['name']} has more than one version:"
    if find.old:
        than = [one for one in find.swap.than if all(is_true(one, dish, find) for dish in picks)]
        return swap_heading(find.old.name, place["name"], than)
    if answer["picks_are"] == "restaurants" and len(picks) > 1:
        return "These restaurants have it:"
    if place and not any(name in find.search for name in ("query", *SPICE_CLUES)):
        # They may have asked what the restaurant recommends. The data has no recommendations.
        return f"These are the top rated dishes at {place['name']} that fit you:"
    if len(picks) == 1:
        return "I found one dish that fits:"
    return f"Here are {len(picks)} dishes that fit:"


def is_true(comparison: str, dish: dict, find: Find) -> bool:
    old = find.old
    return {
        "less_spicy": dish["spice_level"] < old.spice_level,
        "spicier": dish["spice_level"] > old.spice_level,
        "cheaper": dish["price"] < old.price,
    }[comparison]


def dish_lines(memory: ChatState, find: Find, dishes: list[dict], reasons: list[str] = ()) -> str:
    """The numbered dishes. They become "the first one" and "the second one". Without `reasons`
    nothing is claimed: the nearest dishes don't match what was asked."""
    ids = [dish["dish_id"] for dish in dishes]
    memory.seen = [*memory.seen, *ids] if find.is_more else ids
    memory.refusals = find.refusals
    memory.swap = find.swap
    # What they want instead of one dish, in its restaurant, is no wish for later.
    if find.swap is None or find.swap.anywhere:
        memory.last_search = find.search
    memory.picks_are = find.answer["picks_are"]
    lines = []
    for index, dish in enumerate(dishes):
        memory.results.append(shown_dish(dish))
        reason = reasons[index] if reasons else ""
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
    """A low rating is said once in a chat. What we know about the allergens is said below
    every list, so nobody has to scroll back for it."""
    notes = []
    if low := unsaid_low_ratings(memory, dishes):
        only_place = answer["restaurant_count"] == 1 and not answer["named_restaurant"]
        notes.append(low_rating_words(low, only_place))
        said = [dish["restaurant"]["restaurant_id"] for dish in low]
        memory.low_ratings_said += dict.fromkeys(said)
    if answer["allergy_note"]:
        notes.append(answer["allergy_note"])
    return notes


def refused_find(memory: ChatState, error: dict) -> Find:
    """A dish that add_to_cart refused, in the form of a search that found nothing. So the
    person reads the same words in both cases."""
    no_match = {
        "removed_by": ["food_rules"],
        "message": error["message"],
        "reasons": error["reasons"],
        "blocked_dish": error["dish_name"],
        "alternatives": error["alternatives"],
        "available_cuisines": error.get("available_cuisines", []),
    }
    answer = {
        "city_note": None,
        "allergy_note": error.get("allergy_note"),
        "restaurant_not_found": None,
        "named_restaurant": None,
        "restaurant_count": 0,
        "picks": [],
        "picks_are": "dishes",
        "no_match": no_match,
    }
    return Find(memory.last_search or {}, swap=memory.swap, answer=answer)


def say_closest(db: Session, find: Find, *texts: str) -> None:
    """They named one dish, and the search found only one with a longer name. That is another dish,
    so we say it and ask. `texts`: the message, and the dish that the AI searched for."""
    answer = find.answer
    names, menu = [dish["name"] for dish in answer["picks"]], menu_names(db)
    wanted = [name for text in texts for name in whole_names_in(text, menu)]
    missing = [one for one in wanted if names and all(is_inside(one, name) for name in names)]
    if not missing:
        return
    place = answer["named_restaurant"]
    where = f"at {place['name']}" if place else f"in {answer['city']}"
    if is_sold(db, missing[0], place and place["restaurant_id"], answer["city"]):
        why = f"No {missing[0]} {where} fits right now."  # sold out, too expensive, an allergy
    else:
        why = f"There is no {missing[0]} {where}."
    find.words = f"{why} {'These are' if len(names) > 1 else 'This is'} the closest:"
    find.for_choosing = True


def list_again(
    db: Session, profile: Profile, memory: ChatState, cart: CartAnswer, dish_ids: list[str]
) -> Find | None:
    """More than one dish on the screen fits what they said, so they see those and choose. None:
    none of them can be ordered any more."""
    answer = show_again(db, profile, dish_ids).model_dump(mode="json")
    if not answer["picks"]:
        return None
    swap = memory.swap
    old = next((item for item in cart.items if swap and item.dish_id == swap.dish_id), None)
    return Find(
        memory.last_search or {},
        excluded=dish_ids,  # so none of them is called the best one
        is_more=True,
        refusals=memory.refusals,
        words=NOT_SURE_WHICH if len(answer["picks"]) > 1 else "",
        swap=swap if old else None,
        old=old,
        answer=answer,
    )


def words_for_no_swap(memory: ChatState, find: Find) -> tuple[list[str], str]:
    """Nothing can take the place of the old dish. The cart stays as it is."""
    answer, no_match = find.answer, find.answer["no_match"]
    place, wanted = answer["named_restaurant"], find.swap.search
    offers = []
    if find.is_more:
        why = "There is nothing else here that fits."
    elif "query" not in wanted:
        limits = [name for name in LIMITS if name in find.search and name not in wanted]
        why = nothing_instead(find.swap.than, bool(limits) or find.kept_to_budget)
    else:
        reasons = no_match["reasons"]
        why = refusal(no_match["blocked_dish"], reasons) if reasons else None
        if "query" in no_match["removed_by"]:
            why = f"{place['name']} doesn't have that dish."
        why = why or " ".join([no_match["message"], *(one["message"] for one in reasons)])
        offers = [
            dish
            for dish in no_match["alternatives"]
            if dish["restaurant"]["restaurant_id"] == place["restaurant_id"]
        ]
    if offers:
        find.choices.clear()
        parts = [why, "You could have one of these instead:", dish_lines(memory, find, offers)]
        return [*parts, *closing_notes(memory, answer, offers)], "Would you like one of these?"
    if find.choices:
        return [f"{why} {ASK_ELSEWHERE}"], ""
    return [f"{why} So it stays in your cart."], ""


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
        in_short = refusal(no_match["blocked_dish"], no_match["reasons"])
        if NOT_SWEET in find.search and no_match["removed_by"] == ["exclude_dish_ids"]:
            in_short = None if find.excluded else ONLY_SWEET  # nothing else was left out
        parts.append(in_short or " ".join([no_match["message"], *why]))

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
    cuisines = no_match["available_cuisines"]
    if NOT_SWEET in find.search:
        cuisines = [cuisine for cuisine in cuisines if cuisine != DESSERTS]
    if cuisines:
        if not question:  # the buttons show the cuisines, so the sentence doesn't list them
            parts[-1] += " What would you like instead?"
        find.choices += [
            Choice(label=cuisine, search={**limits, "cuisine": cuisine}) for cuisine in cuisines
        ]
    elif not question:
        question = "Nothing here fits your food rules right now."
    return parts, question


def place_words(place: dict) -> str:
    closed = ", closed right now" if not place["is_open"] else ""
    return f"{place['name']} ({place['cuisine']}, rated {place['rating']}{closed})"
