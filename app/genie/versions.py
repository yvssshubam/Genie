"""One restaurant can sell the same dish in several versions: other sizes, prices or spice levels.

When the person names such a dish, they see the versions and choose. Genie never picks one itself.
Only their own words can leave one: "large", "the cheapest", "under 250".
"""

import re

from sqlalchemy.orm import Session

from app.db.models import Profile
from app.genie.find import Find
from app.policy.chat_words import plain_words
from app.policy.dish_names import MenuNames, Shown, narrow, read
from app.policy.picks import pick_versions
from app.policy.ranking import Option, rank
from app.policy.safety import base_name
from app.policy.wishes import Wishes
from app.services.search import show_picks, versions_of

BEST = re.compile(r"\b(?:best|top|highest)(?: rated)?\b|\bsabse acch?[aie]\b")
FASTEST = re.compile(r"\b(?:fastest|quickest|quick|jaldi)\b")


def versions_left(
    db: Session, profile: Profile, menu: MenuNames, text: str, name: str, search: dict
) -> list[Option]:
    """The versions that fit all they said. `search` has the restaurant and the limits."""
    options, words = versions_of(db, profile, name, search), plain_words(text)
    if options and BEST.search(words):
        return rank(options)[:1]
    if options and FASTEST.search(words):
        fastest = min(option.eta_minutes for option in options)
        options = [option for option in options if option.eta_minutes == fastest]
    dishes = [
        Shown(
            option.dish.id,
            option.dish.name,
            option.restaurant.name,
            option.dish.price,
            option.dish.spice_level,
        )
        for option in options
    ]
    kept = {dish.dish_id for dish in narrow(dishes, words, read(text, menu))}
    return [option for option in options if option.dish.id in kept]


def let_them_choose(profile: Profile, name: str, options: list[Option], search: dict) -> Find:
    """At most three versions: the best rated, the cheapest and the fastest, with their price and
    spice. "Show more" has the others."""
    picks = pick_versions(options, Wishes(query=base_name(name)))
    answer = show_picks(profile, picks, options[0].restaurant).model_dump(mode="json")
    return Find({**search, "query": base_name(name).lower()}, answer=answer)
