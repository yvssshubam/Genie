""" "Your usual": only from a person's own delivered orders, and every dish is checked again."""

from datetime import timedelta
from uuid import UUID

import pytest

from app.db.models import Dish, Order, Profile, Restaurant
from app.policy.location import CITY_POINTS
from app.services.accounts import create_demo_user
from app.services.cart import add_to_cart, view_cart
from app.services.menu_pages import first_page
from app.services.orders import cancel_order, list_orders, place_order
from app.services.previews import preview_order
from app.services.sample_orders import add_sample_orders
from tests.helpers import new_browser, person, set_up

# At Chaat Hub 1, Bengaluru: a dish without a size in its name.
DOSA = "D0001"


def dishes_named(db, name, restaurant_id=None, city="Bengaluru"):
    query = db.query(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    query = query.filter(Restaurant.city == city, Restaurant.is_open, Dish.available)
    rows = query.order_by(Dish.id).all()
    named = [one for one in rows if one.name == name or one.name.startswith(f"{name} (")]
    return [one for one in named if restaurant_id in (None, one.restaurant_id)]


def order(db, user_id, *dish_ids, days_ago=1, mode="contract") -> UUID:
    """One delivered order, some days ago."""
    for dish_id in dish_ids:
        add_to_cart(db, user_id, dish_id)
    preview = preview_order(db, user_id, mode)
    placed = place_order(db, user_id, preview.confirmation_id, mode)
    row = db.get(Order, UUID(placed.order_id))
    row.placed_at -= timedelta(days=days_ago)
    db.flush()
    return row.id


def usuals(db, user_id):
    db.expire_all()
    return first_page(db, db.get(Profile, user_id)).usuals


def ids(found) -> list[str]:
    return [dish.dish_id for dish in found.dishes]


def two_versions(db) -> tuple[Dish, Dish]:
    """Two sizes of one dish at one restaurant."""
    for restaurant in db.query(Restaurant).filter_by(city="Bengaluru", is_open=True):
        found = dishes_named(db, "Masala Dosa", restaurant.id)
        if len(found) >= 2:
            return found[0], found[1]
    pytest.fail("no restaurant has two sizes of Masala Dosa")


def test_no_past_orders_means_no_usual(db):
    assert usuals(db, person(db)) is None


def test_one_order_is_only_the_last_time(db):
    user_id = person(db)
    order(db, user_id, DOSA)
    found = usuals(db, user_id)
    assert (found.kind, ids(found), found.message) == ("last_time", [DOSA], None)


def test_two_orders_make_a_usual(db):
    user_id = person(db, allergens=["peanut"])
    order(db, user_id, DOSA, days_ago=5)
    order(db, user_id, DOSA, days_ago=2)
    found = usuals(db, user_id)
    assert (found.kind, ids(found)) == ("usual", [DOSA])
    assert found.allergy_note.startswith("No listed peanut.")


def test_two_sizes_at_one_restaurant_count_together_and_the_last_one_is_offered(db):
    small, large = two_versions(db)
    user_id = person(db)
    order(db, user_id, small.id, days_ago=5)
    order(db, user_id, large.id, days_ago=2)
    found = usuals(db, user_id)
    assert (found.kind, ids(found)) == ("usual", [large.id])


def test_two_sizes_in_one_order_are_one_order(db):
    small, large = two_versions(db)
    user_id = person(db)
    order(db, user_id, small.id, large.id)
    assert usuals(db, user_id).kind == "last_time"


def test_the_same_dish_at_two_restaurants_is_not_a_usual(db):
    dishes = {one.restaurant_id: one for one in dishes_named(db, "Masala Dosa")}
    first, second = list(dishes.values())[:2]
    user_id = person(db)
    order(db, user_id, first.id, days_ago=5)
    order(db, user_id, second.id, days_ago=2)
    found = usuals(db, user_id)
    assert (found.kind, ids(found)) == ("last_time", [second.id])


def test_most_orders_wins_and_then_the_newest(db):
    user_id = person(db)
    for days_ago in (20, 19, 18):
        order(db, user_id, "D0010", days_ago=days_ago)
    order(db, user_id, DOSA, days_ago=5)
    order(db, user_id, DOSA, days_ago=4)
    order(db, user_id, dishes_named(db, "Kadai Paneer")[0].id, days_ago=1)
    found = usuals(db, user_id)
    assert (found.kind, ids(found)) == ("usual", ["D0010", DOSA])  # and not the dish of one order


def test_cancelled_and_not_yet_delivered_orders_do_not_count(db):
    user_id = person(db)
    order(db, user_id, DOSA, days_ago=3)
    still_cooking = order(db, user_id, DOSA, days_ago=0)
    assert usuals(db, user_id).kind == "last_time"
    cancel_order(db, user_id, str(still_cooking))
    db.get(Order, still_cooking).placed_at -= timedelta(days=1)
    db.flush()
    assert usuals(db, user_id).kind == "last_time"


def test_another_person_s_orders_are_never_used(db):
    other = person(db)
    order(db, other, DOSA, days_ago=5)
    order(db, other, DOSA, days_ago=2)
    assert usuals(db, person(db)) is None


def test_a_new_allergy_takes_the_usual_away_and_says_why(db):
    peanut = next(
        one
        for name in ("Lemon Rice", "Peanut Chikki")
        for one in dishes_named(db, name)
        if "peanut" in one.allergens
    )
    user_id = person(db)
    order(db, user_id, peanut.id, days_ago=5)
    order(db, user_id, peanut.id, days_ago=2)
    assert ids(usuals(db, user_id)) == [peanut.id]
    profile = db.get(Profile, user_id)
    profile.allergens = ["peanut"]
    profile.version += 1
    db.flush()
    found = usuals(db, user_id)
    assert peanut.id not in ids(found)
    assert "has peanut" in found.message
    assert all("peanut" not in db.get(Dish, one).allergens for one in ids(found))


@pytest.mark.parametrize(
    "model, change, word",
    [(Restaurant, {"is_open": False}, "closed"), (Dish, {"available": False}, "not available")],
)
def test_closed_or_sold_out_is_said_and_another_place_is_offered(db, model, change, word):
    dish = dishes_named(db, "Masala Dosa")[0]
    user_id = person(db)
    order(db, user_id, dish.id, days_ago=5)
    order(db, user_id, dish.id, days_ago=2)
    row = db.get(model, dish.restaurant_id if model is Restaurant else dish.id)
    for name, value in change.items():
        setattr(row, name, value)
    db.flush()
    found = usuals(db, user_id)
    assert word in found.message and dish.id not in ids(found)
    assert all(one.name.startswith("Masala Dosa") for one in found.dishes)


def move(db, user_id, city):
    profile = db.get(Profile, user_id)
    profile.city = city
    profile.lat, profile.lng = CITY_POINTS[city]
    profile.version += 1
    db.flush()


def test_after_a_move_the_same_dish_comes_from_the_new_city(db):
    user_id = person(db, city="Hyderabad")
    old = dishes_named(db, "Masala Dosa", city="Hyderabad")[0]
    order(db, user_id, old.id, days_ago=5)
    order(db, user_id, old.id, days_ago=2)
    move(db, user_id, "Pune")
    found = usuals(db, user_id)
    assert found.dishes, "Pune has a Masala Dosa"
    assert "different restaurant" in found.message
    for dish in found.dishes:
        row = db.get(Dish, dish.dish_id)
        assert db.get(Restaurant, row.restaurant_id).city == "Pune"


def test_after_a_move_without_that_dish_we_say_so(db):
    user_id = person(db, city="Hyderabad")
    old = dishes_named(db, "Masala Dosa", city="Hyderabad")[0]
    order(db, user_id, old.id, days_ago=5)
    order(db, user_id, old.id, days_ago=2)
    move(db, user_id, "Pune")
    for one in dishes_named(db, "Masala Dosa", city="Pune"):
        one.available = False
    db.flush()
    found = usuals(db, user_id)
    assert found.dishes == [] and "Pune" in found.message


def test_nothing_is_added_to_the_cart(db):
    user_id = person(db)
    order(db, user_id, DOSA)
    usuals(db, user_id)
    assert view_cart(db, user_id).items == []


# The sample orders of "Try the demo"


def new_demo(**rules):
    browser = new_browser()
    assert browser.post("/api/demo").status_code == 201
    assert set_up(browser, name="Priya", **rules).status_code == 201
    return browser


@pytest.mark.parametrize(
    "rules",
    [{"allergies": ["peanut"], "budget": 500}, {"diet": "jain"}, {"city": "Pune", "budget": 200}],
)
def test_the_demo_has_a_usual_that_fits_its_food_rules(seeded, rules):
    browser = new_demo(**rules)
    found = browser.get("/api/menu").json()["usuals"]
    assert found["kind"] == "usual" and found["message"] is None
    assert 1 <= len(found["dishes"]) <= 2
    orders = browser.get("/api/orders").json()["orders"]
    assert {one["status"] for one in orders} == {"DELIVERED"} and len(orders) <= 8
    dish = found["dishes"][0]
    assert browser.post("/api/cart/add", json={"dish_id": dish["dish_id"]}).status_code == 200


def test_the_demo_starts_with_an_empty_cart_and_no_order_on_its_way(seeded):
    browser = new_demo()
    assert browser.get("/api/cart").json()["items"] == []
    assert not any(one["can_cancel"] for one in browser.get("/api/orders").json()["orders"])


def test_only_the_demo_gets_sample_orders(browser):
    assert browser.get("/api/orders").json()["orders"] == []
    assert browser.get("/api/menu").json()["usuals"] is None


def test_no_sample_orders_when_nothing_fits(db):
    user_id = create_demo_user(db)
    lat, lng = CITY_POINTS["Pune"]
    profile = Profile(
        user_id=user_id,
        version=1,
        diet="veg",
        allergens=[],
        other_allergies=[],
        budget=1,
        city="Pune",
        lat=lat,
        lng=lng,
        location_source="default",
    )
    db.add(profile)
    db.flush()
    add_sample_orders(db, profile)
    assert list_orders(db, user_id).orders == []
