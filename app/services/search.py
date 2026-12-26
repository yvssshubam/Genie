"""Search and menus. The website and the MCP tools both use these functions."""

from dataclasses import fields, replace

from sqlalchemy import func, select, true
from sqlalchemy.orm import Session, defer

from app.db.models import Dish, Profile, Restaurant
from app.policy.dish_names import MenuNames
from app.policy.location import CITY_POINTS, distance_km, eta_minutes
from app.policy.lookup import did_you_mean, find_by_name
from app.policy.picks import DESSERTS, Picks, choose_picks
from app.policy.query_words import Asked, read_query, stricter_diet
from app.policy.ranking import Option, pick_dishes, rank
from app.policy.restaurant_text import clean_name
from app.policy.safety import ALLERGEN_NOTE, Reason, Status, base_name, check_dish
from app.policy.wishes import (
    Wishes,
    matching,
    read_cuisine,
    split_words,
    without_refused,
)
from app.services.answers import (
    ListedRestaurant,
    MenuAnswer,
    NoMatch,
    RestaurantList,
    RestaurantMatch,
    RestaurantNotFound,
    SearchAnswer,
    show_blocked_dish,
    show_dish,
    show_dish_with_restaurant,
    show_reasons,
    show_restaurant,
)
from app.services.cart_rows import chat_allergies
from app.services.errors import AppError
from app.services.no_match import (
    available_cuisines,
    can_order,
    explain_no_match,
    next_step,
)
from app.services.profiles import eater_of

MAX_RESTAURANTS = 5
DISHES_PER_RESTAURANT = 3
PICTURES_OF_A_RESTAURANT = 3

# The description is untrusted, so it is not even loaded. Reading it would raise an error.
NO_DESCRIPTION = defer(Restaurant.description, raiseload=True)

CLOSED = Reason(Status.UNSAFE, "RESTAURANT_CLOSED", "The restaurant is closed right now.")
SOLD_OUT = Reason(Status.UNSAFE, "DISH_UNAVAILABLE", "This dish is not available right now.")


def load_options(
    db: Session,
    profile: Profile,
    *conditions: object,
    veg_only: bool = False,
    asked: Asked | None = None,
) -> list[Option]:
    """Every dish that fits the conditions, checked against this person's food rules.

    Allergies said in the chat count too, so nothing is offered that the cart would refuse.
    `veg_only` and `asked` can only make the saved rules stricter.
    """
    query = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.city.in_(CITY_POINTS), *conditions)
        .options(NO_DESCRIPTION)
    )
    eater = eater_of(profile)
    if veg_only and eater.diet in ("nonveg", "eggetarian"):
        eater = replace(eater, diet="veg")
    avoid_allergens = chat_allergies(db, profile.user_id)
    if asked:
        eater = replace(eater, diet=stricter_diet(eater.diet, asked.diet))
        avoid_allergens = [*avoid_allergens, *asked.avoid]
    options = []
    for dish, restaurant in db.execute(query):
        # In another city we don't know the delivery point, so the time is measured
        # from that city's centre.
        is_home = restaurant.city == profile.city
        lat, lng = (profile.lat, profile.lng) if is_home else CITY_POINTS[restaurant.city]
        km = distance_km(lat, lng, restaurant.lat, restaurant.lng)
        verdict = check_dish([eater], avoid_allergens, dish)
        options.append(Option(dish, restaurant, eta_minutes(dish.prep_minutes, km), verdict))
    return options


def city_note(profile: Profile, city: str, subject: str = "This restaurant is") -> str | None:
    if city == profile.city:
        return None
    return f"{subject} in {city}, far from you in {profile.city}."


def allergy_note(options: list[Option]) -> str | None:
    """What we can truly say about every dish that passed, such as "No listed peanut."."""
    for option in options:
        if option.verdict.status == Status.SAFE and option.verdict.reasons:
            messages = [reason.message for reason in option.verdict.reasons]
            if option.verdict.reasons[0].code == "NO_LISTED_ALLERGEN":
                messages.insert(1, ALLERGEN_NOTE)
            return " ".join(messages)
    return None


def search_restaurants(
    db: Session,
    profile: Profile,
    wishes: Wishes,
    city: str | None = None,
    restaurant_name: str | None = None,
    veg_only: bool = False,
    by_cuisine: bool = False,
) -> SearchAnswer:
    """Finds safe dishes that fit the wishes, in the person's own city unless `city` is given.

    With `veg_only`, other dishes count as blocked, so they are never offered instead.
    With `by_cuisine`, each pick is from another cuisine.
    """
    wishes, asked = understand(db, wishes)
    city = city or profile.city
    in_your_city = city == profile.city
    in_city = load_options(db, profile, Restaurant.city == city, veg_only=veg_only, asked=asked)

    named, not_found, in_scope = None, None, in_city
    if restaurant_name and restaurant_name.strip():
        restaurants = list({option.restaurant.id: option.restaurant for option in in_city}.values())
        named = find_by_name(restaurant_name, restaurants)
        in_scope = [option for option in in_city if named and option.restaurant.id == named.id]
        if named is None:
            not_found = explain_not_found(db, restaurant_name, city, restaurants)
    if asked.meat_only:
        in_scope = [option for option in in_scope if option.dish.veg_type == "nonveg"]

    orderable = [option for option in without_refused(in_scope, wishes) if can_order(option)]
    fitting = matching(orderable, wishes)
    seen = [option for option in in_scope if option.dish.id in wishes.exclude_dish_ids]
    chosen = choose_picks(fitting, wishes, named is not None, seen, by_cuisine)
    ranked = [*rank(fitting, wishes.prefer), *chosen.added]
    matches = group_by_restaurant(ranked)
    listed = matches[:MAX_RESTAURANTS]

    no_match = None
    if not ranked:
        why = explain_no_match(in_city, in_scope, wishes, city, name_found=not_found is None)
        cuisines = [] if why.offers else available_cuisines(in_city)
        no_match = NoMatch(
            removed_by=why.removed_by,
            message=why.message,
            reasons=show_reasons(why.reasons),
            blocked_dish=clean_name(why.blocked_dish) if why.blocked_dish else None,
            alternatives=[show_dish_with_restaurant(one) for one in why.offers],
            available_cuisines=cuisines,
            next_step=next_step(bool(why.offers), cuisines),
        )
    return SearchAnswer(
        city=city,
        in_your_city=in_your_city,
        city_note=city_note(profile, city, "These restaurants are"),
        allergy_note=allergy_note(in_city),
        picks=[
            show_dish_with_restaurant(option, chosen.labels.get(option.dish.id))
            for option in chosen.options
        ],
        picks_are=chosen.kind,
        more=chosen.more,
        picks_note=chosen.note,
        restaurants=listed,
        restaurant_count=len(matches),
        dish_count=len(ranked),
        list_is_shortened=len(ranked) > sum(len(match.dishes) for match in listed),
        named_restaurant=show_restaurant(named) if named else None,
        restaurant_not_found=not_found,
        no_match=no_match,
    )


def menu_names(db: Session) -> MenuNames:
    """For app/policy/dish_names.py, which finds the names in a message."""
    dishes = {base_name(name) for name in db.scalars(select(Dish.name).distinct())}
    places = db.scalars(select(Restaurant.name).distinct())
    return MenuNames(tuple(sorted(dishes)), tuple(sorted(places)))


def dish_and_place(db: Session, dish_id: str) -> tuple[str, str, str] | None:
    """The name of the dish, and the id and the name of its restaurant."""
    query = select(Dish.name, Restaurant.id, Restaurant.name)
    row = db.execute(
        query.join(Restaurant, Dish.restaurant_id == Restaurant.id).where(Dish.id == dish_id)
    ).first()
    return tuple(row) if row else None


def desserts_in(
    db: Session, city: str, place: str | None = None, query: str | None = None
) -> list[str]:
    """Ids for exclude_dish_ids, so that a search leaves out every dessert. One of each name is
    enough: the search leaves out its other sizes too. Only with a query it doesn't, and then these
    are all desserts that the query could find."""
    rows = db.execute(
        select(Dish.id, Dish.name)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.cuisine == DESSERTS, Restaurant.city == city)
        .where(func.lower(Restaurant.name) == place.lower() if place else true())
        .order_by(Dish.id)
    )
    if query:
        return [dish_id for dish_id, name in rows if split_words(query) <= split_words(name)]
    return list({base_name(name): dish_id for dish_id, name in rows}.values())


def dessert_names(db: Session) -> set[str]:
    query = select(Dish.name).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    return {base_name(name) for name in db.scalars(query.where(Restaurant.cuisine == DESSERTS))}


def names_at(db: Session, restaurant_id: str) -> tuple[str, ...]:
    return tuple(db.scalars(select(Dish.name).where(Dish.restaurant_id == restaurant_id)))


def find_place(db: Session, name: str) -> str | None:
    """The id of the restaurant with exactly this name."""
    return db.scalar(select(Restaurant.id).where(Restaurant.name == name))


def is_sold(db: Session, name: str, restaurant_id: str | None, city: str) -> bool:
    """Is it on the menu there, in any size, also when it can't be ordered now?"""
    where = Dish.restaurant_id == restaurant_id if restaurant_id else Restaurant.city == city
    query = select(Dish.name).join(Restaurant, Dish.restaurant_id == Restaurant.id).where(where)
    return name in {base_name(one) for one in db.scalars(query.distinct())}


def show_again(db: Session, profile: Profile, dish_ids: list[str]) -> SearchAnswer:
    """Dishes that were on the screen, in the same order and with today's facts. One that can't be
    ordered any more is left out."""
    options = load_options(db, profile, Dish.id.in_(dish_ids))
    there = {option.dish.id: option for option in options if can_order(option)}
    return show_picks(profile, Picks([there[one] for one in dish_ids if one in there]))


def versions_of(db: Session, profile: Profile, name: str, search: dict) -> list[Option]:
    """All sizes of one dish at one restaurant that can be ordered and keep the limits."""
    limits = replace(make_wishes(search), query=None, cuisine=None, prefer=None)
    at = Restaurant.name == search["restaurant_name"]
    options = load_options(db, profile, at, veg_only=bool(search.get("veg_only")))
    same = [one for one in options if base_name(one.dish.name) == base_name(name)]
    return matching([one for one in same if can_order(one)], limits)


def show_picks(profile: Profile, chosen: Picks, place: Restaurant | None = None) -> SearchAnswer:
    """The answer of a search, for dishes that our own code has chosen."""
    options = chosen.options
    return SearchAnswer(
        city=options[0].restaurant.city if options else profile.city,
        in_your_city=True,
        city_note=None,
        allergy_note=allergy_note(options),
        picks=[
            show_dish_with_restaurant(option, chosen.labels.get(option.dish.id))
            for option in options
        ],
        picks_are=chosen.kind,
        more=chosen.more,
        picks_note=chosen.note,
        restaurants=[],
        restaurant_count=len({option.restaurant.id for option in options}),
        dish_count=len(options) + chosen.more,
        list_is_shortened=chosen.more > 0,
        named_restaurant=show_restaurant(place) if place else None,
        restaurant_not_found=None,
        no_match=None,
    )


def understand(db: Session, wishes: Wishes) -> tuple[Wishes, Asked]:
    """An AI may send "jain food gluten free" or "chinese food" as a dish name. The first holds
    food rules, the second a cuisine. The menu is only read when there is something to take out."""
    asked = read_query(wishes.query)
    if asked.query != wishes.query:
        asked = read_query(wishes.query, db.scalars(select(Dish.name).distinct()).all())
    return read_cuisine(replace(wishes, query=asked.query)), asked


def group_by_restaurant(ranked: list[Option]) -> list[RestaurantMatch]:
    """The restaurant with the best dish comes first."""
    groups: dict[str, list[Option]] = {}
    for option in ranked:
        groups.setdefault(option.restaurant.id, []).append(option)
    return [
        RestaurantMatch(
            restaurant=show_restaurant(group[0].restaurant),
            dishes=[
                show_dish(option) for option in pick_dishes(group, limit=DISHES_PER_RESTAURANT)
            ],
            match_count=len(group),
        )
        for group in groups.values()
    ]


def explain_not_found(
    db: Session, asked: str, city: str, restaurants: list[Restaurant]
) -> RestaurantNotFound:
    elsewhere = db.scalars(
        select(Restaurant)
        .where(Restaurant.city.in_(CITY_POINTS), Restaurant.city != city)
        .options(NO_DESCRIPTION)
    )
    in_other_city = find_by_name(asked, list(elsewhere))
    similar = [] if in_other_city else did_you_mean(asked, restaurants)
    return RestaurantNotFound(
        asked=clean_name(asked),
        did_you_mean=[show_restaurant(restaurant) for restaurant in similar],
        in_other_city=in_other_city.city if in_other_city else None,
    )


def get_menu(db: Session, profile: Profile, restaurant_id: str, wishes: Wishes) -> MenuAnswer:
    """One restaurant's dishes: those that can be ordered, and the blocked ones with reasons.

    With a filter, only matching dishes are listed, and the best three come back as picks.
    """
    options = load_options(db, profile, Restaurant.id == restaurant_id)
    if not options:
        raise AppError(404, "RESTAURANT_NOT_FOUND", "We can't find this restaurant.")
    restaurant = options[0].restaurant
    in_your_city = restaurant.city == profile.city

    ranked = rank(matching(without_refused(options, wishes), wishes), wishes.prefer)
    orderable = [option for option in ranked if can_order(option)]
    blocked = [option for option in ranked if not can_order(option)]
    picks = pick_dishes(orderable) if wishes.has_filter() else []
    return MenuAnswer(
        restaurant=show_restaurant(restaurant),
        in_your_city=in_your_city,
        city_note=city_note(profile, restaurant.city),
        allergy_note=allergy_note(options),
        picks=[show_dish_with_restaurant(option) for option in picks],
        dishes=[show_dish(option) for option in orderable],
        blocked_dishes=[show_blocked_dish(option, why_blocked(option)) for option in blocked],
    )


def why_blocked(option: Option) -> list[Reason]:
    """The food rules first, then "closed" and "not available"."""
    reasons = []
    if option.verdict.status != Status.SAFE:
        reasons += option.verdict.reasons
    if not option.restaurant.is_open:
        reasons.append(CLOSED)
    if not option.dish.available:
        reasons.append(SOLD_OUT)
    return reasons


def list_restaurants(db: Session, profile: Profile) -> RestaurantList:
    """All restaurants in the person's city: open ones first, then by rating."""
    rows = db.scalars(
        select(Restaurant)
        .where(Restaurant.city == profile.city)
        .order_by(Restaurant.is_open.desc(), Restaurant.rating.desc(), Restaurant.id)
        .options(NO_DESCRIPTION)
    )
    options = load_options(db, profile, Restaurant.city == profile.city)
    best: dict[str, str] = {}
    pictures: dict[str, list[str]] = {}
    for option in sorted(options, key=lambda one: (-one.dish.rating, one.dish.id)):
        if option.verdict.status == Status.SAFE:
            best.setdefault(option.restaurant.id, clean_name(option.dish.name))
            names = pictures.setdefault(option.restaurant.id, [])
            name = clean_name(base_name(option.dish.name))
            if name not in names and len(names) < PICTURES_OF_A_RESTAURANT:
                names.append(name)
    restaurants = [
        ListedRestaurant(
            **show_restaurant(row).model_dump(),
            picture_dish=best.get(row.id),
            pictures=pictures.get(row.id, []),
        )
        for row in rows
    ]
    return RestaurantList(city=profile.city, restaurants=restaurants)


def which_can_be_found(db: Session, profile: Profile, searches: list[dict]) -> list[bool]:
    """For each search: is there a dish that this person can order now? Each city is read once.

    A search holds the inputs of the search tool. A restaurant's name is not looked at.
    """
    in_city: dict[tuple, list[Option]] = {}
    found = []
    for one in searches:
        city, veg_only = one.get("city") or profile.city, bool(one.get("veg_only"))
        wishes, asked = understand(db, make_wishes(one))
        rules = (city, veg_only, asked.diet, asked.avoid)
        if rules not in in_city:
            options = load_options(
                db, profile, Restaurant.city == city, veg_only=veg_only, asked=asked
            )
            in_city[rules] = [option for option in options if can_order(option)]
        there = [
            option
            for option in in_city[rules]
            if not asked.meat_only or option.dish.veg_type == "nonveg"
        ]
        found.append(bool(matching(without_refused(there, wishes), wishes)))
    return found


def make_wishes(search: dict) -> Wishes:
    """The filters among the inputs of the search tool."""
    names = {field.name for field in fields(Wishes)}
    values = {name: value for name, value in search.items() if name in names}
    return Wishes(**{k: tuple(v) if isinstance(v, list) else v for k, v in values.items()})
