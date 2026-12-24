"""The search form, for when the AI quota is used up: search, add, preview, without any AI."""

import pytest
from sqlalchemy import select

from app.db.models import Dish
from app.db.session import transaction
from tests.helpers import new_browser, set_up, sign_up


def find(browser, **filters) -> dict:
    answer = browser.get("/api/search", params=filters)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_filters_are_used(browser):
    mild = find(browser, spice="mild", max_price=300, max_eta_minutes=60)["picks"]
    assert mild
    for dish in mild:
        assert dish["spice_level"] <= 2 and dish["price"] <= 300 and dish["eta_minutes"] <= 60
    spicy = find(browser, spice="spicy")["picks"]
    assert spicy and all(dish["spice_level"] >= 4 for dish in spicy)
    assert all("dosa" in dish["name"].lower() for dish in find(browser, query="dosa")["picks"])


def test_the_food_rules_always_count():
    browser = new_browser()
    sign_up(browser)
    set_up(browser, diet="veg", allergies=["peanut"])
    for spice in ("mild", "spicy"):
        for dish in find(browser, spice=spice)["picks"]:
            assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]


@pytest.mark.parametrize("wrong", [{"spice": "hot"}, {"max_price": 0}, {"query": "a" * 101}])
def test_wrong_filters_are_refused(browser, wrong):
    assert browser.get("/api/search", params=wrong).status_code == 422


def test_a_found_dish_goes_to_the_preview(browser):
    dish = find(browser, query="dosa")["picks"][0]
    cart = browser.post("/api/cart/add", json={"dish_id": dish["dish_id"]})
    assert cart.json()["item_count"] == 1
    assert browser.post("/api/previews").json()["total"] == dish["price"]


def test_adding_follows_the_same_rules_as_the_tool(browser):
    with transaction() as db:
        chicken = db.scalar(select(Dish.id).filter_by(veg_type="nonveg").limit(1))
    blocked = browser.post("/api/cart/add", json={"dish_id": chicken}).json()
    assert blocked["code"] == "DISH_BLOCKED"
    browser.post("/api/cart/add", json={"dish_id": "D0001"})
    other = {"dish_id": "D2707"}
    assert browser.post("/api/cart/add", json=other).json()["code"] == "CART_RESTAURANT_CONFLICT"
    answer = browser.post("/api/cart/add", json=other | {"replace_cart": True}).json()
    assert [item["dish_id"] for item in answer["items"]] == ["D2707"]
