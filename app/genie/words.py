"""The words that our own code writes about dishes. No AI, no database.

Every number and every claim comes from the search answer, so none of it can be invented.
"""

# What "light" means differs from person to person, and the menu doesn't say it.
OPINIONS = ("light", "comforting", "filling", "heavy")
NOT_ON_THE_MENU = {
    **{word: f"Our menu doesn't say how {word} a dish is." for word in OPINIONS},
    "calories": "Our menu doesn't give calories or nutrition.",
    "other": "Our menu doesn't tell us that about a dish.",
}

WHICH_ONE = "Which one would you like?"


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


def reason_for(dish: dict, search: dict, is_best: bool) -> str:
    """One true reason. `search` holds what the person asked for, `is_best` means that this dish
    is the first one in the ranking of all that fit."""
    if dish["labels"]:
        return f"{list_words(dish['labels'], 'and').capitalize()}."
    if "spice_min" in search or "spice_max" in search:
        return "It has the spice level you asked for."
    prefer = search.get("prefer")
    if prefer == "quick":
        return "One of the fastest that fit."
    if prefer == "cheapest" and is_best:
        return "The cheapest that fits."
    if limit := search.get("max_price"):
        left = limit - dish["price"]
        return f"₹{left} under your limit." if left else "Exactly your limit."
    if minutes := search.get("max_eta_minutes"):
        return f"Within your {minutes} minutes."
    if is_best and not prefer:
        return "The best rated that fits."
    average = round((dish["rating"] + dish["restaurant"]["rating"]) / 2, 2)
    return f"The two ratings average {average:g}."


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
