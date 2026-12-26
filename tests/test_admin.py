"""The hidden admin page: how often Genie was misused, and marking a dish as sold out."""

import pytest

from app.db.models import Dish
from app.db.session import transaction
from app.services.flags import save_flag
from tests.helpers import (
    Assistant,
    changed,
    eval_token,
    new_browser,
    set_up,
    sign_up,
    user_id_of,
)

DOSA = "D0001"


@pytest.fixture
def admin(browser, monkeypatch):
    email = browser.get("/api/me").json()["email"]
    monkeypatch.setenv("ADMIN_EMAILS", f"someone@example.com, {email.upper()}")
    return browser


def set_dish(browser, available, dish_id=DOSA):
    return browser.post("/api/admin/dish", json={"dish_id": dish_id, "available": available})


def test_nobody_is_an_admin_without_the_setting(browser, monkeypatch):
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)
    assert browser.get("/api/admin").status_code == 404


def test_other_people_do_not_learn_that_the_page_exists(admin):
    other = new_browser()
    sign_up(other)
    set_up(other)
    demo = new_browser()
    demo.post("/api/demo")
    for one in (other, demo):
        assert one.get("/api/admin").json()["code"] == "NOT_FOUND"
        assert one.get("/api/admin/dishes?name=dosa").status_code == 404
        assert set_dish(one, False).status_code == 404
    assert new_browser().get("/api/admin").status_code == 401
    with transaction() as db:
        assert db.get_one(Dish, DOSA).available


def test_counts_by_day_and_never_the_words(admin):
    user_id = user_id_of(admin)
    with transaction() as db:
        for _ in range(2):
            save_flag(db, user_id, "a-test", "declined", "my secret words")
    answer = admin.get("/api/admin")
    rows = [one for one in answer.json()["flags"] if one["category"] == "a-test"]
    assert len({one["day"] for one in rows}) == len(rows)  # one row a day
    row = rows[0]  # the newest day. Older ones come from earlier test runs
    assert row["count"] >= 2 and row["action"] == "declined" and len(row["day"]) == 10
    assert "secret" not in answer.text


def test_finding_a_dish(admin):
    dishes = admin.get("/api/admin/dishes?name=masala dosa").json()["dishes"]
    assert 0 < len(dishes) <= 30
    assert all("masala dosa" in one["name"].lower() for one in dishes)
    assert {"dish_id", "name", "price", "restaurant", "city", "available"} == set(dishes[0])
    [dish] = admin.get("/api/admin/dishes?name=d0001").json()["dishes"]
    assert dish["dish_id"] == DOSA
    assert admin.get("/api/admin/dishes?name=%25").json()["dishes"] == []  # "%" is only a letter


def test_sold_out_and_back_again(admin, server):
    assistant = Assistant(server, eval_token())
    with changed(Dish, DOSA, available=True):  # puts it back, also when this test fails
        page = set_dish(admin, False).json()
        assert DOSA in [one["dish_id"] for one in page["sold_out"]]
        assert assistant.refused("add_to_cart", dish_id=DOSA)["code"] == "DISH_UNAVAILABLE"
        page = set_dish(admin, True).json()
        assert DOSA not in [one["dish_id"] for one in page["sold_out"]]
        assistant.call("add_to_cart", dish_id=DOSA)


def test_a_dish_that_does_not_exist(admin):
    assert set_dish(admin, False, "D9999").json()["code"] == "DISH_NOT_FOUND"


def test_another_website_cannot_change_a_dish(admin):
    body = {"dish_id": DOSA, "available": False}
    answer = admin.post("/api/admin/dish", json=body, headers={"Origin": "https://evil.example"})
    assert answer.json()["code"] == "WRONG_ORIGIN"
