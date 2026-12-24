"""Food rules and the delivery place, through the website's own routes."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import Profile, User
from app.policy.location import CITY_POINTS, distance_km, nearest_city
from app.seed import read_json
from tests.helpers import new_browser, person, set_up, sign_up

pytestmark = pytest.mark.usefixtures("seeded")

RULES = {
    "name": "Asha",
    "diet": "veg",
    "no_allergies": False,
    "allergies": ["peanuts"],
    "budget": 400,
}
PUNE = CITY_POINTS["Pune"]
FIVE_KM_NORTH = 5 / 111.2  # in degrees of latitude
NEAR_PUNE = {"point": "device", "lat": PUNE[0] + FIVE_KM_NORTH, "lng": PUNE[1]}
JAIPUR = {"point": "device", "lat": 26.9124, "lng": 75.7873}


@pytest.fixture
def browser():
    """A new user in Bengaluru, logged in and set up. Allergies were skipped."""
    browser = new_browser()
    assert sign_up(browser).status_code == 201
    assert set_up(browser).status_code == 201
    return browser


@pytest.fixture
def newcomer():
    """Signed up, but has not set up the profile."""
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


# Setting up a profile


def test_nothing_is_assumed_before_the_setup(newcomer):
    assert profile(newcomer) is None


def test_name_diet_and_city_are_enough(newcomer):
    body = {"name": "Asha", "diet": "jain", "city": "Pune"}
    answer = newcomer.post("/api/profile/setup", json=body)
    assert answer.status_code == 201
    new = profile(newcomer)
    assert new == answer.json()
    assert (new["diet"], new["city"], new["version"]) == ("jain", "Pune", 1)
    assert new["allergens"] is None  # "not answered". An empty list means "no allergies"
    assert new["budget"] is None
    assert new["address_text"] is None


def test_everything_can_be_filled_in(newcomer):
    set_up(newcomer, allergies=["curd", "sesame"], budget=400, address_text=" 12 MG Road ")
    new = profile(newcomer)
    assert (new["allergens"], new["other_allergies"]) == (["dairy"], ["sesame"])
    assert (new["budget"], new["address_text"]) == (400, "12 MG Road")


def test_skipped_allergies_are_not_the_same_as_no_allergies(newcomer, browser):
    set_up(newcomer, no_allergies=True)
    assert profile(newcomer)["allergens"] == []
    assert profile(browser)["allergens"] is None


@pytest.mark.parametrize(
    "changes",
    [
        {"diet": None},
        {"diet": "keto"},
        {"city": None},
        {"city": "Jaipur"},
        {"budget": 0},
        {"address_text": "x" * 301},
        {"address_text": "bad\x00text"},
        {"no_allergies": True, "allergies": ["milk"]},
        {"lat": 12.97, "lng": 77.59},  # coordinates that would be ignored
        {"point": "device"},  # no coordinates
        {"point": "keep"},  # there is nothing to keep yet
        {"user_id": "someone-else"},
    ],
)
def test_a_wrong_setup_saves_nothing(newcomer, changes):
    assert set_up(newcomer, **changes).status_code == 422
    assert profile(newcomer) is None


def test_the_setup_can_use_the_current_location(seeded, newcomer):
    assert set_up(newcomer, city="Pune", **NEAR_PUNE).status_code == 201
    assert profile(newcomer)["delivery_label"] == "Home, Pune"
    assert profile(newcomer)["location_source"] == "device"
    assert saved_point(seeded, newcomer) == (NEAR_PUNE["lat"], NEAR_PUNE["lng"])


def test_the_setup_checks_the_location_against_the_city(newcomer):
    assert set_up(newcomer, city="Delhi", **NEAR_PUNE).json()["code"] == "CITY_MISMATCH"
    assert set_up(newcomer, city="Pune", **JAIPUR).json()["code"] == "OUTSIDE_DELIVERY_AREA"
    assert profile(newcomer) is None


def find_city(browser, place):
    body = {"lat": place["lat"], "lng": place["lng"]}
    return browser.post("/api/profile/nearest-city", json=body)


def test_the_nearest_city_is_found_and_nothing_is_saved(newcomer):
    response = find_city(newcomer, NEAR_PUNE)
    assert (response.status_code, response.json()) == (200, {"city": "Pune"})
    assert profile(newcomer) is None


def test_no_city_is_near_jaipur(newcomer):
    response = find_city(newcomer, JAIPUR)
    assert response.status_code == 422
    assert response.json()["code"] == "OUTSIDE_DELIVERY_AREA"
    assert all(city in response.json()["message"] for city in CITY_POINTS)


def test_the_nearest_city_needs_a_login_and_real_coordinates(newcomer):
    assert find_city(new_browser(), NEAR_PUNE).status_code == 401
    assert find_city(newcomer, {"lat": 91, "lng": 77}).status_code == 422
    assert find_city(newcomer, {"lat": None, "lng": 77}).status_code == 422


@pytest.mark.parametrize("missing", ["name", "diet", "city"])
def test_name_diet_and_city_are_required(newcomer, missing):
    body = {"name": "Asha", "diet": "veg", "city": "Pune"}
    body.pop(missing)
    assert newcomer.post("/api/profile/setup", json=body).status_code == 422


def test_the_setup_is_done_only_once(browser):
    response = set_up(browser, diet="nonveg", city="Pune")
    assert response.status_code == 409
    assert response.json()["code"] == "ALREADY_SET_UP"
    assert profile(browser)["diet"] == "veg"


def test_two_setups_at_the_same_moment_make_one_profile(newcomer):
    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda _: set_up(newcomer).status_code, range(4)))
    assert sorted(answers) == [201, 409, 409, 409]


def test_nothing_can_be_changed_before_the_setup(newcomer):
    for response in (save_rules(newcomer), save_place(newcomer)):
        assert response.status_code == 409
        assert response.json()["code"] == "PROFILE_NOT_SET_UP"


def test_an_old_account_without_a_diet_must_finish_the_setup(seeded, browser):
    # Accounts made before this page existed have a city, but maybe no diet.
    email = browser.get("/api/me").json()["email"]
    with Session(seeded) as db, db.begin():
        db.scalar(select(Profile).join(User).where(User.email == email)).diet = None
    assert profile(browser) is None
    assert set_up(browser, city="Pune").status_code == 201
    assert profile(browser)["city"] == "Pune"


# The name


def name_of(browser) -> str | None:
    return browser.get("/api/me").json()["name"]


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        ("A", "A"),
        ("  Asha   Rao ", "Asha Rao"),
        ("x" * 50, "x" * 50),
        ("ആഷ", "ആഷ"),
        ("ഹാന്\u200d", "ഹാന്\u200d"),  # this script needs the invisible joiner
        ("<b>Asha</b>", "<b>Asha</b>"),  # plain text: kept as typed, and shown as typed
    ],
)
def test_a_name_is_saved_as_plain_text(newcomer, typed, saved):
    assert name_of(newcomer) is None
    assert set_up(newcomer, name=typed).status_code == 201
    assert name_of(newcomer) == saved


@pytest.mark.parametrize(
    "name", ["", "   ", "x" * 51, "bad\x00text", "abc\u202edef", "\u200d", None, 7]
)
def test_a_wrong_name_is_refused_everywhere(newcomer, browser, name):
    assert set_up(newcomer, name=name).status_code == 422
    assert profile(newcomer) is None
    assert save_rules(browser, name=name).status_code == 422
    assert browser.put("/api/profile/name", json={"name": name}).status_code == 422
    assert name_of(browser) == "Asha"


def test_a_new_name_does_not_change_the_food_rules(browser):
    save_rules(browser)
    before = profile(browser)
    save_rules(browser, name="Asha Rao")
    assert name_of(browser) == "Asha Rao"
    assert profile(browser) == before  # the same version, so an open preview still works


def test_an_older_account_without_a_name_can_add_it(seeded, browser):
    email = browser.get("/api/me").json()["email"]
    with Session(seeded) as db, db.begin():
        db.scalar(select(User).where(User.email == email)).name = None
    assert name_of(browser) is None and profile(browser)  # the website then asks for the name
    assert browser.put("/api/profile/name", json={"name": "Asha"}).json() == {"name": "Asha"}
    assert name_of(browser) == "Asha"
    assert new_browser().put("/api/profile/name", json={"name": "Eve"}).status_code == 401


# Food rules


def test_rules_are_saved(browser):
    assert save_rules(browser, allergies=["groundnut", "sesame"]).status_code == 200
    saved = profile(browser)
    assert (saved["diet"], saved["budget"]) == ("veg", 400)
    assert saved["allergens"] == ["peanut"]
    assert saved["other_allergies"] == ["sesame"]


def test_no_allergies_is_a_choice(browser):
    save_rules(browser, no_allergies=True, allergies=[])
    saved = profile(browser)
    assert saved["allergens"] == saved["other_allergies"] == []


def test_allergies_can_stay_unanswered_when_something_else_changes(browser):
    assert save_rules(browser, diet="jain", allergies=[""]).status_code == 200
    assert profile(browser)["diet"] == "jain"
    assert profile(browser)["allergens"] is None


@pytest.mark.parametrize("first_answer", [{"allergies": ["peanut"]}, {"no_allergies": True}])
def test_an_answer_cannot_go_back_to_not_answered(browser, first_answer):
    # Otherwise an emptied form would quietly take a peanut allergy away.
    save_rules(browser, **{"allergies": []} | first_answer)
    before = profile(browser)
    assert before["allergens"] is not None
    response = save_rules(browser, allergies=[" , "])
    assert response.status_code == 422
    assert response.json()["code"] == "ALLERGIES_NOT_CLEAR"
    assert profile(browser) == before


def test_an_allergy_and_no_allergies_together_are_refused(browser):
    response = save_rules(browser, no_allergies=True, allergies=["milk"])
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


def test_diet_must_be_sent(browser):
    body = {name: value for name, value in RULES.items() if name != "diet"}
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


def test_every_change_of_place_raises_the_version(browser):
    """A preview remembers this version, so any change of place will cancel it."""
    versions = [profile(browser)["version"]]
    for place in (
        {"address_text": "14 MG Road"},
        {"city": "Pune"},
        {"city": "Pune", **NEAR_PUNE},
        {"city": "Pune", "point": "default"},
    ):
        assert save_place(browser, **place).status_code == 200
        versions.append(profile(browser)["version"])
    assert versions == [1, 2, 3, 4, 5]


# One person at a time


def test_one_user_cannot_change_or_see_another(browser):
    other = new_browser()
    sign_up(other)
    set_up(other, address_text="Secret Street 9")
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
    assert set_up(visitor).status_code == 401


def test_another_website_cannot_change_a_profile(browser):
    browser.headers["Origin"] = "https://evil.example"
    assert save_rules(browser).status_code == 403
    assert save_place(browser, city="Pune").status_code == 403
    assert set_up(browser).status_code == 403
    assert profile(browser)["version"] == 1


# Delivery place


def test_the_setup_uses_the_middle_of_the_city(seeded, browser):
    new = profile(browser)
    assert new["delivery_label"] == "Home, Bengaluru"
    assert new["delivery_note"] == "Delivery time is measured from the centre of Bengaluru."
    assert new["location_source"] == "default"
    assert saved_point(seeded, browser) == CITY_POINTS["Bengaluru"]


def test_a_current_location_5_km_from_the_middle_is_used(seeded, browser):
    assert save_place(browser, city="Pune", **NEAR_PUNE).status_code == 200
    assert profile(browser)["location_source"] == "device"
    assert profile(browser)["delivery_note"] is None
    assert saved_point(seeded, browser) == (NEAR_PUNE["lat"], NEAR_PUNE["lng"])


def test_a_location_in_another_city_asks_which_one(browser):
    response = save_place(browser, city="Bengaluru", **NEAR_PUNE)
    assert response.status_code == 409
    answer = response.json()
    assert answer["code"] == "CITY_MISMATCH"
    assert (answer["picked_city"], answer["location_city"]) == ("Bengaluru", "Pune")
    assert profile(browser)["version"] == 1
    assert save_place(browser, city="Pune", **NEAR_PUNE).status_code == 200


def test_a_location_outside_the_six_cities(browser):
    response = save_place(browser, **JAIPUR)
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


@pytest.mark.parametrize("empty", ["", "   "])
def test_an_empty_address_is_saved_as_no_address(browser, empty):
    assert save_place(browser, address_text=empty).status_code == 200
    assert profile(browser)["address_text"] is None


def test_a_new_address_text_keeps_the_exact_point(seeded, browser):
    save_place(browser, city="Pune", **NEAR_PUNE)
    assert save_place(browser, city="Pune", address_text="Flat 7").status_code == 200
    assert profile(browser)["address_text"] == "Flat 7"
    assert saved_point(seeded, browser) == (NEAR_PUNE["lat"], NEAR_PUNE["lng"])


def test_a_new_city_starts_from_its_own_middle(seeded, browser):
    save_place(browser, city="Pune", **NEAR_PUNE)
    assert save_place(browser, city="Chennai").status_code == 200
    assert profile(browser)["delivery_label"] == "Home, Chennai"
    assert profile(browser)["location_source"] == "default"
    assert saved_point(seeded, browser) == CITY_POINTS["Chennai"]


def test_the_exact_point_can_be_given_up(seeded, browser):
    save_place(browser, city="Pune", **NEAR_PUNE)
    save_place(browser, city="Pune", point="default")
    assert saved_point(seeded, browser) == PUNE


def test_a_new_city_does_not_touch_the_food_rules(browser):
    save_rules(browser, allergies=["peanut", "sesame"])
    before = profile(browser)
    save_place(browser, city="Pune")
    after = profile(browser)
    for field in ("diet", "allergens", "other_allergies", "budget"):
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
    assert [diet["label"] for diet in choices["diets"]] == ["Vegetarian", "Non-vegetarian", "Jain"]
    chips = ["Peanut", "Tree nuts", "Dairy", "Gluten", "Egg", "Soy", "Shellfish"]
    assert [allergen["label"] for allergen in choices["allergens"]] == chips


def test_a_fish_allergy_can_still_be_typed(browser):
    save_rules(browser, allergies=["egg", "fish"])
    assert profile(browser)["allergens"] == ["egg", "fish"]


def test_website_eggetarians_became_vegetarian_and_test_users_did_not(db):
    website = person(db, diet="eggetarian")
    others = [person(db, diet=diet) for diet in ("nonveg", "jain", "veg")]
    test_user = person(db, diet="eggetarian")
    user = db.get_one(User, test_user)
    user.email = user.password_hash = None
    db.flush()

    migration = ScriptDirectory.from_config(Config("alembic.ini")).get_revision("5a9a348d183f")
    db.execute(text(migration.module.EGGETARIAN_TO_VEG))
    db.expire_all()
    changed = db.get_one(Profile, website)
    assert (changed.diet, changed.version) == ("veg", 2)  # a new version cancels open previews
    assert [db.get_one(Profile, one).diet for one in others] == ["nonveg", "jain", "veg"]
    kept = db.get_one(Profile, test_user)
    assert (kept.diet, kept.version) == ("eggetarian", 1)
