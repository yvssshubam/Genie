"""Food rules and the delivery place, through the website's own routes."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Profile, User
from app.policy.location import CITY_POINTS, distance_km, nearest_city
from app.seed import read_json
from tests.helpers import PASSWORD, new_browser, new_email, sign_up

pytestmark = pytest.mark.usefixtures("seeded")

RULES = {"diet": "veg", "no_allergies": False, "allergies": ["peanuts"], "budget": 400}
PUNE = CITY_POINTS["Pune"]
FIVE_KM_NORTH = 5 / 111.2  # in degrees of latitude
NEAR_PUNE = {"point": "device", "lat": PUNE[0] + FIVE_KM_NORTH, "lng": PUNE[1]}
JAIPUR = {"point": "device", "lat": 26.9124, "lng": 75.7873}


@pytest.fixture
def browser():
    """A new user in Bengaluru, logged in."""
    browser = new_browser()
    assert sign_up(browser).status_code == 201
    return browser


def profile(browser) -> dict:
    return browser.get("/api/me").json()["profile"]


def save_rules(browser, **changes):
    return browser.put("/api/profile/food-rules", json=RULES | changes)


def save_place(browser, city="Bengaluru", address_text="12 MG Road", point="keep", **changes):
    body = {"city": city, "address_text": address_text, "point": point, **changes}
    return browser.put("/api/profile/location", json=body)


def saved_point(engine, browser) -> tuple[float, float]:
    """The coordinates are private, so they are read from the database, not from a route."""
    email = browser.get("/api/me").json()["email"]
    with Session(engine) as db:
        row = db.scalar(select(Profile).join(User).where(User.email == email))
        return row.lat, row.lng


# Food rules


def test_nothing_is_assumed_for_a_new_user(browser):
    new = profile(browser)
    assert new["diet"] is None
    assert new["allergens"] is None  # not the same as an empty list, which means "none"
    assert new["budget"] is None
    assert new["food_rules_done"] is False
    assert new["version"] == 1


def test_rules_are_saved(browser):
    assert save_rules(browser, allergies=["groundnut", "sesame"]).status_code == 200
    saved = profile(browser)
    assert (saved["diet"], saved["budget"]) == ("veg", 400)
    assert saved["allergens"] == ["peanut"]
    assert saved["other_allergies"] == ["sesame"]
    assert saved["food_rules_done"] is True


def test_no_allergies_is_a_choice(browser):
    save_rules(browser, no_allergies=True, allergies=[])
    saved = profile(browser)
    assert saved["allergens"] == saved["other_allergies"] == []
    assert saved["food_rules_done"] is True


@pytest.mark.parametrize(
    "changes",
    [
        {"no_allergies": False, "allergies": []},  # nothing chosen
        {"no_allergies": False, "allergies": [" , "]},  # looks filled in, but is empty
        {"no_allergies": True, "allergies": ["milk"]},  # both chosen
    ],
)
def test_unclear_allergies_are_refused(browser, changes):
    response = save_rules(browser, **changes)
    assert response.status_code == 422
    assert response.json()["code"] == "ALLERGIES_NOT_CLEAR"
    assert profile(browser)["version"] == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"diet": "keto"},
        {"diet": None},
        {"budget": 0},
        {"budget": -5},
        {"budget": 99.5},
        {"allergies": ["bad\x00text"]},
        {"allergies": ["x" * 101]},
        {"user_id": "someone-else"},
        {"version": 99},
    ],
)
def test_wrong_rules_are_refused(browser, changes):
    assert save_rules(browser, **changes).status_code == 422
    assert profile(browser)["version"] == 1


@pytest.mark.parametrize("missing", ["diet", "no_allergies"])
def test_diet_and_no_allergies_must_be_sent(browser, missing):
    body = {name: value for name, value in RULES.items() if name != missing}
    assert browser.put("/api/profile/food-rules", json=body).status_code == 422


def test_budget_is_optional(browser):
    assert save_rules(browser, budget=None).status_code == 200


def test_the_version_goes_up_on_every_real_change(browser):
    save_rules(browser)
    assert profile(browser)["version"] == 2
    save_rules(browser)  # the same values again
    assert profile(browser)["version"] == 2
    save_rules(browser, budget=500)
    assert profile(browser)["version"] == 3
    save_place(browser, address_text="14 MG Road")
    assert profile(browser)["version"] == 4


# One person at a time


def test_one_user_cannot_change_or_see_another(browser):
    other = new_browser()
    sign_up(other, address_text="Secret Street 9")
    before = profile(other)

    save_rules(browser)
    save_place(browser, city="Pune")

    assert profile(other) == before
    assert "Secret Street" not in browser.get("/api/me").text


def test_a_visitor_who_is_not_logged_in_gets_nothing():
    visitor = new_browser()
    assert visitor.get("/api/me").status_code == 401
    assert save_rules(visitor).status_code == 401
    assert save_place(visitor).status_code == 401


def test_another_website_cannot_change_a_profile(browser):
    browser.headers["Origin"] = "https://evil.example"
    assert save_rules(browser).status_code == 403
    assert save_place(browser, city="Pune").status_code == 403
    assert profile(browser)["version"] == 1


# Delivery place


def test_sign_up_uses_the_middle_of_the_city(seeded, browser):
    new = profile(browser)
    assert new["delivery_label"] == "Home, Bengaluru"
    assert new["delivery_note"] == "Delivery time is measured from the centre of Bengaluru."
    assert new["location_source"] == "default"
    assert saved_point(seeded, browser) == CITY_POINTS["Bengaluru"]


def test_a_current_location_5_km_from_the_middle_is_used(seeded):
    browser = new_browser()
    assert sign_up(browser, city="Pune", **NEAR_PUNE).status_code == 201
    assert profile(browser)["location_source"] == "device"
    assert profile(browser)["delivery_note"] is None
    assert saved_point(seeded, browser) == (NEAR_PUNE["lat"], NEAR_PUNE["lng"])


def test_a_location_in_another_city_asks_which_one(seeded):
    browser, email = new_browser(), new_email()
    response = sign_up(browser, email, city="Bengaluru", **NEAR_PUNE)
    assert response.status_code == 409
    answer = response.json()
    assert answer["code"] == "CITY_MISMATCH"
    assert (answer["picked_city"], answer["location_city"]) == ("Bengaluru", "Pune")
    # No half-made account: the same email can still finish signing up, with either answer.
    assert sign_up(browser, email, city="Pune", **NEAR_PUNE).status_code == 201


def test_a_location_outside_the_six_cities(browser):
    for response in (sign_up(new_browser(), **JAIPUR), save_place(browser, **JAIPUR)):
        assert response.status_code == 422
        assert response.json()["code"] == "OUTSIDE_DELIVERY_AREA"
        assert all(city in response.json()["message"] for city in CITY_POINTS)
    assert profile(browser)["version"] == 1


def test_coordinates_sent_by_hand_that_do_not_match_the_city(browser):
    assert save_place(browser, city="Delhi", **NEAR_PUNE).status_code == 409
    assert profile(browser)["version"] == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"city": "Jaipur"},
        {"city": "bengaluru "},
        {"address_text": "   "},
        {"address_text": "x" * 301},
        {"address_text": "bad\x00text"},
        {"point": "device"},  # no coordinates
        {"point": "device", "lat": 12.97},  # only one
        {"point": "device", "lat": 91, "lng": 77},
        {"point": "device", "lat": 12, "lng": 181},
        {"point": "default", "lat": 12.97, "lng": 77.59},  # coordinates that would be ignored
        {"point": "somewhere"},
    ],
)
def test_wrong_places_are_refused(browser, changes):
    assert save_place(browser, **changes).status_code == 422
    assert profile(browser)["version"] == 1


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_coordinates_must_be_real_numbers(browser, number):
    text = f'{{"city":"Pune","address_text":"x","point":"device","lat":{number},"lng":73.8}}'
    response = browser.put(
        "/api/profile/location", content=text, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


def test_a_new_address_text_keeps_the_exact_point(seeded):
    browser = new_browser()
    sign_up(browser, city="Pune", **NEAR_PUNE)
    assert save_place(browser, city="Pune", address_text="Flat 7").status_code == 200
    assert profile(browser)["address_text"] == "Flat 7"
    assert saved_point(seeded, browser) == (NEAR_PUNE["lat"], NEAR_PUNE["lng"])


def test_a_new_city_starts_from_its_own_middle(seeded):
    browser = new_browser()
    sign_up(browser, city="Pune", **NEAR_PUNE)
    assert save_place(browser, city="Chennai").status_code == 200
    assert profile(browser)["delivery_label"] == "Home, Chennai"
    assert profile(browser)["location_source"] == "default"
    assert saved_point(seeded, browser) == CITY_POINTS["Chennai"]


def test_the_exact_point_can_be_given_up(seeded):
    browser = new_browser()
    sign_up(browser, city="Pune", **NEAR_PUNE)
    save_place(browser, city="Pune", point="default")
    assert saved_point(seeded, browser) == PUNE


def test_a_new_city_does_not_touch_the_food_rules(browser):
    save_rules(browser, allergies=["peanut", "sesame"])
    before = profile(browser)
    save_place(browser, city="Pune")
    after = profile(browser)
    for field in ("diet", "allergens", "other_allergies", "budget", "food_rules_done"):
        assert after[field] == before[field]


def test_coordinates_are_not_sent_back(browser):
    assert not {"lat", "lng"} & set(profile(browser))


# Distances


def test_the_cities_are_those_of_the_dataset_and_all_restaurants_are_inside():
    restaurants = read_json("restaurants.json")
    assert set(CITY_POINTS) == {restaurant["city"] for restaurant in restaurants}
    for restaurant in restaurants:
        assert nearest_city(restaurant["lat"], restaurant["lng"]) == restaurant["city"]


def test_distance():
    # Bengaluru to Chennai is about 290 km in a straight line.
    assert 285 < distance_km(*CITY_POINTS["Bengaluru"], *CITY_POINTS["Chennai"]) < 295


def test_the_edge_of_the_area_is_20_km():
    lat, lng = PUNE
    assert nearest_city(lat + 19.9 / 111.2, lng) == "Pune"
    assert nearest_city(lat + 20.1 / 111.2, lng) is None


# What the website shows in its forms


def test_the_choices_come_from_the_server():
    choices = new_browser().get("/api/choices").json()
    assert choices["cities"] == list(CITY_POINTS)
    assert [diet["value"] for diet in choices["diets"]] == ["veg", "eggetarian", "jain", "nonveg"]
    assert len(choices["allergens"]) == 8


def test_sign_up_needs_a_city_and_an_address():
    body = {"email": new_email(), "password": PASSWORD}
    assert new_browser().post("/api/signup", json=body).status_code == 422
