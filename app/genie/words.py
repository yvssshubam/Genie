"""The words that our own code writes about dishes. No AI, no database.

Every number and every claim comes from the search answer, so none of it can be invented.
"""

# What "light" means differs from person to person, and the menu doesn't say it.
OPINIONS = ("light", "comforting", "filling", "heavy")
NOT_ON_THE_MENU = {
    **{word: f"Our menu doesn't say how {word} a dish is." for word in OPINIONS},
    "calories": "Our menu doesn't give calories or nutrition.",
    "ingredient": "Our menu has no ingredient list, so I can't check that.",
    "other": "Our menu doesn't tell us that about a dish.",
}

ONLY_SWEET = "Only desserts match, and you said not sweet."
WHICH_ONE = "Which one would you like?"
NOT_SURE_WHICH = "I'm not sure which one you mean:"
ASK_ELSEWHERE = "Keep it, or shall I look at another restaurant?"

COMPARED = {"less_spicy": "less spicy", "spicier": "spicier", "cheaper": "cheaper"}

# The chat page shows "My food rules" as a link: see Message.jsx. Keep the same words.
SET_JAIN = "To see only Jain dishes, set Jain in My food rules."

WHAT_DOES_DO_MEAN = 'By "do", do you mean two, or "give"? For two, type "2 kar do".'
NOT_ORDERED = (
    "OK, I didn't place the order. Your cart stays as it is. What would you like to change?"
)
ONLY_THESE_SEVEN = (
    "The restaurants list only these seven allergens, so I can't check for anything else."
)


def which_allergy(word: str) -> str:
    """Beside the buttons with the seven allergens. `word`: what we couldn't read, or ""."""
    if not word:
        return "Which of these are you allergic to? You can also type more than one."
    return f"This word is new to me: {word}. Is it one of these? You can also type more than one."


def still_left_out(names: list[str], in_chat: bool, in_profile: bool) -> str:
    """ "I can eat peanuts now". Only the person's own tap removes an allergy. The chat page
    shows "cart page" as a link too."""
    if in_chat:
        where = "remove it on the cart page" + (" and in My food rules" if in_profile else "")
    else:
        where = "open My food rules"
    return f"I still leave out every dish with {list_words(names)}. To change that, {where}."


def list_words(words: list[str], last: str = "or") -> str:
    if len(words) < 2:
        return "".join(words)
    return f"{', '.join(words[:-1])} {last} {words[-1]}"


def dish_line(number: int, dish: dict, reason: str) -> str:
    """The fixed order: dish and price, spice and time, restaurant, dish rating, reason."""
    place = dish["restaurant"]
    egg = "Contains egg. " if dish["veg_type"] == "egg" else ""
    return (
        f"{number}. {dish['name']}, ₹{dish['price']}. "
        f"Spice {dish['spice_level']}, about {dish['eta_minutes']} min. {egg}"
        f"From {place['name']}, {kind_of(place)} rated {place['rating']}. "
        f"Dish rated {dish['rating']}. {reason}"
    ).strip()


def kind_of(place: dict) -> str:
    return f"a {place['cuisine']} restaurant"


RIGHT_SPICE = "It has the spice level you asked for."
FAST = "One of the fastest that fit."
EXACT_PRICE = "Exactly your limit."

# The same reasons, said once for all the dishes: "Here are 3 dishes that fit, all with ...".
FOR_ALL = {
    RIGHT_SPICE: "with the spice level you asked for",
    FAST: "among the fastest that fit",
    EXACT_PRICE: "at exactly your limit",
}


def swap_heading(old: str, place: str, than: list[str]) -> str:
    """Above the dishes that can take the place of the old one."""
    if not than:
        return f"Instead of {old}, also from {place}:"
    words = list_words([COMPARED[one] for one in than], "and")
    return f"{words.capitalize()} than {old}, also from {place}:"


def nothing_instead(than: list[str], has_limits: bool) -> str:
    what = list_words([COMPARED[one] for one in than], "and") or "else"
    rules = "your food rules and your limits" if has_limits else "your food rules"
    return f"Nothing {what} here fits {rules}."


def for_all(reason: str) -> str:
    return FOR_ALL.get(reason) or (reason[0].lower() + reason[1:]).rstrip(".")


def reason_for(dish: dict, search: dict, is_best: bool) -> str:
    """One true reason, or nothing. It only names what the person asked for, and `search` holds
    that. Never call it for a dish that doesn't match the search. `is_best`: this dish is the
    first one in the ranking of all that fit."""
    if dish["labels"]:
        return f"{list_words(dish['labels'], 'and').capitalize()}."
    if "spice_min" in search or "spice_max" in search:
        return RIGHT_SPICE
    prefer = search.get("prefer")
    if prefer == "quick":
        return FAST
    if prefer == "cheapest" and is_best:
        return "The cheapest that fits."
    if limit := search.get("max_price"):
        left = limit - dish["price"]
        return f"₹{left} under your limit." if left else EXACT_PRICE
    if minutes := search.get("max_eta_minutes"):
        return f"Within your {minutes} minutes."
    return ""


def refusal(name: str | None, reasons: list[dict]) -> str | None:
    """ "Peanut Chikki has peanut, so I can't offer it." None when a reason has no short form."""
    facts = list(dict.fromkeys(reason["fact"] for reason in reasons))
    if not facts or not all(facts):
        return None
    has = [fact.removeprefix("has ") for fact in facts if fact.startswith("has ")]
    others = [fact for fact in facts if not fact.startswith("has ")]
    if has:
        others.append(f"has {list_words(has, 'and')}")
    return f"{name or 'What you asked for'} {' and '.join(others)}, so I can't offer it."


def low_rating_words(dishes: list[dict], only_place: bool) -> str:
    """Said once, as a fact. No other restaurant is offered, and nothing is hidden."""
    places = {dish["restaurant"]["name"]: dish["restaurant"]["rating"] for dish in dishes}
    if only_place:
        rating = next(iter(places.values()))
        return (
            "Only one place has this right now. "
            f"It's rated {rating} out of 5, which is on the lower side."
        )
    if len(places) > 1:
        rated = [f"{name} ({rating})" for name, rating in places.items()]
        return f"These have lower ratings: {list_words(rated, 'and')}."
    name, rating = next(iter(places.items()))
    return f"{name} is rated {rating} out of 5, which is on the lower side."


def kind_question(choices: list[str], has_limits: bool) -> str:
    """Names only what this person can really order in their city."""
    kinds = [label.lower() for label in choices if label in ("Mild", "Spicy", "Sweet")]
    if not kinds:
        return "Which dish or cuisine would you like?"
    more = "" if has_limits else " You can add a price or time too."
    return f"What sounds good: something {list_words(kinds)}?{more}"
