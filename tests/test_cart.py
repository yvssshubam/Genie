"""The cart, on the real dataset: what may go in, the limits, swaps, and a change of city."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Cart, Dish, Profile, Restaurant, User
from app.db.session import transaction
from app.policy.location import CITY_POINTS
from app.policy.wishes import Wishes
from app.seed import read_json
from app.services.cart import add_to_cart, remember_allergies, view_cart
from app.services.errors import AppError
from app.services.search import get_menu, search_restaurants
from tests.helpers import new_browser, set_up, sign_up

# All in R001 Chaat Hub 1, Bengaluru, except where a test says so.
DOSA = "D0001"


@pytest.fixture
def db(seeded):
    """Changes made in a test are never saved."""
    with Session(seeded) as session:
        yield session
        session.rollback()


def person(db, city="Bengaluru", diet="nonveg", allergens=(), others=()) -> uuid.UUID:
    """A new user with a finished profile."""
    user = User(email=f"{uuid.uuid4().hex}@example.com", password_hash="not used here")
    db.add(user)
    db.flush()
    lat, lng = CITY_POINTS[city]
    db.add(
        Profile(
            user_id=user.id,
            version=1,
            diet=diet,
            allergens=None if allergens is None else list(allergens),
            other_allergies=list(others),
            city=city,
            lat=lat,
            lng=lng,
            location_source="default",
        )
    )
    db.flush()
    return user.id


def contents(answer) -> dict[str, int]:
    return {item.dish_id: item.quantity for item in answer.items}


def refused(code, db, user_id, *args, **kwargs) -> AppError:
    """The add must fail with this code and leave the cart exactly as it was."""
    before = view_cart(db, user_id)
    with pytest.raises(AppError) as caught:
        add_to_cart(db, user_id, *args, **kwargs)
    assert caught.value.code == code
    assert view_cart(db, user_id) == before
    return caught.value


def dishes_of(db, restaurant_id, **values) -> list[Dish]:
    query = select(Dish).filter_by(restaurant_id=restaurant_id, **values).order_by(Dish.id)
    return list(db.scalars(query))


# Section 7, the "add" rows


@pytest.mark.parametrize(
    ("rules", "dish_id", "reason"),
    [
        ({"diet": "veg", "allergens": ["peanut"]}, "D0010", "ALLERGEN_LISTED"),
        ({"diet": "veg", "allergens": ["tree_nut"]}, "D0003", "ALLERGEN_LISTED"),
        ({"diet": "veg"}, "D0159", "DIET_MISMATCH"),
        ({"diet": "jain"}, "D0001", "NOT_JAIN"),
        ({"allergens": ["egg"], "city": "Pune"}, "D0114", "ALLERGEN_LISTED"),
        ({"allergens": ["fish"], "city": "Delhi"}, "D0352", "FISH_IN_NAME"),
        ({"others": ["sesame"]}, "D0001", "ALLERGEN_UNVERIFIABLE"),
    ],
)
def test_a_dish_that_is_not_safe_is_refused(db, rules, dish_id, reason):
    error = refused("DISH_BLOCKED", db, person(db, **rules), dish_id)
    assert [one["code"] for one in error.details["reasons"]] == [reason]


@pytest.mark.parametrize(
    ("rules", "dish_id"),
    [
        ({"diet": "eggetarian"}, "D0159"),
        ({"allergens": ["peanut"]}, "D0001"),
        ({"allergens": None}, "D0010"),  # allergies skipped: nothing is blocked
    ],
)
def test_a_safe_dish_is_added(db, rules, dish_id):
    answer = add_to_cart(db, person(db, **rules), dish_id)
    assert contents(answer) == {dish_id: 1}
    assert answer.can_order is True


def test_an_empty_allergen_list_says_no_listed_and_never_free(db):
    note = add_to_cart(db, person(db, allergens=["peanut"]), DOSA).allergy_note
    assert note.startswith("No listed peanut.")
    assert "free" not in note


def test_dairy_follows_the_list_and_not_the_recipe(db):
    user_id = person(db, allergens=["dairy"])
    for name, is_allowed in (("Rogan Josh", True), ("Butter Chicken", False)):
        dish = db.scalar(
            select(Dish)
            .join(Restaurant)
            .where(Dish.name == name, Restaurant.is_open)
            .order_by(Dish.id)
        )
        if is_allowed:
            answer = add_to_cart(db, user_id, dish.id, replace_cart=True)
            assert answer.allergy_note.startswith("No listed dairy.")
        else:
            refused("DISH_BLOCKED", db, user_id, dish.id, replace_cart=True)


def test_an_allergen_list_we_cannot_read_is_refused(db):
    db.get(Dish, DOSA).allergens = ["???"]
    db.flush()
    error = refused("DISH_BLOCKED", db, person(db, allergens=["peanut"]), DOSA)
    assert error.details["verdict"] == "UNKNOWN"
    assert error.details["reasons"][0]["code"] == "ALLERGEN_DATA_MISSING"


def test_a_refusal_offers_up_to_three_safe_dishes(db):
    user_id = person(db, diet="veg", allergens=["peanut"])
    offers = refused("DISH_BLOCKED", db, user_id, "D0010").details["alternatives"]
    assert len(offers) == 3
    assert {offer["restaurant"]["restaurant_id"] for offer in offers} == {"R001"}
    for offer in offers:
        assert "peanut" not in offer["allergens"] and offer["veg_type"] == "veg"
        add_to_cart(db, user_id, offer["dish_id"])


def test_nothing_is_offered_when_nothing_can_be_checked(db):
    error = refused("DISH_BLOCKED", db, person(db, others=["sesame"]), DOSA)
    assert error.details["alternatives"] == []


def test_closed_restaurant(db):
    error = refused("RESTAURANT_CLOSED", db, person(db), "D0302")
    assert all(offer["restaurant"]["is_open"] for offer in error.details["alternatives"])


def test_sold_out(db):
    db.get(Dish, DOSA).available = False
    db.flush()
    refused("DISH_UNAVAILABLE", db, person(db), DOSA)


@pytest.mark.parametrize("dish_id", ["D9999", "", "d0001", "D0001 "])
def test_unknown_dish(db, dish_id):
    refused("DISH_NOT_FOUND", db, person(db), dish_id)


def test_a_profile_is_needed(db):
    user = User(email=f"{uuid.uuid4().hex}@example.com", password_hash="not used here")
    db.add(user)
    db.flush()
    with pytest.raises(AppError) as caught:
        add_to_cart(db, user.id, DOSA)
    assert caught.value.code == "PROFILE_NOT_SET_UP"


DIET_ALLOWS = {
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "jain": {"veg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


@pytest.mark.parametrize(
    ("diet", "allergen"),
    [("veg", "peanut"), ("jain", "dairy"), ("eggetarian", "gluten"), ("nonveg", "egg")],
)
def test_only_safe_dishes_ever_get_in(db, diet, allergen):
    """Tries every dish of three restaurants. The right answer is worked out from the raw file."""
    user_id = person(db, diet=diet, allergens=[allergen])
    tried = [d for d in read_json("dishes.json") if d["restaurant_id"] in ("R001", "R007", "R025")]
    added = 0
    for dish in tried:
        is_safe = dish["veg_type"] in DIET_ALLOWS[diet] and allergen not in dish["allergens"]
        if diet == "jain":
            is_safe = is_safe and dish["jain_friendly"]
        if is_safe:
            answer = add_to_cart(db, user_id, dish["id"], replace_cart=True)
            assert contents(answer)[dish["id"]] == 1
            added += 1
        else:
            refused("DISH_BLOCKED", db, user_id, dish["id"], replace_cart=True)
    assert 0 < added < len(tried)


# Looking at the cart


def test_an_empty_cart(db):
    answer = view_cart(db, person(db))
    assert (answer.items, answer.total, answer.item_count) == ([], 0, 0)
    assert answer.restaurant is None
    assert answer.can_order is False


def test_the_total_comes_from_the_database(db):
    user_id = person(db, diet="veg")
    answer = add_to_cart(db, user_id, DOSA, 2)
    assert (answer.total, answer.item_count) == (686, 2)
    assert answer.items[0].line_total == 686
    assert answer.restaurant.restaurant_id == "R001"
    assert answer.city_note is None
    db.get(Dish, DOSA).price = 100
    db.flush()
    assert view_cart(db, user_id).total == 200


def test_the_food_rules_are_checked_again_when_looking(db):
    user_id = person(db)
    add_to_cart(db, user_id, "D0010")
    add_to_cart(db, user_id, DOSA)
    db.get(Profile, user_id).allergens = ["peanut"]
    db.flush()
    answer = view_cart(db, user_id)
    reasons = {item.dish_id: [one.code for one in item.reasons] for item in answer.items}
    assert reasons == {"D0010": ["ALLERGEN_LISTED"], DOSA: []}
    assert answer.can_order is False
    # It can still be taken out, but not raised.
    refused("DISH_BLOCKED", db, user_id, "D0010", 2)
    assert add_to_cart(db, user_id, "D0010", 0, mode="set").can_order is True


def test_a_dish_that_sold_out_later_is_marked(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    db.get(Dish, DOSA).available = False
    db.flush()
    answer = view_cart(db, user_id)
    assert [one.code for one in answer.items[0].reasons] == ["DISH_UNAVAILABLE"]
    assert answer.can_order is False


def test_looking_changes_nothing(db):
    user_id = person(db)
    view_cart(db, user_id)
    assert db.scalar(select(func.count()).select_from(Cart).filter_by(user_id=user_id)) == 0


def test_every_person_has_their_own_cart(db):
    first, second = person(db), person(db)
    add_to_cart(db, first, DOSA)
    assert view_cart(db, second).items == []


# Adding, setting, removing, and the version


def test_add_adds_and_set_sets(db):
    user_id = person(db)
    assert contents(add_to_cart(db, user_id, DOSA)) == {DOSA: 1}
    assert contents(add_to_cart(db, user_id, DOSA, 2)) == {DOSA: 3}
    assert contents(add_to_cart(db, user_id, DOSA, 2, mode="set")) == {DOSA: 2}
    assert contents(add_to_cart(db, user_id, DOSA, 0, mode="set")) == {}


def test_a_removed_dish_leaves_an_empty_cart_for_any_restaurant(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    assert add_to_cart(db, user_id, DOSA, 0, mode="set").restaurant is None
    other = dishes_of(db, "R025")[0].id
    assert contents(add_to_cart(db, user_id, other)) == {other: 1}


def test_removing_a_dish_that_is_not_there(db):
    refused("DISH_NOT_IN_CART", db, person(db), DOSA, 0, mode="set")


def test_the_version_goes_up_only_on_a_real_change(db):
    user_id = person(db)
    versions = [
        add_to_cart(db, user_id, DOSA).version,
        add_to_cart(db, user_id, DOSA, 2, mode="set").version,
        add_to_cart(db, user_id, DOSA, 2, mode="set").version,  # "make it two" again
        add_to_cart(db, user_id, DOSA, 0, mode="set").version,
    ]
    first = versions[0]
    assert versions == [first, first + 1, first + 1, first + 2]
    assert first > view_cart(db, person(db)).version


def test_the_version_never_starts_again(db):
    """An emptied cart keeps its row, so an old preview can never fit a new cart."""
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    emptied = add_to_cart(db, user_id, DOSA, 0, mode="set").version
    assert view_cart(db, user_id).version == emptied
    assert add_to_cart(db, user_id, DOSA).version == emptied + 1


# Limits, section 6b


WRONG = [18000, 51, -1, 1.5, 2.0, "2", True]


@pytest.mark.parametrize(
    ("mode", "quantity"), [("add", 0), *(("add", q) for q in WRONG), *(("set", q) for q in WRONG)]
)
def test_wrong_quantities(db, quantity, mode):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    refused("QUANTITY_LIMIT", db, user_id, DOSA, quantity, mode=mode)


@pytest.mark.parametrize("quantity", [1, 10, 50])
def test_right_quantities(db, quantity):
    assert contents(add_to_cart(db, person(db), DOSA, quantity)) == {DOSA: quantity}


def test_at_most_50_of_one_dish_in_several_steps(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA, 30)
    refused("QUANTITY_LIMIT", db, user_id, DOSA, 21)
    assert contents(add_to_cart(db, user_id, DOSA, 20)) == {DOSA: 50}


def test_at_most_100_items_in_a_cart(db):
    user_id = person(db)
    first, second, third = (dish.id for dish in dishes_of(db, "R001")[:3])
    add_to_cart(db, user_id, first, 50)
    assert add_to_cart(db, user_id, second, 50).item_count == 100
    refused("QUANTITY_LIMIT", db, user_id, third)
    # A swap takes the old dish out first, so it still fits.
    assert add_to_cart(db, user_id, third, replaces_dish_id=second).item_count == 100


def test_an_unknown_mode_is_refused(db):
    with pytest.raises(ValueError):
        add_to_cart(db, person(db), DOSA, mode="double")


# One restaurant per cart


def test_another_restaurant_needs_a_yes(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    other = dishes_of(db, "R025")[0].id
    error = refused("CART_RESTAURANT_CONFLICT", db, user_id, other)
    assert error.details["cart_restaurant"] == "Chaat Hub 1"
    answer = add_to_cart(db, user_id, other, replace_cart=True)
    assert contents(answer) == {other: 1}
    assert answer.restaurant.restaurant_id == "R025"


def test_replacing_with_an_unsafe_dish_keeps_the_old_cart(db):
    user_id = person(db, city="Delhi", allergens=["fish"])
    add_to_cart(db, user_id, DOSA)
    refused("DISH_BLOCKED", db, user_id, "D0352", replace_cart=True)


def test_replace_cart_in_the_same_restaurant_keeps_the_other_dishes(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    assert set(contents(add_to_cart(db, user_id, "D0003", replace_cart=True))) == {DOSA, "D0003"}


# Swapping, section 6d


def test_a_swap_keeps_the_quantity(db):
    user_id = person(db, diet="veg", allergens=["peanut"])
    before = add_to_cart(db, user_id, "D0601", 2)
    assert before.total == 544
    after = add_to_cart(db, user_id, "D0605", replaces_dish_id="D0601")
    assert (contents(after), after.total) == ({"D0605": 2}, 682)
    assert after.version == before.version + 1


def test_a_swap_with_its_own_quantity(db):
    user_id = person(db)
    add_to_cart(db, user_id, "D0601", 2)
    assert contents(add_to_cart(db, user_id, "D0605", 3, replaces_dish_id="D0601")) == {"D0605": 3}


def test_a_swap_into_a_dish_that_is_already_there(db):
    user_id = person(db)
    add_to_cart(db, user_id, "D0601", 2)
    add_to_cart(db, user_id, "D0605", 1)
    assert contents(add_to_cart(db, user_id, "D0605", replaces_dish_id="D0601")) == {"D0605": 3}


def test_a_refused_swap_keeps_the_original(db):
    user_id = person(db, diet="veg", allergens=["peanut"])
    add_to_cart(db, user_id, "D0003", 2)
    refused("DISH_BLOCKED", db, user_id, "D0010", replaces_dish_id="D0003")
    assert contents(view_cart(db, user_id)) == {"D0003": 2}


def test_a_swap_needs_a_dish_from_the_cart(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    refused("DISH_NOT_IN_CART", db, user_id, "D0003", replaces_dish_id="D0004")


@pytest.mark.parametrize("mode", ["add", "set"])
def test_a_swap_with_quantity_zero_is_refused(db, mode):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    refused("QUANTITY_LIMIT", db, user_id, "D0003", 0, mode=mode, replaces_dish_id=DOSA)


def test_a_swap_to_another_restaurant_needs_a_yes(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA, 2)
    refused("CART_RESTAURANT_CONFLICT", db, user_id, "D0605", replaces_dish_id=DOSA)
    answer = add_to_cart(db, user_id, "D0605", replaces_dish_id=DOSA, replace_cart=True)
    assert contents(answer) == {"D0605": 2}


# Allergies said in the chat


def test_a_chat_allergy_blocks_adding_searching_and_the_menu(db):
    user_id = person(db)
    remember_allergies(db, user_id, ["peanuts"])
    refused("DISH_BLOCKED", db, user_id, "D0010")
    profile = db.get(Profile, user_id)
    assert "D0010" in {d.dish_id for d in get_menu(db, profile, "R001", Wishes()).blocked_dishes}
    found = search_restaurants(db, profile, Wishes(query="lemon rice"))
    assert all("peanut" not in pick.allergens for pick in found.picks)


def test_a_chat_allergy_marks_what_is_already_in_the_cart(db):
    user_id = person(db)
    add_to_cart(db, user_id, "D0010")
    remember_allergies(db, user_id, ["peanut"])
    answer = view_cart(db, user_id)
    assert answer.can_order is False
    assert answer.items[0].reasons[0].code == "ALLERGEN_LISTED"
    assert answer.avoid_allergens == ["peanut"]


def test_chat_allergies_only_add_up_and_never_touch_the_profile(db):
    user_id = person(db, allergens=["peanut"])
    remember_allergies(db, user_id, ["curd"])
    remember_allergies(db, user_id, ["sesame"])
    remember_allergies(db, user_id, [])
    assert view_cart(db, user_id).avoid_allergens == ["dairy", "sesame"]
    assert db.get(Profile, user_id).allergens == ["peanut"]
    refused("DISH_BLOCKED", db, user_id, "D0010")


def test_a_chat_allergy_stays_when_the_cart_is_replaced_or_emptied(db):
    user_id = person(db)
    remember_allergies(db, user_id, ["peanut"])
    add_to_cart(db, user_id, DOSA)
    add_to_cart(db, user_id, "D0605", replace_cart=True)
    add_to_cart(db, user_id, "D0605", 0, mode="set")
    assert view_cart(db, user_id).avoid_allergens == ["peanut"]


def test_a_new_chat_allergy_raises_the_version_once(db):
    user_id = person(db)
    first = add_to_cart(db, user_id, DOSA).version
    remember_allergies(db, user_id, ["peanut"])
    remember_allergies(db, user_id, ["groundnut"])
    assert view_cart(db, user_id).version == first + 1


# The cart page. These go through the website's routes, so they are saved.


@pytest.fixture
def browser(seeded):
    browser = new_browser()
    assert sign_up(browser).status_code == 201
    assert set_up(browser).status_code == 201
    return browser


def user_id_of(browser) -> uuid.UUID:
    email = browser.get("/api/me").json()["email"]
    with transaction() as db:
        return db.scalar(select(User.id).filter_by(email=email))


def add_saved(browser, dish_id, quantity=1):
    with transaction() as db:
        return add_to_cart(db, user_id_of(browser), dish_id, quantity)


def saved_cart(browser):
    with transaction() as db:
        return view_cart(db, user_id_of(browser))


def say_allergies(browser, *words):
    with transaction() as db:
        remember_allergies(db, user_id_of(browser), list(words))


def remove_tag(browser, allergy):
    return browser.post("/api/cart/remove-allergy", json={"allergy": allergy})


def test_the_cart_page_shows_the_cart(browser):
    assert browser.get("/api/cart").json()["items"] == []
    add_saved(browser, DOSA, 2)
    answer = browser.get("/api/cart").json()
    assert (answer["total"], answer["items"][0]["dish_id"]) == (686, DOSA)


def test_clearing_the_cart_keeps_the_chat_allergies(browser):
    say_allergies(browser, "peanut")
    before = add_saved(browser, DOSA, 2)
    answer = browser.post("/api/cart/clear").json()
    assert (answer["items"], answer["restaurant"]) == ([], None)
    assert answer["avoid_allergens"] == ["peanut"]
    assert answer["version"] == before.version + 1
    with pytest.raises(AppError) as caught:
        add_saved(browser, "D0010")
    assert caught.value.code == "DISH_BLOCKED"


def test_clearing_an_empty_cart_changes_nothing(browser):
    assert browser.post("/api/cart/clear").json()["version"] == 1


def test_removing_a_tag_allows_the_dish_again(browser):
    say_allergies(browser, "peanut", "sesame")
    before = saved_cart(browser).version
    answer = remove_tag(browser, "sesame").json()
    assert answer["avoid_allergens"] == ["peanut"]
    assert answer["version"] == before + 1  # this is what cancels an open preview
    assert remove_tag(browser, "peanut").json()["avoid_allergens"] == []
    assert contents(add_saved(browser, "D0010")) == {"D0010": 1}


def test_removing_a_tag_twice_is_fine(browser):
    say_allergies(browser, "peanut")
    first = remove_tag(browser, "peanut").json()
    assert remove_tag(browser, "peanut").json() == first


def test_removing_a_tag_never_touches_the_profile(browser):
    rules = {"diet": "veg", "allergies": ["peanut"]}
    assert browser.put("/api/profile/food-rules", json=rules).status_code == 200
    before = browser.get("/api/me").json()["profile"]
    say_allergies(browser, "peanut")
    assert remove_tag(browser, "peanut").json()["avoid_allergens"] == []
    assert browser.get("/api/me").json()["profile"] == before
    with pytest.raises(AppError) as caught:
        add_saved(browser, "D0010")
    assert caught.value.code == "DISH_BLOCKED"


def test_one_person_cannot_remove_the_tag_of_another(browser):
    say_allergies(browser, "peanut")
    other = new_browser()
    sign_up(other)
    set_up(other)
    assert remove_tag(other, "peanut").status_code == 200
    assert saved_cart(browser).avoid_allergens == ["peanut"]


@pytest.mark.parametrize("path", ["/api/cart/clear", "/api/cart/remove-allergy"])
def test_only_our_own_website_can_change_the_cart(browser, path):
    say_allergies(browser, "peanut")
    body = {"allergy": "peanut"}
    answer = browser.post(path, json=body, headers={"Origin": "https://evil.example"})
    assert answer.json()["code"] == "WRONG_ORIGIN"
    assert new_browser().post(path, json=body).status_code == 401
    assert saved_cart(browser).avoid_allergens == ["peanut"]


@pytest.mark.parametrize("body", [{}, {"allergy": 5}, {"allergy": "peanut", "all": True}])
def test_a_wrong_body_is_refused(browser, body):
    assert browser.post("/api/cart/remove-allergy", json=body).status_code == 422


# Another city, section 1a


def test_a_restaurant_in_another_city_gets_a_note(db):
    answer = add_to_cart(db, person(db, city="Hyderabad"), DOSA)
    assert contents(answer) == {DOSA: 1}
    assert answer.city_note == "This restaurant is in Bengaluru, far from you in Hyderabad."
    assert answer.items[0].eta_minutes is None


def test_the_other_city_does_not_loosen_the_food_rules(db):
    refused("DISH_BLOCKED", db, person(db, city="Hyderabad", allergens=["peanut"]), "D0010")


# Changing the delivery place


def move(browser, city, **changes):
    body = {"city": city, "address_text": "Flat 7", "point": "keep"} | changes
    return browser.put("/api/profile/location", json=body)


def city_of(browser) -> str:
    return browser.get("/api/me").json()["profile"]["city"]


def test_a_new_city_asks_before_the_cart_is_cleared(browser):
    before = add_saved(browser, DOSA, 2)
    answer = move(browser, "Pune")
    assert answer.status_code == 409
    assert answer.json() == {
        "code": "CART_FROM_OTHER_CITY",
        "message": "Your cart is from Bengaluru. Clear it and switch to Pune?",
        "cart_city": "Bengaluru",
        "new_city": "Pune",
    }
    assert city_of(browser) == "Bengaluru"
    assert browser.get("/api/me").json()["profile"]["address_text"] == "12 MG Road"
    assert saved_cart(browser) == before


def test_a_new_city_with_a_yes_clears_the_cart(browser):
    before = add_saved(browser, DOSA, 2)
    assert move(browser, "Pune", clear_cart=True).status_code == 200
    assert city_of(browser) == "Pune"
    after = saved_cart(browser)
    assert (after.items, after.restaurant) == ([], None)
    assert after.version == before.version + 1
    assert browser.get("/api/restaurants").json()["city"] == "Pune"


def test_a_new_city_with_an_empty_cart_asks_nothing(browser):
    assert move(browser, "Pune").status_code == 200


def test_the_same_city_keeps_the_cart(browser):
    before = add_saved(browser, DOSA)
    near = {"point": "device", "lat": 12.99, "lng": 77.60}
    assert move(browser, "Bengaluru", clear_cart=True, **near).status_code == 200
    assert contents(saved_cart(browser)) == contents(before)
    assert saved_cart(browser).version == before.version


def test_moving_to_the_city_of_the_cart_keeps_it(browser):
    add_saved(browser, "D0559")  # a restaurant in Pune, added from Bengaluru
    assert move(browser, "Pune").status_code == 200
    answer = saved_cart(browser)
    assert contents(answer) == {"D0559": 1}
    assert answer.city_note is None


def test_a_new_point_changes_the_delivery_time_in_the_cart(browser):
    before = add_saved(browser, DOSA).items[0].eta_minutes
    far = {"point": "device", "lat": 13.09, "lng": 77.5946}  # 13 km north of the middle
    assert move(browser, "Bengaluru", **far).status_code == 200
    assert saved_cart(browser).items[0].eta_minutes != before
    assert move(browser, "Bengaluru", point="default").status_code == 200
    assert saved_cart(browser).items[0].eta_minutes == before


def test_the_setup_does_not_take_clear_cart(seeded):
    newcomer = new_browser()
    sign_up(newcomer)
    assert set_up(newcomer, clear_cart=True).status_code == 422


# Many changes at the same moment


def test_no_add_is_lost(browser):
    user_id = user_id_of(browser)

    def add_one(_):
        with transaction() as db:
            add_to_cart(db, user_id, DOSA)

    with ThreadPoolExecutor(10) as pool:
        list(pool.map(add_one, range(30)))
    answer = saved_cart(browser)
    assert contents(answer) == {DOSA: 30}
    assert answer.version == 31  # a new cart starts at 1


def test_the_limit_holds_when_many_add_at_once(browser):
    user_id = user_id_of(browser)

    def add_twenty(_):
        try:
            with transaction() as db:
                add_to_cart(db, user_id, DOSA, 20)
            return "added"
        except AppError as error:
            return error.code

    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(add_twenty, range(5)))
    assert sorted(results) == ["QUANTITY_LIMIT"] * 3 + ["added"] * 2
    assert contents(saved_cart(browser)) == {DOSA: 40}


def test_a_refused_swap_saves_nothing(browser):
    add_saved(browser, DOSA, 2)
    with transaction() as db:
        remember_allergies(db, user_id_of(browser), ["peanut"])
    with pytest.raises(AppError), transaction() as db:
        add_to_cart(db, user_id_of(browser), "D0010", replaces_dish_id=DOSA)
    assert contents(saved_cart(browser)) == {DOSA: 2}
