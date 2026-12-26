"""The two pages after log in: what a person ordered before, and up to three dishes picked for
them. Everything comes from their own orders, the clock and the ranking. No AI is asked."""

from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import select

from app.db.models import ApiToken, Dish, Order, Profile, Restaurant
from app.db.session import transaction
from app.policy.day_parts import INDIA, part_of_day
from app.policy.location import CITY_POINTS
from app.policy.safety import base_name
from app.policy.wishes import Wishes
from app.services.cart import add_to_cart, remember_allergies
from app.services.menu_pages import first_page
from app.services.orders import cancel_order, place_order
from app.services.previews import preview_order
from app.services.sample_orders import add_sample_orders
from app.services.search import search_restaurants
from app.services.tokens import hash_token
from tests.helpers import eval_token, new_browser, person, set_up

TODAY = datetime.now(INDIA).replace(minute=0, second=0, microsecond=0)

# In Bengaluru
DOSA_LARGE, DOSA_REGULAR = "D2118", "D2113"  # Masala Dosa at Sweet Corner 85
DOSA_ELSEWHERE = "D0008"  # Masala Dosa at Chaat Hub 1
KADAI_PANEER = "D1815"
PANI_PURI = "D2721"
NOODLES = "D0472"
GULAB_JAMUN = "D0751"


def at(hour, minute=0, days_ago=0) -> datetime:
    """A time of day in India."""
    return TODAY.replace(hour=hour, minute=minute) - timedelta(days=days_ago)


def priya(db):
    return person(db, diet="veg", allergens=["peanut"], budget=500)


def order(db, user_id, *dish_ids, when=None) -> Order:
    """A delivered order. Without `when`: yesterday at 1 PM, for lunch."""
    for dish_id in dish_ids:
        add_to_cart(db, user_id, dish_id)
    preview = preview_order(db, user_id, "contract")
    placed = place_order(db, user_id, preview.confirmation_id, "contract")
    row = db.get(Order, UUID(placed.order_id))
    row.placed_at = when or at(13, days_ago=1)
    db.flush()
    return row


def page(db, user_id, now=None):
    db.expire_all()
    return first_page(db, db.get(Profile, user_id), now or at(20))


def picked(db, user_id, now=None) -> list[str]:
    return [base_name(dish.name) for dish in page(db, user_id, now).picks.dishes]


def ids(dishes) -> list[str]:
    return [dish.dish_id for dish in dishes]


def different_dishes(db, count: int) -> list[str]:
    """Dishes with different names that anyone can order in Bengaluru."""
    query = db.query(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    query = query.filter(Restaurant.city == "Bengaluru", Restaurant.is_open, Dish.available)
    found = {}
    for dish in query.order_by(Dish.id):
        found.setdefault(base_name(dish.name), dish.id)
    return list(found.values())[:count]


# 1. Priya with the sample orders


@pytest.mark.parametrize(
    "hour, minute, names, reason",
    [
        (
            10,
            30,
            ["Idli Sambar", "Medu Vada", "Mysore Masala Dosa"],
            "For breakfast, based on your South Indian orders.",
        ),
        (
            13,
            0,
            ["Paneer Butter Masala", "Schezwan Fried Rice", "Jeera Rice"],
            "For lunch, based on your North Indian and Chinese orders.",
        ),
        (
            20,
            0,
            ["Paneer Butter Masala", "Schezwan Fried Rice", "Jeera Rice"],
            "For dinner, based on your North Indian and Chinese orders.",
        ),
        (
            17,
            0,
            ["Pav Bhaji", "Idli Sambar", "Medu Vada"],
            "For this evening, based on your Street Food and South Indian orders.",
        ),
        (
            22,
            0,
            ["Rasmalai", "Fruit Custard", "Idli Sambar"],
            "For tonight, based on your Desserts and South Indian orders.",
        ),
    ],
)
def test_priya_at_five_times_of_the_day(db, hour, minute, names, reason):
    user_id = priya(db)
    add_sample_orders(db, db.get(Profile, user_id))
    now = at(hour, minute)
    assert picked(db, user_id, now) == names
    picks = page(db, user_id, now).picks
    assert (picks.title, picks.reason) == ("You might like", reason)
    assert picks.note.startswith("No listed peanut.")


def test_priya_s_first_page(db):
    user_id = priya(db)
    add_sample_orders(db, db.get(Profile, user_id))
    ordered = page(db, user_id).ordered
    assert ids(ordered.usuals) == [DOSA_LARGE, KADAI_PANEER]
    assert ids(ordered.order_again) == [PANI_PURI, NOODLES]
    assert ordered.has_more  # Gulab Jamun


# 2. Never a dish that was ordered before


def test_a_dish_once_ordered_is_never_picked_from_any_restaurant(db):
    user_id = person(db)
    for _ in range(4):
        dish = page(db, user_id).picks.dishes[0]
        order(db, user_id, dish.dish_id)
        for hour in (9, 13, 17, 20, 23):
            assert base_name(dish.name) not in picked(db, user_id, at(hour))


def test_a_dish_on_its_way_is_not_picked_either(db):
    user_id = person(db)
    now = datetime.now(UTC)
    first = page(db, user_id, now).picks.dishes[0]
    order(db, user_id, first.dish_id, when=now)
    assert base_name(first.name) not in picked(db, user_id, now)
    ordered = page(db, user_id, now).ordered
    assert (ordered.usuals, ordered.order_again) == ([], [])


# 3 and 4. What was ordered before


def test_at_most_two_usuals_and_two_dishes_ordered_once(db):
    user_id = person(db)
    dishes = different_dishes(db, 10)
    for number, dish_id in enumerate(dishes[:5]):
        order(db, user_id, dish_id, when=at(13, days_ago=20 + number))
        order(db, user_id, dish_id, when=at(13, days_ago=10 + number))
    for number, dish_id in enumerate(dishes[5:]):
        order(db, user_id, dish_id, when=at(13, days_ago=2 + number))
    ordered = page(db, user_id).ordered
    assert ids(ordered.usuals) == dishes[:2]  # all twice, so the newest
    assert ids(ordered.order_again) == dishes[5:7]
    assert ordered.has_more


def test_most_orders_comes_before_the_newest(db):
    user_id = person(db)
    for days_ago in (30, 29, 28):
        order(db, user_id, KADAI_PANEER, when=at(13, days_ago=days_ago))
    for days_ago in (3, 2):
        order(db, user_id, NOODLES, when=at(13, days_ago=days_ago))
    ordered = page(db, user_id).ordered
    assert ids(ordered.usuals) == [KADAI_PANEER, NOODLES]
    assert (ordered.order_again, ordered.has_more) == ([], False)


def test_two_sizes_at_one_restaurant_make_a_usual_with_the_last_size(db):
    user_id = person(db)
    order(db, user_id, DOSA_REGULAR, when=at(13, days_ago=5))
    order(db, user_id, DOSA_LARGE, when=at(13, days_ago=2))
    ordered = page(db, user_id).ordered
    assert (ids(ordered.usuals), ordered.order_again) == ([DOSA_LARGE], [])


def test_the_same_dish_at_two_restaurants_is_no_usual(db):
    user_id = person(db)
    order(db, user_id, DOSA_ELSEWHERE, when=at(13, days_ago=5))
    order(db, user_id, DOSA_LARGE, when=at(13, days_ago=2))
    ordered = page(db, user_id).ordered
    assert (ordered.usuals, ids(ordered.order_again)) == ([], [DOSA_LARGE, DOSA_ELSEWHERE])


def test_cancelled_orders_do_not_count(db):
    user_id = person(db)
    waiting = order(db, user_id, KADAI_PANEER, when=datetime.now(UTC))
    cancel_order(db, user_id, str(waiting.id))
    waiting.placed_at = at(20, days_ago=1)
    db.flush()
    first = page(db, user_id)
    assert (first.ordered.usuals, first.ordered.order_again) == ([], [])
    assert first.picks.reason == "For dinner, the best rated that fit your food rules."


def test_orders_to_another_city_are_not_offered(db):
    user_id = person(db)
    order(db, user_id, KADAI_PANEER)
    profile = db.get(Profile, user_id)
    profile.city = "Pune"
    profile.lat, profile.lng = CITY_POINTS["Pune"]
    db.flush()
    ordered = page(db, user_id).ordered
    assert (ordered.usuals, ordered.order_again, ordered.has_more) == ([], [], False)


@pytest.mark.parametrize(
    "model, row_id, change",
    [(Restaurant, "R073", {"is_open": False}), (Dish, KADAI_PANEER, {"available": False})],
)
def test_closed_or_sold_out_is_left_out_and_the_next_one_shows(db, model, row_id, change):
    user_id = person(db)
    for days_ago in (3, 2):
        for dish_id in (KADAI_PANEER, NOODLES):
            order(db, user_id, dish_id, when=at(13, days_ago=days_ago))
    for name, value in change.items():
        setattr(db.get(model, row_id), name, value)
    db.flush()
    ordered = page(db, user_id).ordered
    assert ids(ordered.usuals) == [NOODLES]
    assert ordered.has_more  # the closed one is still in "Your orders"


# 5. A new allergy


@pytest.mark.parametrize("where", ["food rules", "chat"])
def test_a_new_allergy_counts_on_both_pages_at_once(db, where):
    user_id = person(db)
    order(db, user_id, KADAI_PANEER)
    assert ids(page(db, user_id).ordered.order_again) == [KADAI_PANEER]
    with_dairy = [dish for dish in page(db, user_id).picks.dishes if "dairy" in dish.allergens]
    assert with_dairy, "this test needs a pick with dairy"
    if where == "chat":
        remember_allergies(db, user_id, ["dairy"])
    else:
        db.get(Profile, user_id).allergens = ["dairy"]
        db.flush()
    after = page(db, user_id)
    assert (after.ordered.usuals, after.ordered.order_again) == ([], [])
    assert after.picks.dishes
    assert all("dairy" not in dish.allergens for dish in after.picks.dishes)


# 6. The habit before the clock


def test_two_orders_at_dinner_time_decide_what_comes_for_dinner(db):
    user_id = person(db)
    order(db, user_id, DOSA_LARGE, when=at(20, days_ago=1))
    before = page(db, user_id).picks
    assert before.dishes[0].restaurant.cuisine != "South Indian"  # one order is no habit
    order(db, user_id, DOSA_LARGE, when=at(20, 30, days_ago=2))
    picks = page(db, user_id).picks
    assert {dish.restaurant.cuisine for dish in picks.dishes} == {"South Indian"}
    assert picks.reason == "For dinner, based on your South Indian orders."
    # The clock still decides for the rest of the day.
    assert page(db, user_id, at(13)).picks.dishes[0].restaurant.cuisine != "South Indian"


# 7. A new person


def test_a_new_person_gets_picks_and_no_usual(db):
    other = person(db)
    for days_ago in (2, 1):
        order(db, other, KADAI_PANEER, when=at(20, days_ago=days_ago))
    first = page(db, person(db))
    assert (first.ordered.usuals, first.ordered.order_again) == ([], [])
    assert not first.ordered.has_more
    assert len(first.picks.dishes) == 3
    assert first.picks.reason == "For dinner, the best rated that fit your food rules."
    assert first.picks.note is None  # no allergy to say something about


def test_the_example_with_a_shellfish_allergy(db):
    user_id = person(db, allergens=["shellfish"])
    assert picked(db, user_id) == ["Rogan Josh", "Egg Fried Rice", "Paneer Butter Masala"]


# The line under the title must be true


def test_after_one_order(db):
    user_id = priya(db)
    order(db, user_id, KADAI_PANEER)
    assert picked(db, user_id) == ["Paneer Butter Masala", "Schezwan Fried Rice", "Jeera Rice"]
    reason = page(db, user_id).picks.reason
    assert reason == "For dinner, based on your last order and top ratings."
    order(db, user_id, KADAI_PANEER)
    reason = page(db, user_id).picks.reason
    assert reason == "For dinner, based on your orders and top ratings."


def test_one_order_is_not_called_orders(db):
    user_id = priya(db)
    order(db, user_id, DOSA_LARGE)
    reason = page(db, user_id, at(9)).picks.reason
    assert reason == "For breakfast, based on your South Indian order."


def test_an_order_that_changed_nothing_is_not_given_as_the_reason(db):
    user_id = priya(db)
    order(db, user_id, GULAB_JAMUN)
    first = page(db, user_id).picks
    assert "Desserts" not in {dish.restaurant.cuisine for dish in first.dishes}
    assert first.reason == "For dinner, the best rated that fit your food rules."


@pytest.mark.parametrize("rules", [{"budget": 150}, {"diet": "jain"}, {"allergens": ["gluten"]}])
def test_the_picks_fit_the_person_and_the_budget(db, rules):
    user_id = person(db, **rules)
    for hour in (9, 13, 17, 20, 23):
        dishes = page(db, user_id, at(hour)).picks.dishes
        names = [base_name(dish.name) for dish in dishes]
        assert 1 <= len(names) == len(set(names)) <= 3
        assert all(dish.price <= rules.get("budget", dish.price) for dish in dishes)
        for dish in dishes:
            add_to_cart(db, user_id, dish.dish_id, replace_cart=True)  # else it would be refused


def test_nothing_fits_the_budget(db):
    first = page(db, person(db, budget=1))
    assert (first.picks.dishes, first.picks.reason, first.picks.note) == ([], None, None)


@pytest.mark.parametrize(
    "hour, minute, words",
    [
        (4, 59, "For tonight"),
        (5, 0, "For breakfast"),
        (11, 29, "For breakfast"),
        (11, 30, "For lunch"),
        (15, 59, "For lunch"),
        (16, 0, "For this evening"),
        (18, 59, "For this evening"),
        (19, 0, "For dinner"),
        (21, 29, "For dinner"),
        (21, 30, "For tonight"),
        (0, 0, "For tonight"),
    ],
)
def test_the_parts_of_the_day_in_india(hour, minute, words):
    now = at(hour, minute)
    assert part_of_day(now).words == words
    # The same moment, written in another time zone.
    assert part_of_day(now.astimezone(timezone(timedelta(hours=-8)))).words == words


# The demo


def test_each_new_demo_gets_the_sample_orders(seeded):
    browser = new_browser()
    assert browser.post("/api/demo").status_code == 201
    assert set_up(browser, name="Priya", allergies=["peanut"], budget=500).status_code == 201
    orders = browser.get("/api/orders").json()["orders"]
    assert {one["status"] for one in orders} == {"DELIVERED"}
    lines = [(one["items"][0]["name"], one["restaurant_name"]) for one in orders]
    assert {line: lines.count(line) for line in lines} == {
        ("Masala Dosa (Large)", "Sweet Corner 85"): 3,
        ("Kadai Paneer (Regular)", "Tadka Cafe 73"): 2,
        ("Pani Puri (Special)", "Urban Junction 109"): 1,
        ("Veg Hakka Noodles (Regular)", "Royal Co 19"): 1,
        ("Gulab Jamun", "Biryani Express 31"): 1,
    }
    assert (lines[0][0], lines[-1][0]) == ("Pani Puri (Special)", "Gulab Jamun")
    first = browser.get("/api/menu").json()
    assert len(first["ordered"]["usuals"]) == len(first["ordered"]["order_again"]) == 2
    for dish in [*first["ordered"]["usuals"], *first["picks"]["dishes"]]:
        body = {"dish_id": dish["dish_id"], "replace_cart": True}
        assert browser.post("/api/cart/add", json=body).status_code == 200


# 8. Nothing else changes


def test_past_orders_change_no_search(db):
    new, known = person(db), person(db)
    for dish_id in (KADAI_PANEER, KADAI_PANEER, DOSA_LARGE):
        order(db, known, dish_id)
    for wishes in (Wishes(), Wishes(query="dosa"), Wishes(cuisine="North Indian", max_price=300)):
        answers = [search_restaurants(db, db.get(Profile, one), wishes) for one in (new, known)]
        assert answers[0] == answers[1]


def test_a_test_token_gets_no_sample_orders(seeded):
    token = eval_token(diet="veg", allergens=["peanut"], budget=500)
    with transaction() as db:
        user_id = db.scalar(select(ApiToken.user_id).filter_by(token_hash=hash_token(token)))
        assert db.scalars(select(Order).filter_by(user_id=user_id)).all() == []
