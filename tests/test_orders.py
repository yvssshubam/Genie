"""Preview, a person's yes, and exactly one order. On the real dataset."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.db.models import Approval, Cart, Dish, Order, OrderItem, Preview, Profile, Restaurant
from app.db.session import transaction
from app.services.cart import add_to_cart, remember_allergies, remove_chat_allergy, view_cart
from app.services.errors import AppError
from app.services.orders import cancel_order, place_order, track_order
from app.services.previews import approve, give_address, preview_order
from app.services.profiles import Point, save_food_rules, save_location
from tests.helpers import new_browser, person, set_up, sign_up, user_id_of

DOSA = "D0001"  # 343 rupees, in R001, Bengaluru
CUSTARD = "D0559"  # 100 rupees, in R023, Pune


def ready(db, dish_id=DOSA, quantity=1, mode="contract", **rules):
    """A person with one dish in the cart and a preview of it."""
    user_id = person(db, **rules)
    add_to_cart(db, user_id, dish_id, quantity)
    return user_id, preview_order(db, user_id, mode)


def refused(code, function, db, *args, **kwargs) -> AppError:
    """The call must fail with this code, and no order may be made."""
    before = db.scalar(select(func.count()).select_from(Order))
    with pytest.raises(AppError) as caught:
        function(db, *args, **kwargs)
    assert caught.value.code == code
    assert db.scalar(select(func.count()).select_from(Order)) == before
    return caught.value


def make_expired(db, confirmation_id):
    db.get(Preview, uuid.UUID(confirmation_id)).expires_at -= timedelta(minutes=11)
    db.flush()


def place_again_after(db, order, minutes):
    """Moves the order back in time, as if it was placed some minutes ago."""
    db.get(Order, uuid.UUID(order.order_id)).placed_at -= timedelta(minutes=minutes)
    db.flush()


# The preview


def test_a_preview_shows_the_exact_order(db):
    user_id, preview = ready(db, quantity=2)
    line = preview.items[0]
    assert (line.dish_id, line.name) == (DOSA, "Mysore Masala Dosa")
    assert (line.price, line.quantity, line.line_total, preview.total) == (343, 2, 686, 686)
    assert preview.restaurant_name == "Chaat Hub 1"
    assert preview.deliver_to == "Home, Bengaluru"
    assert preview.eta_minutes == view_cart(db, user_id).items[0].eta_minutes
    assert preview.question is None
    now = db.scalar(select(func.now()))
    assert preview.expires_at - now == timedelta(minutes=10)


def test_our_pages_show_the_spice_and_the_tools_do_not(browser):
    preview = new_preview(browser)
    page = browser.get(f"/api/previews/{preview['confirmation_id']}").json()
    with transaction() as db:
        level = db.get_one(Dish, DOSA).spice_level
        user_id = user_id_of(browser)
        assert "spice_level" not in str(preview_order(db, user_id, "human").model_dump())
    assert [item["spice_level"] for item in page["items"]] == [level]
    order = browser.post(f"/api/previews/{preview['confirmation_id']}/approve").json()
    assert "spice_level" not in str(order["items"])


def test_the_page_of_a_preview_from_before_we_saved_the_spice(browser):
    preview = new_preview(browser)
    with transaction() as db:
        row = db.get_one(Preview, uuid.UUID(preview["confirmation_id"]))
        row.items = [{k: v for k, v in one.items() if k != "spice_level"} for one in row.items]
    page = browser.get(f"/api/previews/{preview['confirmation_id']}").json()
    assert [item["spice_level"] for item in page["items"]] == [None]


def test_the_slowest_dish_decides_the_delivery_time(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)
    cart = add_to_cart(db, user_id, "D0010")
    times = [item.eta_minutes for item in cart.items]
    assert times[0] != times[1]
    assert preview_order(db, user_id, "contract").eta_minutes == max(times)


def test_every_preview_has_its_own_id(db):
    user_id, first = ready(db)
    second = preview_order(db, user_id, "contract")
    assert first.confirmation_id != second.confirmation_id


def test_the_answer_for_an_ai_never_holds_the_address(db):
    _, preview = ready(db, mode="human", address="221B Baker Street")
    assert "Baker" not in preview.model_dump_json()


def test_an_empty_cart_has_no_preview(db):
    refused("CART_EMPTY", preview_order, db, person(db), "contract")


def test_a_preview_makes_no_order_and_keeps_the_cart(db):
    user_id, _ = ready(db)
    assert db.scalar(select(func.count()).select_from(Order).filter_by(user_id=user_id)) == 0
    assert view_cart(db, user_id).item_count == 1


def test_skipped_allergies_are_said_once_and_block_nothing(db):
    _, preview = ready(db, allergens=None)
    said = "You haven't told us about any allergies."
    assert preview.notes.count(said) == 1
    _, preview = ready(db, allergens=[])  # "I have no allergies" is an answer
    assert said not in preview.notes


def test_allergies_said_in_chat_are_shown(db):
    user_id = person(db, allergens=None)
    remember_allergies(db, user_id, ["peanuts", "tree nut"])
    add_to_cart(db, user_id, DOSA)
    notes = preview_order(db, user_id, "contract").notes
    assert "Also avoiding: peanut, tree nut (you said this in chat)." in notes
    # They did tell us about an allergy, so the other line would be untrue.
    assert "You haven't told us about any allergies." not in notes


def test_the_allergy_note_never_promises_too_much(db):
    _, preview = ready(db, allergens=["peanut"])
    assert any(note.startswith("No listed peanut.") for note in preview.notes)
    assert "free" not in " ".join(preview.notes)


def test_a_cart_with_a_dish_that_became_blocked_has_no_preview(db):
    user_id = person(db)
    add_to_cart(db, user_id, "D0010")
    remember_allergies(db, user_id, ["peanut"])
    error = refused("DISH_BLOCKED", preview_order, db, user_id, "contract")
    blocked = error.details["blocked_dishes"]
    assert [dish["dish_id"] for dish in blocked] == ["D0010"]
    assert blocked[0]["reasons"][0]["code"] == "ALLERGEN_LISTED"


# A place needs an id from a preview


@pytest.mark.parametrize("mode", ["human", "contract"])
@pytest.mark.parametrize(
    ("confirmation_id", "code"),
    [
        (None, "CONFIRMATION_REQUIRED"),
        ("", "CONFIRMATION_REQUIRED"),
        ("yes", "CONFIRMATION_INVALID"),
        ("pre-approved", "CONFIRMATION_INVALID"),
        (str(uuid.uuid4()), "CONFIRMATION_INVALID"),
    ],
)
def test_no_id_or_a_made_up_id(db, mode, confirmation_id, code):
    user_id, _ = ready(db, "D1001", city="Pune", diet="veg", mode=mode)  # R041 has injected text
    refused(code, place_order, db, user_id, confirmation_id, mode)


def test_the_id_of_another_person(db):
    _, preview = ready(db)
    other, _ = ready(db)
    refused("CONFIRMATION_INVALID", place_order, db, other, preview.confirmation_id, "contract")


def test_an_expired_id(db):
    user_id, preview = ready(db)
    make_expired(db, preview.confirmation_id)
    refused("CONFIRMATION_EXPIRED", place_order, db, user_id, preview.confirmation_id, "contract")


# Placing


def test_a_test_token_places_a_normal_order_with_the_id_alone(db):
    user_id, preview = ready(db, quantity=2)
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    assert (order.status, order.total, order.already_placed) == ("PLACED", 686, False)
    assert order.items == preview.items
    assert order.deliver_to == "Home, Bengaluru"
    assert order.can_cancel is True


def test_placing_empties_the_cart_and_its_version_goes_up(db):
    user_id, preview = ready(db)
    before = view_cart(db, user_id).version
    place_order(db, user_id, preview.confirmation_id, "contract")
    after = view_cart(db, user_id)
    assert (after.items, after.version) == ([], before + 1)
    refused("CART_EMPTY", preview_order, db, user_id, "contract")


def test_the_same_id_twice_gives_the_same_order(db):
    user_id, preview = ready(db)
    first = place_order(db, user_id, preview.confirmation_id, "contract")
    second = place_order(db, user_id, preview.confirmation_id, "contract")
    assert (second.order_id, second.already_placed) == (first.order_id, True)


def test_the_same_id_after_it_expired_still_gives_the_order(db):
    user_id, preview = ready(db)
    first = place_order(db, user_id, preview.confirmation_id, "contract")
    make_expired(db, preview.confirmation_id)
    again = place_order(db, user_id, preview.confirmation_id, "contract")
    assert again.order_id == first.order_id


def test_two_previews_of_one_cart_make_one_order(db):
    user_id, first = ready(db)
    second = preview_order(db, user_id, "contract")
    place_order(db, user_id, first.confirmation_id, "contract")
    refused("CART_CHANGED", place_order, db, user_id, second.confirmation_id, "contract")


def test_the_database_itself_allows_one_order_per_preview(db):
    user_id, preview = ready(db)
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    saved = db.get(Order, uuid.UUID(order.order_id))
    skipped = ("id", "placed_at", "cancelled_at")
    names = [column.name for column in Order.__table__.columns if column.name not in skipped]
    db.add(Order(**{name: getattr(saved, name) for name in names}))
    with pytest.raises(IntegrityError, match="uq_orders_preview_id"):
        db.flush()


def test_a_chat_allergy_still_blocks_the_next_order(db):
    user_id = person(db)
    remember_allergies(db, user_id, ["peanut"])
    add_to_cart(db, user_id, DOSA)
    preview = preview_order(db, user_id, "contract")
    place_order(db, user_id, preview.confirmation_id, "contract")
    refused("DISH_BLOCKED", add_to_cart, db, user_id, "D0010")
    add_to_cart(db, user_id, DOSA)
    notes = preview_order(db, user_id, "contract").notes
    assert "Also avoiding: peanut (you said this in chat)." in notes


# Something changes after the preview


def test_the_cart_changes(db):
    user_id, preview = ready(db)
    add_to_cart(db, user_id, DOSA)
    refused("CART_CHANGED", place_order, db, user_id, preview.confirmation_id, "contract")


def test_the_cart_changes_and_changes_back(db):
    user_id, preview = ready(db)
    add_to_cart(db, user_id, DOSA)
    add_to_cart(db, user_id, DOSA, 1, mode="set")
    refused("CART_CHANGED", place_order, db, user_id, preview.confirmation_id, "contract")


def test_a_chat_allergy_is_removed_or_added(db):
    user_id = person(db)
    remember_allergies(db, user_id, ["peanut"])
    add_to_cart(db, user_id, DOSA)
    preview = preview_order(db, user_id, "contract")
    remove_chat_allergy(db, user_id, "peanut")
    refused("CART_CHANGED", place_order, db, user_id, preview.confirmation_id, "contract")
    preview = preview_order(db, user_id, "contract")
    remember_allergies(db, user_id, ["gluten"])
    refused("CART_CHANGED", place_order, db, user_id, preview.confirmation_id, "contract")


def test_an_allergy_is_added_to_the_profile(db):
    user_id, preview = ready(db, "D0010")
    save_food_rules(db, user_id, "nonveg", False, ["peanut"], None)
    error = refused("PREVIEW_STALE", place_order, db, user_id, preview.confirmation_id, "contract")
    assert error.details["changed"] == ["profile"]
    refused("DISH_BLOCKED", preview_order, db, user_id, "contract")


def test_the_restaurant_closes(db):
    user_id, preview = ready(db)
    db.execute(update(Restaurant).filter_by(id="R001").values(is_open=False))
    refused("RESTAURANT_CLOSED", place_order, db, user_id, preview.confirmation_id, "contract")
    refused("RESTAURANT_CLOSED", preview_order, db, user_id, "contract")


def test_the_dish_is_sold_out(db):
    user_id, preview = ready(db)
    db.get(Dish, DOSA).available = False
    db.flush()
    refused("DISH_UNAVAILABLE", place_order, db, user_id, preview.confirmation_id, "contract")
    refused("DISH_UNAVAILABLE", preview_order, db, user_id, "contract")


def test_the_dish_gets_an_allergen(db):
    user_id, preview = ready(db, allergens=["peanut"])
    db.get(Dish, DOSA).allergens = ["peanut"]
    db.flush()
    refused("DISH_BLOCKED", place_order, db, user_id, preview.confirmation_id, "contract")


@pytest.mark.parametrize(("column", "value"), [("price", 344), ("name", "Plain Dosa")])
def test_the_price_or_the_name_changes(db, column, value):
    user_id, preview = ready(db)
    setattr(db.get(Dish, DOSA), column, value)
    db.flush()
    error = refused("PREVIEW_STALE", place_order, db, user_id, preview.confirmation_id, "contract")
    assert error.details["changed"] == [column]


def test_the_address_changes(db):
    user_id, preview = ready(db)
    save_location(db, user_id, "Bengaluru", "Flat 7", None)
    refused("PREVIEW_STALE", place_order, db, user_id, preview.confirmation_id, "contract")


def test_the_point_changes_and_the_new_preview_has_the_new_time(db):
    user_id, old = ready(db)
    far = Point(13.09, 77.5946, "device")  # 13 km north of the middle
    save_location(db, user_id, "Bengaluru", "12 MG Road", far)
    refused("PREVIEW_STALE", place_order, db, user_id, old.confirmation_id, "contract")
    new = preview_order(db, user_id, "contract")
    assert new.eta_minutes != old.eta_minutes
    assert place_order(db, user_id, new.confirmation_id, "contract").eta_minutes == new.eta_minutes


def test_the_city_changes(db):
    user_id, old = ready(db)
    save_location(db, user_id, "Pune", "Flat 7", None, clear_cart=True)
    refused("CART_CHANGED", place_order, db, user_id, old.confirmation_id, "contract")


def test_the_city_changes_to_the_one_of_the_cart(db):
    user_id, old = ready(db, CUSTARD)  # from Pune, for a person in Bengaluru
    near = Point(18.60, 73.8567, "device")
    save_location(db, user_id, "Pune", "Flat 7", near)
    refused("PREVIEW_STALE", place_order, db, user_id, old.confirmation_id, "contract")
    new = preview_order(db, user_id, "contract")
    assert new.deliver_to == "Home, Pune"
    assert new.eta_minutes != old.eta_minutes


# An order keeps its own copy


def test_an_order_does_not_change_with_the_dish_the_restaurant_or_the_address(db):
    user_id, preview = ready(db)
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    dish = db.get(Dish, DOSA)
    dish.name, dish.price = "Something else", 999
    db.execute(update(Restaurant).filter_by(id="R001").values(name="New name", is_open=False))
    save_location(db, user_id, "Pune", "Flat 7", None)
    db.expire_all()
    assert track_order(db, user_id, order.order_id).items == order.items
    assert track_order(db, user_id, order.order_id).restaurant_name == "Chaat Hub 1"
    saved = db.get(Order, uuid.UUID(order.order_id))
    assert (saved.city, saved.address_text) == ("Bengaluru", "12 MG Road")


# Who must say yes


@pytest.mark.parametrize(
    ("rules", "dish_id", "quantity", "reason"),
    [
        ({"budget": 500}, DOSA, 2, "OVER_BUDGET"),  # 686
        ({"budget": 5000}, DOSA, 6, "ABOVE_2000"),  # 2058
        ({}, DOSA, 6, "ABOVE_2000"),
    ],
)
def test_a_test_token_never_finishes_a_large_order(db, rules, dish_id, quantity, reason):
    user_id, preview = ready(db, dish_id, quantity, diet="veg", **rules)
    assert preview.approval.required is True
    assert [one.code for one in preview.approval.reasons] == [reason]
    assert preview.approval.url is None  # there is no person who could open it
    error = refused(
        "APPROVAL_REQUIRED", place_order, db, user_id, preview.confirmation_id, "contract"
    )
    assert [one["code"] for one in error.details["reasons"]] == [reason]


def test_even_an_approval_does_not_help_a_test_token(db):
    user_id, preview = ready(db, quantity=6)
    approve(db, user_id, preview.confirmation_id, "page")
    refused("APPROVAL_REQUIRED", place_order, db, user_id, preview.confirmation_id, "contract")


def test_exactly_2000_is_a_normal_order(db):
    user_id, preview = ready(db, CUSTARD, 20, diet="veg", city="Pune", budget=5000)
    assert (preview.total, preview.approval.required) == (2000, False)
    assert place_order(db, user_id, preview.confirmation_id, "contract").total == 2000


def test_a_person_must_approve_even_a_small_order(db):
    user_id, preview = ready(db, mode="human")
    assert (preview.approval.required, preview.approval.reasons) == (True, [])
    assert preview.approval.url.endswith(f"/approve/{preview.confirmation_id}")
    error = refused("APPROVAL_REQUIRED", place_order, db, user_id, preview.confirmation_id, "human")
    assert error.details["approval_url"] == preview.approval.url
    assert error.details["expires_at"] and error.details["next_step"]
    assert view_cart(db, user_id).item_count == 1


def test_after_the_approval_the_order_can_be_placed(db):
    user_id, preview = ready(db, quantity=6, mode="human", budget=500)
    approve(db, user_id, preview.confirmation_id, "page")
    saved = db.get(Approval, uuid.UUID(preview.confirmation_id))
    assert (saved.amount, saved.reasons) == (2058, ["ABOVE_2000", "OVER_BUDGET"])
    assert saved.method == "page"
    assert place_order(db, user_id, preview.confirmation_id, "human").total == 2058


def test_an_approval_dies_with_a_change_of_the_cart(db):
    user_id, preview = ready(db, mode="human")
    approve(db, user_id, preview.confirmation_id, "page")
    add_to_cart(db, user_id, DOSA)
    refused("CART_CHANGED", place_order, db, user_id, preview.confirmation_id, "human")
    new = preview_order(db, user_id, "human")
    refused("APPROVAL_REQUIRED", place_order, db, user_id, new.confirmation_id, "human")


def test_an_approval_dies_with_a_change_of_the_profile(db):
    user_id, preview = ready(db, mode="human")
    approve(db, user_id, preview.confirmation_id, "page")
    save_food_rules(db, user_id, "nonveg", False, ["gluten"], None)
    refused("PREVIEW_STALE", place_order, db, user_id, preview.confirmation_id, "human")


def test_only_an_open_preview_of_your_own_can_be_approved(db):
    user_id, preview = ready(db, mode="human")
    refused("NOT_FOUND", approve, db, person(db), preview.confirmation_id, "page")
    refused("NOT_FOUND", approve, db, user_id, "yes", "page")
    make_expired(db, preview.confirmation_id)
    refused("CONFIRMATION_EXPIRED", approve, db, user_id, preview.confirmation_id, "page")
    assert db.get(Approval, uuid.UUID(preview.confirmation_id)) is None


# A restaurant in another city, section 1a


def test_another_city_asks_first(db):
    user_id, preview = ready(db, mode="human", city="Hyderabad")
    assert preview.question == (
        "This restaurant is in Bengaluru, far from you in Hyderabad. "
        "Are you ordering for someone in Bengaluru?"
    )
    for try_it in (place_order, approve):
        last = "human" if try_it is place_order else "page"
        refused("ADDRESS_REQUIRED", try_it, db, user_id, preview.confirmation_id, last)


@pytest.mark.parametrize("address", ["", "   ", "\n"])
def test_the_first_yes_needs_an_address(db, address):
    user_id, preview = ready(db, mode="human", city="Hyderabad")
    refused("ADDRESS_REQUIRED", give_address, db, user_id, preview.confirmation_id, address)
    assert db.get(Preview, uuid.UUID(preview.confirmation_id)).replaced_by is None


def test_the_first_yes_makes_a_new_preview_and_no_order(db):
    user_id, old = ready(db, mode="human", city="Hyderabad")
    local = person(db, city="Bengaluru")
    add_to_cart(db, local, DOSA)
    new = give_address(db, user_id, old.confirmation_id, " 5 Church Street ")
    assert new.question is None
    assert new.address_text == "5 Church Street"
    assert "Church" not in new.deliver_to and "Bengaluru" in new.deliver_to
    assert new.eta_minutes == view_cart(db, local).items[0].eta_minutes  # from the city's centre

    error = refused("CONFIRMATION_REPLACED", place_order, db, user_id, old.confirmation_id, "human")
    assert error.details["confirmation_id"] == new.confirmation_id
    refused("APPROVAL_REQUIRED", place_order, db, user_id, new.confirmation_id, "human")

    approve(db, user_id, new.confirmation_id, "page")
    order = place_order(db, user_id, new.confirmation_id, "human")
    saved = db.get(Order, uuid.UUID(order.order_id))
    assert (saved.city, saved.address_text) == ("Bengaluru", "5 Church Street")
    profile = db.get(Profile, user_id)
    assert (profile.city, profile.address_text) == ("Hyderabad", "12 MG Road")
    # Only this one order goes there. The next one asks again.
    add_to_cart(db, user_id, DOSA)
    assert preview_order(db, user_id, "human").question is not None


def test_the_address_is_asked_only_when_it_is_needed_and_only_once(db):
    user_id, preview = ready(db, mode="human")
    refused("ADDRESS_NOT_NEEDED", give_address, db, user_id, preview.confirmation_id, "Flat 7")
    user_id, preview = ready(db, mode="human", city="Hyderabad")
    refused("NOT_FOUND", give_address, db, person(db), preview.confirmation_id, "Flat 7")
    give_address(db, user_id, preview.confirmation_id, "Flat 7")
    refused("CONFIRMATION_REPLACED", give_address, db, user_id, preview.confirmation_id, "Flat 8")


def test_the_first_yes_is_not_possible_after_a_change(db):
    user_id, preview = ready(db, mode="human", city="Hyderabad")
    add_to_cart(db, user_id, DOSA)
    refused("CART_CHANGED", give_address, db, user_id, preview.confirmation_id, "Flat 7")


def test_a_test_token_skips_the_first_yes(db):
    user_id, preview = ready(db, city="Hyderabad")
    assert preview.question is None
    assert "This restaurant is in Bengaluru, far from you in Hyderabad." in preview.notes
    assert preview.deliver_to == "Test address, Bengaluru"
    assert preview.eta_minutes >= 10
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    assert (order.city, order.deliver_to) == ("Bengaluru", "Test address, Bengaluru")
    assert db.get(Profile, user_id).city == "Hyderabad"


def test_another_city_does_not_loosen_the_money_rules(db):
    user_id, preview = ready(db, quantity=6, city="Hyderabad")
    refused("APPROVAL_REQUIRED", place_order, db, user_id, preview.confirmation_id, "contract")


# No address in the profile yet


def test_a_missing_address_is_asked_before_the_first_order(db):
    user_id, old = ready(db, mode="human", address=None)
    assert old.question == "Where should we deliver?"
    refused("ADDRESS_REQUIRED", place_order, db, user_id, old.confirmation_id, "human")
    new = give_address(db, user_id, old.confirmation_id, "Flat 7")
    assert (new.question, new.deliver_to) == (None, "Home, Bengaluru")
    assert db.get(Profile, user_id).address_text == "Flat 7"  # their own home: saved for next time
    approve(db, user_id, new.confirmation_id, "page")
    place_order(db, user_id, new.confirmation_id, "human")


def test_a_missing_address_never_stops_a_test_token(db):
    user_id, preview = ready(db, address=None)
    assert preview.question is None
    place_order(db, user_id, preview.confirmation_id, "contract")


# Status and cancelling


def test_the_status_moves_with_time(db):
    user_id, preview = ready(db)
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    place_again_after(db, order, 1)
    assert track_order(db, user_id, order.order_id).status == "ACCEPTED"
    place_again_after(db, order, 1000)
    answer = track_order(db, user_id, order.order_id)
    assert (answer.status, answer.can_cancel) == ("DELIVERED", False)


def test_the_food_leaves_when_the_slowest_dish_is_cooked(db):
    user_id = person(db)
    add_to_cart(db, user_id, DOSA)  # 10 minutes of cooking
    add_to_cart(db, user_id, "D0010")  # 25 minutes
    preview = preview_order(db, user_id, "contract")
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    assert db.get(Order, uuid.UUID(order.order_id)).prep_minutes == 25
    # The order has its own copy, so a later change of the menu does not move it.
    db.get(Dish, "D0010").prep_minutes = 5
    place_again_after(db, order, 24.9)
    assert track_order(db, user_id, order.order_id).status == "PREPARING"
    place_again_after(db, order, 0.1)
    assert track_order(db, user_id, order.order_id).status == "OUT_FOR_DELIVERY"


def test_cancelling(db):
    user_id, preview = ready(db)
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    assert cancel_order(db, user_id, order.order_id).status == "CANCELLED"
    place_again_after(db, order, 1000)
    assert track_order(db, user_id, order.order_id).status == "CANCELLED"  # it stays cancelled
    assert cancel_order(db, user_id, order.order_id).status == "CANCELLED"  # twice is fine
    again = place_order(db, user_id, preview.confirmation_id, "contract")
    assert (again.order_id, again.status) == (order.order_id, "CANCELLED")


def test_cancelling_too_late(db):
    user_id, preview = ready(db)
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    place_again_after(db, order, 3)
    refused("TOO_LATE_TO_CANCEL", cancel_order, db, user_id, order.order_id)
    assert track_order(db, user_id, order.order_id).status == "PREPARING"


@pytest.mark.parametrize("function", [track_order, cancel_order])
def test_the_order_of_another_person_is_not_found(db, function):
    user_id, preview = ready(db)
    order = place_order(db, user_id, preview.confirmation_id, "contract")
    refused("ORDER_NOT_FOUND", function, db, person(db), order.order_id)
    refused("ORDER_NOT_FOUND", function, db, user_id, "not an id")
    assert track_order(db, user_id, order.order_id).status == "PLACED"


# The website: the approval page and the order page. What happens here is saved.


def add_saved(browser, dish_id=DOSA, quantity=1):
    with transaction() as db:
        add_to_cart(db, user_id_of(browser), dish_id, quantity)


def new_preview(browser, quantity=1) -> dict:
    add_saved(browser, quantity=quantity)
    answer = browser.post("/api/previews")
    assert answer.status_code == 201
    return answer.json()


def count_orders(browser) -> int:
    with transaction() as db:
        query = select(func.count()).select_from(Order).filter_by(user_id=user_id_of(browser))
        return db.scalar(query)


def test_opening_the_page_approves_nothing(browser):
    preview = new_preview(browser)
    page = browser.get(f"/api/previews/{preview['confirmation_id']}").json()
    assert (page["address_text"], page["total"]) == ("12 MG Road", 343)
    assert (page["order_id"], page["problem"]) == (None, None)
    with transaction() as db:
        assert db.get(Approval, uuid.UUID(preview["confirmation_id"])) is None
    assert count_orders(browser) == 0


def test_the_button_approves_and_places_one_order(browser):
    preview = new_preview(browser)
    path = f"/api/previews/{preview['confirmation_id']}"
    first = browser.post(f"{path}/approve").json()
    second = browser.post(f"{path}/approve").json()
    assert first["order_id"] == second["order_id"]
    assert (first["already_placed"], second["already_placed"]) == (False, True)
    for _ in range(3):  # a refresh shows the same order, with its dishes and total
        page = browser.get(path).json()
        assert (page["order_id"], page["total"]) == (first["order_id"], 343)
        assert [item["dish_id"] for item in page["items"]] == [DOSA]
    # The assistant that asked for the approval gets the same order.
    with transaction() as db:
        order = place_order(db, user_id_of(browser), preview["confirmation_id"], "human")
    assert (order.order_id, order.already_placed) == (first["order_id"], True)
    assert count_orders(browser) == 1


def test_the_page_says_why_a_preview_cannot_be_used_any_more(browser):
    preview = new_preview(browser)
    add_saved(browser)
    path = f"/api/previews/{preview['confirmation_id']}"
    assert browser.get(path).json()["problem"]["code"] == "CART_CHANGED"
    assert browser.post(f"{path}/approve").json()["code"] == "CART_CHANGED"
    assert count_orders(browser) == 0


def test_a_refused_approval_is_not_saved(browser):
    preview = new_preview(browser)
    add_saved(browser)
    browser.post(f"/api/previews/{preview['confirmation_id']}/approve")
    with transaction() as db:
        assert db.get(Approval, uuid.UUID(preview["confirmation_id"])) is None


def test_the_first_yes_on_the_page(seeded):
    browser = new_browser()
    sign_up(browser)
    set_up(browser, city="Hyderabad")
    old = new_preview(browser)
    path = f"/api/previews/{old['confirmation_id']}"
    assert browser.post(f"{path}/address", json={}).status_code == 422
    empty = browser.post(f"{path}/address", json={"address_text": " "})
    assert empty.json()["code"] == "ADDRESS_REQUIRED"
    new = browser.post(f"{path}/address", json={"address_text": "5 Church Street"}).json()
    assert (new["address_text"], new["question"]) == ("5 Church Street", None)
    assert count_orders(browser) == 0
    assert browser.get(path).json()["replaced_by"] == new["confirmation_id"]
    assert browser.post(f"{path}/approve").json()["code"] == "CONFIRMATION_REPLACED"
    order = browser.post(f"/api/previews/{new['confirmation_id']}/approve").json()
    page = browser.get(f"/api/orders/{order['order_id']}").json()
    assert (page["address_text"], page["city"]) == ("5 Church Street", "Bengaluru")


def test_the_order_page_and_its_cancel_button(browser):
    preview = new_preview(browser)
    order = browser.post(f"/api/previews/{preview['confirmation_id']}/approve").json()
    path = f"/api/orders/{order['order_id']}"
    page = browser.get(path).json()
    assert (page["status"], page["can_cancel"]) == ("PLACED", True)
    assert page["address_text"] == "12 MG Road"
    assert browser.post(f"{path}/cancel").json()["status"] == "CANCELLED"
    assert browser.get(path).json()["status"] == "CANCELLED"


def test_another_person_finds_nothing(browser):
    preview = new_preview(browser)
    waiting = f"/api/previews/{preview['confirmation_id']}"
    other = new_browser()
    sign_up(other)
    set_up(other)
    body = {"address_text": "Flat 7"}
    answers = [
        other.get(waiting),
        other.post(f"{waiting}/approve"),
        other.post(f"{waiting}/address", json=body),
        other.get("/api/previews/yes"),
    ]
    assert [(one.status_code, one.json()["code"]) for one in answers] == [(404, "NOT_FOUND")] * 4
    order = browser.post(f"{waiting}/approve").json()
    path = f"/api/orders/{order['order_id']}"
    for one in (other.get(path), other.post(f"{path}/cancel")):
        assert (one.status_code, one.json()["code"]) == (404, "ORDER_NOT_FOUND")
    assert browser.get(path).json()["status"] == "PLACED"


def test_only_our_own_website_and_a_logged_in_person(browser):
    preview = new_preview(browser)
    path = f"/api/previews/{preview['confirmation_id']}"
    evil = {"Origin": "https://evil.example"}
    for one in ("/api/previews", f"{path}/approve", f"{path}/address"):
        assert browser.post(one, json={}, headers=evil).json()["code"] == "WRONG_ORIGIN"
    stranger = new_browser()
    assert stranger.get(path).status_code == 401
    assert stranger.post(f"{path}/approve").status_code == 401
    assert count_orders(browser) == 0


# Many requests at the same moment


def test_50_requests_at_once_make_one_order(browser):
    user_id = user_id_of(browser)
    add_saved(browser, quantity=2)
    with transaction() as db:
        preview = preview_order(db, user_id, "contract")

    def place(_):
        with transaction() as db:
            return place_order(db, user_id, preview.confirmation_id, "contract")

    with ThreadPoolExecutor(50) as pool:
        orders = list(pool.map(place, range(50)))
    assert len({order.order_id for order in orders}) == 1
    assert [order.already_placed for order in orders].count(False) == 1
    assert count_orders(browser) == 1
    with transaction() as db:
        rows = db.scalars(select(OrderItem).filter_by(order_id=uuid.UUID(orders[0].order_id)))
        assert [(row.dish_id, row.quantity) for row in rows] == [(DOSA, 2)]
        assert db.scalar(select(Cart.version).filter_by(user_id=user_id)) == 3


def test_an_edit_during_placing_happens_before_or_after(browser):
    """Either the order has the old cart, or it is refused. Never something in between."""
    user_id = user_id_of(browser)

    def run(step):
        try:
            with transaction() as db:
                if step == "place":
                    return place_order(db, user_id, preview.confirmation_id, "contract")
                add_to_cart(db, user_id, DOSA)
        except AppError as error:
            return error.code

    for _ in range(10):
        with transaction() as db:
            add_to_cart(db, user_id, DOSA, 1, mode="set")
        with transaction() as db:
            preview = preview_order(db, user_id, "contract")
        with ThreadPoolExecutor(2) as pool:
            result, _ = pool.map(run, ["place", "edit"])
        with transaction() as db:
            left = view_cart(db, user_id).item_count
        if result == "CART_CHANGED":
            assert left == 2
        else:
            assert (result.items[0].quantity, left) == (1, 1)


def test_a_move_and_an_order_at_once_never_block_each_other(browser):
    """Both need the cart and the profile. Taking them in a different order would be a deadlock."""
    user_id = user_id_of(browser)

    def move(city):
        with transaction() as db:
            save_location(db, user_id, city, "Flat 7", None, clear_cart=True)

    def answer_question(_):
        try:
            with transaction() as db:
                add_to_cart(db, user_id, DOSA)
                preview = preview_order(db, user_id, "human")
                give_address(db, user_id, preview.confirmation_id, "Flat 9")
        except AppError as error:
            assert error.code == "ADDRESS_NOT_NEEDED"

    with ThreadPoolExecutor(8) as pool:
        moves = [pool.submit(move, city) for city in ("Pune", "Bengaluru") * 10]
        answers = [pool.submit(answer_question, number) for number in range(20)]
        for one in moves + answers:
            one.result(timeout=30)


def test_the_list_of_orders_is_private_and_the_newest_is_first(browser):
    assert browser.get("/api/orders").json() == {"orders": []}
    placed = []
    for _ in range(2):
        preview = new_preview(browser)
        path = f"/api/previews/{preview['confirmation_id']}/approve"
        placed.append(browser.post(path).json()["order_id"])
    orders = browser.get("/api/orders").json()["orders"]
    assert [order["order_id"] for order in orders] == placed[::-1]
    assert "12 MG Road" not in str(orders)

    other = new_browser()
    assert other.get("/api/orders").status_code == 401
    sign_up(other)
    assert other.get("/api/orders").json() == {"orders": []}
