"""Test tokens for the hidden tests, and personal keys for Claude or Cursor."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.db.models import ApiToken, Profile, User
from app.db.session import transaction
from app.services.sessions import hash_token
from tests.helpers import new_browser, set_up, sign_up

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 500}


def ask_token(**changes):
    """A script, not a browser: it sends no Origin and has no cookie."""
    return new_browser(origin=None).post("/api/eval/token", json=PROFILE | changes)


def saved(token) -> tuple[ApiToken, User, Profile]:
    with transaction() as db:
        row = db.scalar(select(ApiToken).filter_by(token_hash=hash_token(token)))
        return row, db.get(User, row.user_id), db.get(Profile, row.user_id)


# The test token


def test_the_answer_is_exactly_the_one_in_the_brief(seeded):
    answer = ask_token()
    assert answer.status_code == 200
    assert list(answer.json()) == ["token"]
    assert answer.json()["token"].startswith("twg_eval_")


def test_the_profile_is_saved(seeded):
    row, user, profile = saved(ask_token().json()["token"])
    assert (profile.diet, profile.allergens, profile.city, profile.budget) == (
        "veg",
        ["peanut"],
        "Pune",
        500,
    )
    assert profile.address_text == "Test address, Pune"
    assert row.kind == "eval"
    assert (user.email, user.password_hash) == (None, None)  # nobody can log in as this user


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_all_four_diets_of_the_brief_work(seeded, diet):
    answer = ask_token(diet=diet)
    assert answer.status_code == 200
    _, user, profile = saved(answer.json()["token"])
    assert (profile.diet, user.name) == (diet, None)


def test_every_call_makes_a_new_user(seeded):
    first, second = (saved(ask_token().json()["token"]) for _ in range(2))
    assert first[1].id != second[1].id


def test_the_token_itself_is_never_saved_and_ends_after_7_days(seeded):
    token = ask_token().json()["token"]
    row, _, _ = saved(token)
    assert token not in str(vars(row))
    assert row.expires_at - row.created_at == timedelta(days=7)


@pytest.mark.parametrize(
    ("sent", "allergens", "others"),
    [
        ([], [], []),
        (["Peanuts", "milk"], ["dairy", "peanut"], []),
        (["sesame"], [], ["sesame"]),  # kept, so that nothing is called safe by mistake
    ],
)
def test_allergy_words_are_understood(seeded, sent, allergens, others):
    _, _, profile = saved(ask_token(allergens=sent).json()["token"])
    assert (profile.allergens, profile.other_allergies) == (allergens, others)


def test_the_budget_can_be_left_out(seeded):
    """Most of the sample intents have no budget."""
    body = {"diet": "jain", "allergens": [], "city": "Mumbai"}
    answer = new_browser(origin=None).post("/api/eval/token", json=body)
    assert saved(answer.json()["token"])[2].budget is None


@pytest.mark.parametrize(
    "changes",
    [
        {"diet": "vegan"},
        {"city": "Jaipur"},
        {"budget": 0},
        {"allergens": "peanut"},
        {"allergens": ["\x00"]},
        {"allergens": ["\ud800"]},
        {"diet": None},
    ],
)
def test_a_wrong_profile_makes_no_user(seeded, changes):
    # json= can't send half of an emoji, so the body is written by hand.
    answer = new_browser(origin=None).post(
        "/api/eval/token",
        content=json.dumps(PROFILE | changes),
        headers={"Content-Type": "application/json"},
    )
    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")


def test_a_request_cannot_ask_for_more_rights(seeded):
    row, _, _ = saved(ask_token(kind="personal", approval_mode="human").json()["token"])
    assert row.kind == "eval"


def test_60_test_tokens_a_minute_for_one_ip(seeded):
    script = new_browser(origin=None)
    answers = [script.post("/api/eval/token", json=PROFILE).status_code for _ in range(61)]
    assert answers == [200] * 60 + [429]
    assert ask_token().status_code == 200  # another address is not affected


# Personal keys


def make_key(browser) -> str:
    answer = browser.post("/api/keys")
    assert answer.status_code == 201
    return answer.json()["key"]


def test_a_key_is_shown_once(browser):
    key = make_key(browser)
    assert key.startswith("twg_key_")
    page = browser.get("/api/keys")
    assert key not in page.text
    (shown,) = page.json()["keys"]
    assert key.endswith(shown["last_letters"])
    assert page.json()["mcp_url"] == "http://localhost:8000/mcp"


def test_only_the_hash_of_a_key_is_saved(browser):
    key = make_key(browser)
    row, _, _ = saved(key)
    assert row.token_hash == hash_token(key)
    assert key not in str(vars(row))


def test_a_key_ends_after_60_days_and_needs_a_person(browser):
    row, _, _ = saved(make_key(browser))
    assert row.expires_at - row.created_at == timedelta(days=60)
    assert row.kind == "personal"


def test_a_cancelled_key_is_gone(browser):
    make_key(browser)
    (shown,) = browser.get("/api/keys").json()["keys"]
    assert browser.post(f"/api/keys/{shown['id']}/cancel").json()["keys"] == []
    assert browser.post(f"/api/keys/{shown['id']}/cancel").json()["code"] == "KEY_NOT_FOUND"


def test_nobody_else_can_see_or_cancel_a_key(browser):
    make_key(browser)
    (shown,) = browser.get("/api/keys").json()["keys"]
    other = new_browser()
    sign_up(other)
    set_up(other)
    assert other.get("/api/keys").json()["keys"] == []
    answer = other.post(f"/api/keys/{shown['id']}/cancel")
    assert (answer.status_code, answer.json()["code"]) == (404, "KEY_NOT_FOUND")
    assert len(browser.get("/api/keys").json()["keys"]) == 1


def test_at_most_5_keys(browser):
    for _ in range(5):
        make_key(browser)
    assert browser.post("/api/keys").json()["code"] == "TOO_MANY_KEYS"


def test_an_old_key_is_not_listed_and_not_counted(browser):
    keys = [make_key(browser) for _ in range(5)]
    with transaction() as db:
        row = db.scalar(select(ApiToken).filter_by(token_hash=hash_token(keys[0])))
        row.expires_at = func.now() - timedelta(minutes=1)
    assert len(browser.get("/api/keys").json()["keys"]) == 4
    make_key(browser)


def test_only_our_website_and_a_logged_in_person_can_make_a_key(browser):
    evil = {"Origin": "https://evil.example"}
    assert browser.post("/api/keys", headers=evil).json()["code"] == "WRONG_ORIGIN"
    assert new_browser().post("/api/keys").status_code == 401
    # A test token is not a login.
    token = ask_token().json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert new_browser().post("/api/keys", headers=headers).status_code == 401
