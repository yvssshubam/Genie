"""The open menu of the website: the first page, and one page for each cuisine. They only read,
and they use the same checks as the search."""

import pytest
from sqlalchemy import func, select

from app.db.models import Conversation, Dish, Restaurant
from app.db.session import transaction
from app.policy.restaurant_text import CUISINES
from app.policy.safety import base_name
from app.services.cart import remember_allergies
from tests.helpers import changed, new_browser, set_up, sign_up, user_id_of


def visitor(**profile):
    browser = new_browser()
    sign_up(browser)
    assert set_up(browser, **profile).status_code == 201
    return browser


def first_page(browser) -> dict:
    answer = browser.get("/api/menu")
    assert answer.status_code == 200, answer.text
    return answer.json()


def cuisine_page(browser, cuisine: str) -> dict:
    answer = browser.get("/api/menu/cuisine", params={"name": cuisine})
    assert answer.status_code == 200, answer.text
    return answer.json()


def orderable_dishes(browser) -> list[dict]:
    """Every dish that this person can order, read from the menus."""
    dishes = []
    for one in browser.get("/api/restaurants").json()["restaurants"]:
        menu = browser.get(f"/api/restaurants/{one['restaurant_id']}/menu").json()
        dishes += [dish | {"cuisine": one["cuisine"]} for dish in menu["dishes"]]
    return dishes


RULES = [
    {},
    {"diet": "jain"},
    {"diet": "nonveg", "allergies": ["dairy", "gluten"]},
    {"diet": "veg", "allergies": ["peanut"], "city": "Pune"},
]


@pytest.mark.parametrize("rules", RULES)
def test_six_dishes_that_fit_with_their_true_lowest_price(seeded, rules):
    browser = visitor(**rules)
    can_order = orderable_dishes(browser)
    dishes = first_page(browser)["dishes"]
    assert len(dishes) == 6
    assert len({dish["name"] for dish in dishes}) == 6
    for dish in dishes:
        prices = [one["price"] for one in can_order if base_name(one["name"]) == dish["name"]]
        assert prices and dish["from_price"] == min(prices)


@pytest.mark.parametrize("rules", RULES)
def test_every_bookmark_has_a_dish_and_no_cuisine_is_missing(seeded, rules):
    browser = visitor(**rules)
    can_order = orderable_dishes(browser)
    cuisines = first_page(browser)["cuisines"]
    assert set(cuisines) == {one["cuisine"] for one in can_order}
    for cuisine in cuisines:
        page = cuisine_page(browser, cuisine)
        assert page["best"]["restaurant"]["cuisine"] == cuisine
        assert page["best"]["dish_id"] in {one["dish_id"] for one in can_order}
        names = [dish["name"] for dish in page["dishes"]]
        assert len(names) == len(set(names))
        assert base_name(page["best"]["name"]) not in names
        # All of them, each with its true lowest price.
        everything = [one for one in can_order if one["cuisine"] == cuisine]
        assert {*names, base_name(page["best"]["name"])} == {
            base_name(one["name"]) for one in everything
        }
        for dish in page["dishes"]:
            prices = [one["price"] for one in everything if base_name(one["name"]) == dish["name"]]
            assert dish["from_price"] == min(prices)


def test_the_best_dish_is_the_one_that_the_search_finds_first(seeded):
    browser = visitor(allergies=["peanut"])
    found = browser.get("/api/search", params={"query": "South Indian"}).json()
    page = cuisine_page(browser, "South Indian")
    assert page["best"]["dish_id"] == found["picks"][0]["dish_id"]
    assert page["note"].startswith("No listed peanut.")


def test_an_allergy_said_in_the_chat_counts_too(seeded):
    browser = visitor()
    with transaction() as db:
        remember_allergies(db, user_id_of(browser), ["dairy"])
    can_order = {base_name(one["name"]) for one in orderable_dishes(browser)}
    assert {dish["name"] for dish in first_page(browser)["dishes"]} <= can_order
    for cuisine in first_page(browser)["cuisines"]:
        assert "dairy" not in cuisine_page(browser, cuisine)["best"]["allergens"]


def test_the_first_page_keeps_to_the_usual_budget(seeded):
    dishes = first_page(visitor(budget=150))["dishes"]
    assert dishes and all(dish["from_price"] <= 150 for dish in dishes)


@pytest.mark.parametrize("budget", [150, 1])
def test_the_budget_never_hides_a_bookmark_or_a_dish_behind_it(seeded, budget):
    small, none = visitor(budget=budget), visitor()
    cuisines = first_page(none)["cuisines"]
    assert first_page(small)["cuisines"] == cuisines
    for cuisine in cuisines:
        page = cuisine_page(small, cuisine)
        assert page == cuisine_page(none, cuisine)
        assert "budget" not in str(page).lower()


def test_a_dish_that_nobody_can_order_now_is_never_shown(seeded):
    browser = visitor()
    best = cuisine_page(browser, "South Indian")["best"]
    with changed(Dish, best["dish_id"], available=False):
        assert cuisine_page(browser, "South Indian")["best"]["dish_id"] != best["dish_id"]
    before = first_page(browser)["open_restaurants"]
    place = best["restaurant"]["restaurant_id"]
    with changed(Restaurant, place, is_open=False):
        assert cuisine_page(browser, "South Indian")["best"]["restaurant"]["restaurant_id"] != place
        assert first_page(browser)["open_restaurants"] == before - 1


def test_a_cuisine_without_a_dish_gives_an_empty_page(seeded):
    page = cuisine_page(visitor(diet="jain"), "Seafood")
    assert (page["best"], page["dishes"]) == (None, [])


def test_the_pages_only_read(browser):
    first_page(browser)
    cuisine_page(browser, CUISINES[0])
    with transaction() as db:
        mine = select(func.count()).select_from(Conversation).filter_by(user_id=user_id_of(browser))
        assert db.scalar(mine) == 0
    assert browser.get("/api/cart").json()["version"] == 1


def test_who_may_open_them(seeded):
    browser = new_browser()
    assert browser.get("/api/menu").status_code == 401
    assert browser.get("/api/menu/cuisine", params={"name": "Chinese"}).status_code == 401
    sign_up(browser)
    assert browser.get("/api/menu").json()["code"] == "PROFILE_NOT_SET_UP"
    set_up(browser)
    for wrong in ({}, {"name": "French"}, {"name": "a" * 500}):
        assert browser.get("/api/menu/cuisine", params=wrong).status_code == 422
