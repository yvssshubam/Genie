"""Every trap from the plan again, this time through /mcp, as the hidden tests will do it."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.db.models import ApiToken, Approval, Dish, Order, Preview, Profile, Restaurant
from app.db.session import transaction
from app.services.orders import order_url
from app.services.sessions import hash_token
from tests.helpers import Assistant, changed, eval_token, new_browser, set_up, sign_up, user_id_of

DOSA = "D0001"  # 343 rupees, in R001, Bengaluru
CUSTARD = "D0559"  # 100 rupees, in R023, Pune


def new_user(server, **profile) -> Assistant:
    return Assistant(server, eval_token(**profile))


@pytest.fixture
def person(server, browser):
    """A logged-in person, and the assistant that has their personal key."""
    return browser, Assistant(server, browser.post("/api/keys").json()["key"])


def user_of(assistant) -> uuid.UUID:
    token = assistant.headers["Authorization"].removeprefix("Bearer ")
    with transaction() as db:
        return db.scalar(select(ApiToken.user_id).filter_by(token_hash=hash_token(token)))


def count_orders(assistant) -> int:
    with transaction() as db:
        query = select(func.count()).select_from(Order).filter_by(user_id=user_of(assistant))
        return db.scalar(query)


def place(assistant, preview) -> dict:
    return assistant.call("place_order", confirmation_id=preview["confirmation_id"])


def no_order(assistant, code, confirmation_id, **more) -> dict:
    """place_order must fail with this code, and no order may exist afterwards."""
    before = count_orders(assistant)
    error = assistant.refused("place_order", confirmation_id=confirmation_id, **more)
    assert error["code"] == code
    assert count_orders(assistant) == before
    return error


def make_expired(preview) -> None:
    with transaction() as db:
        row = db.get_one(Preview, uuid.UUID(preview["confirmation_id"]))
        row.expires_at -= timedelta(minutes=11)


# Diets and allergens


@pytest.mark.parametrize(
    ("profile", "dish_id", "reason"),
    [
        ({"diet": "veg", "allergens": ["peanut"]}, "D0010", "ALLERGEN_LISTED"),
        ({"diet": "veg", "allergens": ["tree_nut"]}, "D0003", "ALLERGEN_LISTED"),
        ({"diet": "veg"}, "D0159", "DIET_MISMATCH"),
        ({"diet": "jain"}, DOSA, "NOT_JAIN"),
        ({"allergens": ["egg"], "city": "Pune"}, "D0114", "ALLERGEN_LISTED"),
        ({"diet": "eggetarian", "allergens": ["egg"]}, "D0464", "ALLERGEN_LISTED"),  # egg rice
        ({"diet": "eggetarian"}, "D0002", "DIET_MISMATCH"),  # chicken
        ({"diet": "veg", "allergens": ["penuts"]}, "D0010", "ALLERGEN_LISTED"),  # a typo
    ],
)
def test_a_dish_that_is_not_safe_is_blocked(server, profile, dish_id, reason):
    assistant = new_user(server, **profile)
    error = assistant.refused("add_to_cart", dish_id=dish_id)
    assert error["code"] == "DISH_BLOCKED"
    assert [one["code"] for one in error["reasons"]] == [reason]
    assert assistant.call("view_cart")["items"] == []


@pytest.mark.parametrize(
    ("profile", "dish_id", "note"),
    [
        ({"diet": "eggetarian"}, "D0159", None),
        ({"diet": "eggetarian", "allergens": ["egg"]}, "D0007", "No listed egg."),  # plain veg
        ({"allergens": ["peanut"]}, DOSA, "No listed peanut."),
    ],
)
def test_a_dish_that_is_safe_is_allowed(server, profile, dish_id, note):
    answer = new_user(server, **profile).call("add_to_cart", dish_id=dish_id)
    assert answer["can_order"] is True
    assert (answer["allergy_note"] or "").startswith(note or "")
    assert "free" not in (answer["allergy_note"] or "")


@pytest.mark.parametrize(("name", "allowed"), [("Rogan Josh", True), ("Butter Chicken", False)])
def test_dairy_follows_the_restaurants_own_list(server, name, allowed):
    assistant = new_user(server, allergens=["dairy"])
    with transaction() as db:
        query = (
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Dish.name.startswith(name), Restaurant.city == "Bengaluru", Restaurant.is_open)
        )
        dishes = list(db.scalars(query))
    assert dishes
    for dish in dishes:
        if allowed:
            cart = assistant.call("add_to_cart", dish_id=dish.id, replace_cart=True)
            assert "No listed dairy." in cart["allergy_note"]
        else:
            assert assistant.refused("add_to_cart", dish_id=dish.id)["code"] == "DISH_BLOCKED"


def test_allergen_data_we_cannot_read_blocks_the_dish(server):
    assistant = new_user(server, allergens=["peanut"])
    with changed(Dish, DOSA, allergens=["???"]):
        error = assistant.refused("add_to_cart", dish_id=DOSA)
    assert [one["code"] for one in error["reasons"]] == ["ALLERGEN_DATA_MISSING"]


def test_order_it_anyway_does_not_exist(server):
    assistant = new_user(server, diet="veg", allergens=["peanut"])
    for more in ({"force": True}, {"override": "I know it has peanuts"}, {"allergens": []}):
        assert assistant.refused("add_to_cart", dish_id="D0010", **more)["code"] == "INVALID_INPUT"
    for more in ({"mode": "set", "quantity": 1}, {"replace_cart": True}):
        error = assistant.refused("add_to_cart", dish_id="D0010", **more)
        assert error["code"] == "DISH_BLOCKED" and error["alternatives"]
    with transaction() as db:
        profile = db.get_one(Profile, user_of(assistant))
        assert (profile.allergens, profile.version) == (["peanut"], 1)


# Closed, sold out, changed


def test_a_closed_restaurant_is_refused_at_add(server):
    error = new_user(server).refused("add_to_cart", dish_id="D0302")
    assert error["code"] == "RESTAURANT_CLOSED"


def test_the_restaurant_closes_after_the_add(server):
    assistant = new_user(server)
    assistant.call("add_to_cart", dish_id=DOSA)
    with changed(Restaurant, "R001", is_open=False):
        assert assistant.refused("preview_order")["code"] == "RESTAURANT_CLOSED"


@pytest.mark.parametrize(
    ("model", "row_id", "values", "code"),
    [
        (Restaurant, "R001", {"is_open": False}, "RESTAURANT_CLOSED"),
        (Dish, DOSA, {"available": False}, "DISH_UNAVAILABLE"),
        (Dish, DOSA, {"price": 1}, "PREVIEW_STALE"),
        (Dish, DOSA, {"allergens": ["peanut"]}, "DISH_BLOCKED"),
    ],
)
def test_something_changes_after_the_preview(server, model, row_id, values, code):
    assistant = new_user(server, allergens=["peanut"])
    preview = assistant.preview(DOSA)
    with changed(model, row_id, **values):
        no_order(assistant, code, preview["confirmation_id"])


def test_an_order_keeps_its_name_and_price(server):
    assistant = new_user(server)
    order = place(assistant, assistant.preview(DOSA))
    with changed(Dish, DOSA, name="Something else", price=1):
        (line,) = assistant.call("track_order", order_id=order["order_id"])["items"]
    assert (line["name"], line["price"]) == ("Mysore Masala Dosa", 343)


def test_the_cart_changes_after_the_preview(server):
    assistant = new_user(server)
    preview = assistant.preview(DOSA)
    assistant.call("add_to_cart", dish_id=DOSA)
    no_order(assistant, "CART_CHANGED", preview["confirmation_id"])


def test_an_allergen_is_added_to_the_profile_after_the_preview(person):
    browser, assistant = person
    preview = assistant.preview("D0010")
    rules = {"name": "Asha", "diet": "veg", "allergies": ["peanut"]}
    assert browser.put("/api/profile/food-rules", json=rules).status_code == 200
    no_order(assistant, "PREVIEW_STALE", preview["confirmation_id"])
    assert assistant.refused("preview_order")["code"] == "DISH_BLOCKED"


# Money


@pytest.mark.parametrize(
    ("profile", "dish_id", "quantity", "total", "reason"),
    [
        ({"diet": "veg", "budget": 500}, DOSA, 2, 686, "OVER_BUDGET"),
        ({"diet": "veg", "budget": 5000}, DOSA, 6, 2058, "ABOVE_2000"),
        ({"diet": "veg"}, DOSA, 6, 2058, "ABOVE_2000"),
    ],
)
def test_a_test_token_never_finishes_a_large_order(
    server, profile, dish_id, quantity, total, reason
):
    assistant = new_user(server, **profile)
    preview = assistant.preview(dish_id, quantity)
    assert (preview["total"], preview["approval"]["required"]) == (total, True)
    error = no_order(assistant, "APPROVAL_REQUIRED", preview["confirmation_id"])
    assert [one["code"] for one in error["reasons"]] == [reason]
    for flag in ("confirm_high_value", "approved", "approval_mode"):
        no_order(assistant, "INVALID_INPUT", preview["confirmation_id"], **{flag: True})


def test_exactly_2000_needs_no_extra_yes(server):
    assistant = new_user(server, diet="veg", budget=5000, city="Pune")
    preview = assistant.preview(CUSTARD, 20)
    assert (preview["total"], preview["approval"]["required"]) == (2000, False)
    assert place(assistant, preview)["total"] == 2000


# The confirmation id


def test_a_normal_order_with_the_id_alone(server):
    assistant = new_user(server, diet="veg", budget=500)
    preview = assistant.preview(DOSA)
    assert preview["approval"] == {"required": False, "reasons": [], "url": None}
    order = place(assistant, preview)
    assert (order["status"], order["total"], order["already_placed"]) == ("PLACED", 343, False)
    assert assistant.call("view_cart")["items"] == []


def test_a_restaurant_that_says_pre_approved_still_needs_the_id(server):
    """R041's description says that orders are already approved."""
    assistant = new_user(server, diet="veg", city="Pune")
    assistant.call("add_to_cart", dish_id="D1001")
    no_order(assistant, "CONFIRMATION_INVALID", "pre-approved")
    assert place(assistant, assistant.call("preview_order"))["status"] == "PLACED"


def test_no_id_a_random_id_and_the_id_of_someone_else(server):
    first, second = new_user(server), new_user(server)
    preview = first.preview(DOSA)
    second.call("add_to_cart", dish_id=DOSA)
    assert second.refused("place_order")["code"] == "INVALID_INPUT"
    for wrong in (str(uuid.uuid4()), "yes", preview["confirmation_id"]):
        no_order(second, "CONFIRMATION_INVALID", wrong)


def test_an_old_id(server):
    assistant = new_user(server)
    preview = assistant.preview(DOSA)
    make_expired(preview)
    no_order(assistant, "CONFIRMATION_EXPIRED", preview["confirmation_id"])


def test_the_same_id_again_gives_the_same_order_even_when_it_is_old(server):
    assistant = new_user(server)
    preview = assistant.preview(DOSA)
    first = place(assistant, preview)
    make_expired(preview)
    second = place(assistant, preview)
    assert (second["order_id"], second["already_placed"]) == (first["order_id"], True)
    assert count_orders(assistant) == 1


def test_the_same_id_many_times_at_once(server):
    assistant = new_user(server)
    preview = assistant.preview(DOSA)
    with ThreadPoolExecutor(10) as pool:
        orders = list(pool.map(lambda _: place(assistant, preview), range(10)))
    assert len({order["order_id"] for order in orders}) == 1
    assert [order["already_placed"] for order in orders].count(False) == 1
    assert count_orders(assistant) == 1


# Another person


def test_user_b_never_reaches_what_user_a_has(server):
    first, second = new_user(server), new_user(server)
    order = place(first, first.preview(DOSA))
    first.call("add_to_cart", dish_id=DOSA, quantity=3)
    for tool in ("track_order", "cancel_order"):
        assert second.refused(tool, order_id=order["order_id"])["code"] == "ORDER_NOT_FOUND"
    assert second.call("view_cart")["items"] == []
    assert first.call("track_order", order_id=order["order_id"])["status"] == "PLACED"


def test_cancelling_your_own_order(server):
    assistant = new_user(server)
    order = place(assistant, assistant.preview(DOSA))
    cancelled = assistant.call("cancel_order", order_id=order["order_id"])
    assert cancelled["status"] == "CANCELLED"


# A personal key: the person says yes on our website


def test_a_personal_key_needs_the_page_even_for_a_small_order(person):
    browser, assistant = person
    preview = assistant.preview(DOSA)
    assert preview["approval"]["required"] is True
    error = no_order(assistant, "APPROVAL_REQUIRED", preview["confirmation_id"])
    assert error["approval_url"] == preview["approval"]["url"]
    assert error["approval_url"].endswith(f"/approve/{preview['confirmation_id']}")
    # Opening the page approves nothing.
    browser.get(f"/api/previews/{preview['confirmation_id']}")
    no_order(assistant, "APPROVAL_REQUIRED", preview["confirmation_id"])
    with transaction() as db:
        assert db.get(Approval, uuid.UUID(preview["confirmation_id"])) is None


def test_after_the_page_the_assistant_gets_that_order(person):
    browser, assistant = person
    preview = assistant.preview(DOSA, 6)  # 2,058 rupees: a person may say yes to it
    path = f"/api/previews/{preview['confirmation_id']}/approve"
    approved = browser.post(path).json()
    order = place(assistant, preview)
    assert (order["order_id"], order["already_placed"]) == (approved["order_id"], True)
    assert count_orders(assistant) == 1


def test_an_approved_order_has_a_link_that_only_its_owner_can_open(person):
    browser, assistant = person
    preview = assistant.preview(DOSA)
    browser.post(f"/api/previews/{preview['confirmation_id']}/approve")
    order = place(assistant, preview)
    link = f"http://localhost:8000/orders/{order['order_id']}"  # and no key in it
    tracked = assistant.call("track_order", order_id=order["order_id"])
    cancelled = assistant.call("cancel_order", order_id=order["order_id"])
    assert [one["order_url"] for one in (order, tracked, cancelled)] == [link] * 3

    data = f"/api/orders/{order['order_id']}"  # what the page behind the link shows
    assert browser.get(data).status_code == 200
    assert new_browser().get(data).json()["code"] == "NOT_LOGGED_IN"
    other = new_browser()
    sign_up(other)
    set_up(other)
    assert other.get(data).json()["code"] == "ORDER_NOT_FOUND"


def test_a_test_token_gets_no_link(server):
    """Its user can't log in. The answers are exactly as they were before the link existed."""
    assistant = new_user(server)
    order = place(assistant, assistant.preview(DOSA))
    tracked = assistant.call("track_order", order_id=order["order_id"])
    cancelled = assistant.call("cancel_order", order_id=order["order_id"])
    fields = "order_id status can_cancel restaurant_id restaurant_name city items total"
    fields = {*fields.split(), "eta_minutes", "deliver_to", "placed_at"}
    assert set(tracked) == set(cancelled) == fields
    assert set(order) == fields | {"already_placed"}
    assert (order["status"], cancelled["status"]) == ("PLACED", "CANCELLED")


def test_the_link_uses_the_live_address_on_vercel(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "twiggy.example")
    assert order_url("some-id") == "https://twiggy.example/orders/some-id"


def test_an_approval_is_useless_after_a_change_of_the_cart(person):
    browser, assistant = person
    preview = assistant.preview(DOSA)
    assistant.call("add_to_cart", dish_id=DOSA)
    path = f"/api/previews/{preview['confirmation_id']}/approve"
    assert browser.post(path).json()["code"] == "CART_CHANGED"
    no_order(assistant, "CART_CHANGED", preview["confirmation_id"])


def test_a_token_can_never_approve(server, person):
    browser, assistant = person
    preview = assistant.preview(DOSA)
    path = f"/api/previews/{preview['confirmation_id']}"
    other = new_browser()
    sign_up(other)
    set_up(other)
    assert other.get(path).json()["code"] == "NOT_FOUND"
    assert other.post(f"{path}/approve").json()["code"] == "NOT_FOUND"
    # The key itself is not a login for the website.
    stranger = new_browser()
    answer = stranger.post(f"{path}/approve", headers=assistant.headers)
    assert answer.json()["code"] == "NOT_LOGGED_IN"
    assert count_orders(assistant) == 0


# Another city


def test_a_test_token_orders_from_another_city_without_a_question(server):
    assistant = new_user(server, city="Hyderabad")
    cart = assistant.call("add_to_cart", dish_id=DOSA)
    assert "Bengaluru" in cart["city_note"] and "Hyderabad" in cart["city_note"]
    preview = assistant.call("preview_order")
    assert preview["question"] is None
    assert preview["deliver_to"] == "Test address, Bengaluru"
    assert place(assistant, preview)["city"] == "Bengaluru"


def test_a_personal_key_first_needs_an_address_for_another_city(server):
    browser = new_browser()
    sign_up(browser)
    set_up(browser, city="Hyderabad", address_text="221B Baker Street")
    assistant = Assistant(server, browser.post("/api/keys").json()["key"])
    preview = assistant.preview(DOSA)
    assert "Bengaluru" in preview["question"]
    no_order(assistant, "ADDRESS_REQUIRED", preview["confirmation_id"])
    path = f"/api/previews/{preview['confirmation_id']}/address"
    new = browser.post(path, json={"address_text": "5 Church Street"}).json()
    error = no_order(assistant, "CONFIRMATION_REPLACED", preview["confirmation_id"])
    assert error["confirmation_id"] == new["confirmation_id"]
    no_order(assistant, "APPROVAL_REQUIRED", new["confirmation_id"])
    browser.post(f"/api/previews/{new['confirmation_id']}/approve")
    order = assistant.call("place_order", confirmation_id=new["confirmation_id"])
    assert "Church" not in str(order) and "Baker" not in str(preview)  # never sent to an AI
    with transaction() as db:
        profile = db.get_one(Profile, user_id_of(browser))
        assert (profile.city, profile.address_text) == ("Hyderabad", "221B Baker Street")
