"""Sign up, log in, log out, and the limits on tries."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.models import LoginSession, RateLimit, User
from app.db.session import transaction
from app.services.accounts import password_hash
from app.services.rate_limits import hash_key
from app.services.sessions import hash_token
from tests.helpers import PASSWORD, new_browser, new_email, new_ip, set_up, sign_up

pytestmark = pytest.mark.usefixtures("seeded")


def log_in(browser, email, password=PASSWORD):
    return browser.post("/api/login", json={"email": email, "password": password})


@pytest.fixture
def user():
    """The email of a user who has signed up."""
    email = new_email()
    assert sign_up(new_browser(), email).status_code == 201
    return email


# Sign up


def test_sign_up_also_logs_in():
    browser, email = new_browser(), new_email()
    assert sign_up(browser, email).status_code == 201
    assert browser.get("/api/me").json()["email"] == email


def test_sign_up_takes_only_an_email_and_a_password():
    body = {"email": new_email(), "password": PASSWORD, "city": "Pune"}
    assert new_browser().post("/api/signup", json=body).status_code == 422


def test_an_unfinished_setup_is_seen_at_the_next_login(user):
    # The website opens "Set up your profile" when there is no profile.
    browser = new_browser()
    log_in(browser, user)
    assert browser.get("/api/me").json()["profile"] is None
    assert set_up(browser).status_code == 201

    later = new_browser()
    log_in(later, user)
    assert later.get("/api/me").json()["profile"]["city"] == "Bengaluru"


def test_the_same_email_cannot_sign_up_twice(user):
    response = sign_up(new_browser(), f"  {user.upper()} ")
    assert response.status_code == 409
    assert response.json()["code"] == "EMAIL_TAKEN"


@pytest.mark.parametrize("email", [" ", "name", "name@", "@example.com", "a b@example.com"])
def test_a_wrong_email_is_refused(email):
    response = sign_up(new_browser(), email)
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_INPUT"


def test_a_new_password_needs_8_characters():
    browser, email = new_browser(), new_email()
    refused = sign_up(browser, email, "1234567")
    assert (refused.status_code, refused.json()["code"]) == (422, "PASSWORD_TOO_SHORT")
    assert "at least 8 characters" in refused.json()["message"]
    assert "1234567" not in refused.text
    assert browser.get("/api/me").status_code == 401
    assert sign_up(browser, email, "12345678").status_code == 201  # the email was not taken


def test_an_older_account_with_a_short_password_can_still_log_in(seeded):
    """The rule came later than the first accounts."""
    email = new_email()
    with transaction() as db:
        db.add(User(email=email, password_hash=password_hash.hash("short")))
    assert log_in(new_browser(), email, "short").status_code == 200


def test_an_error_never_repeats_the_password():
    response = sign_up(new_browser(), password="my-secret-" * 30)  # too long
    assert response.status_code == 422
    assert "my-secret" not in response.text


def test_the_password_is_saved_only_as_an_argon2_hash(seeded, user):
    with Session(seeded) as db:
        saved = db.scalar(select(User.password_hash).where(User.email == user))
    assert saved.startswith("$argon2")
    assert PASSWORD not in saved


# Log in and log out


def test_log_in_and_log_out(user):
    browser = new_browser()
    assert log_in(browser, user.upper()).status_code == 200
    old_cookies = dict(browser.cookies)
    assert browser.get("/api/me").status_code == 200

    assert browser.post("/api/logout").status_code == 204
    assert browser.get("/api/me").status_code == 401

    # The server forgot the session too, so a copied cookie is useless.
    thief = new_browser()
    thief.cookies.update(old_cookies)
    assert thief.get("/api/me").status_code == 401


def test_wrong_email_and_wrong_password_get_the_same_answer(user):
    wrong_password = log_in(new_browser(), user, "wrong")
    wrong_email = log_in(new_browser(), new_email())
    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.json() == wrong_email.json()


def test_the_cookie_is_protected(user):
    cookie = log_in(new_browser(), user).headers["set-cookie"].lower()
    for part in ("httponly", "secure", "samesite=lax", "path=/", "max-age=604800"):
        assert part in cookie


def test_the_token_is_saved_only_as_a_hash(seeded, user):
    browser = new_browser()
    log_in(browser, user)
    token = browser.cookies["twiggy_session"]
    with Session(seeded) as db:
        assert db.get(LoginSession, token) is None
        assert db.get(LoginSession, hash_token(token)) is not None


def test_an_expired_session_stops_working(seeded, user):
    browser = new_browser()
    log_in(browser, user)
    key = hash_token(browser.cookies["twiggy_session"])
    with Session(seeded) as db, db.begin():
        db.execute(
            update(LoginSession).where(LoginSession.token_hash == key).values(expires_at=func.now())
        )
    assert browser.get("/api/me").status_code == 401


@pytest.mark.parametrize("path", ["/api/signup", "/api/login", "/api/logout"])
@pytest.mark.parametrize("origin", ["https://evil.example", "null", None])
def test_changes_from_another_site_are_refused(path, origin):
    body = {"email": new_email(), "password": PASSWORD}
    response = new_browser(origin=origin).post(path, json=body)
    assert response.status_code == 403
    assert response.json()["code"] == "WRONG_ORIGIN"


# Limits


def test_five_wrong_passwords_block_this_visitor_only(user):
    ip = new_ip()
    for _ in range(5):
        assert log_in(new_browser(ip), user, "wrong").status_code == 401

    blocked = log_in(new_browser(ip), user)  # the right password, but too late
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "TOO_MANY_TRIES"
    assert 0 < int(blocked.headers["Retry-After"]) <= 15 * 60

    # The owner, somewhere else, is not locked out. There is no limit per email alone.
    assert log_in(new_browser(), user).status_code == 200


def test_wrong_passwords_for_one_email_do_not_block_another(user):
    ip, other = new_ip(), new_email()
    sign_up(new_browser(), other)
    for _ in range(6):
        log_in(new_browser(ip), user, "wrong")
    assert log_in(new_browser(ip), other).status_code == 200


def test_the_right_password_starts_the_count_again(user):
    ip = new_ip()
    for _ in range(3):
        for _ in range(4):
            assert log_in(new_browser(ip), user, "wrong").status_code == 401
        assert log_in(new_browser(ip), user).status_code == 200


def test_the_block_ends_after_15_minutes(seeded, user):
    ip = new_ip()
    for _ in range(6):
        log_in(new_browser(ip), user, "wrong")
    assert log_in(new_browser(ip), user).status_code == 429

    key = hash_key("wrong-password", user, ip)
    with Session(seeded) as db, db.begin():
        db.execute(
            update(RateLimit)
            .where(RateLimit.key == key)
            .values(window_start=RateLimit.window_start - timedelta(minutes=15))
        )
    assert log_in(new_browser(ip), user).status_code == 200


def set_count(engine, key, count):
    """Pretends this key was already used this many times in this minute."""
    with Session(engine) as db, db.begin():
        db.add(RateLimit(key=key, window_start=func.now(), count=count))


def test_only_60_login_tries_a_minute_from_one_ip(seeded, user):
    ip = new_ip()
    set_count(seeded, hash_key("login", ip), 59)
    assert log_in(new_browser(ip), user).status_code == 200
    assert log_in(new_browser(ip), user).status_code == 429
    assert log_in(new_browser(), user).status_code == 200


def test_only_60_sign_ups_a_minute_from_one_ip(seeded):
    ip = new_ip()
    set_count(seeded, hash_key("signup", ip), 59)
    assert sign_up(new_browser(ip)).status_code == 201
    assert sign_up(new_browser(ip)).status_code == 429


def test_no_email_or_ip_is_saved_in_the_limits(seeded, user):
    ip = new_ip()
    log_in(new_browser(ip), user, "wrong")
    with Session(seeded) as db:
        keys = " ".join(db.scalars(select(RateLimit.key)))
    assert user not in keys
    assert ip not in keys


# The visitor's address


def test_on_vercel_the_address_comes_from_vercels_header(monkeypatch, user):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "twiggy.example")
    proxy = new_ip()  # to the app, every visitor seems to come from the same proxy

    def try_from(ip, password):
        browser = new_browser(proxy, origin="https://twiggy.example")
        browser.headers["x-vercel-forwarded-for"] = ip
        return log_in(browser, user, password)

    attacker = new_ip()
    for _ in range(5):
        assert try_from(attacker, "wrong").status_code == 401
    assert try_from(attacker, PASSWORD).status_code == 429
    assert try_from(new_ip(), PASSWORD).status_code == 200


def test_elsewhere_a_made_up_header_is_ignored(monkeypatch, user):
    monkeypatch.delenv("VERCEL", raising=False)
    ip = new_ip()
    for _ in range(5):
        browser = new_browser(ip)
        browser.headers["x-vercel-forwarded-for"] = new_ip()
        log_in(browser, user, "wrong")
    assert log_in(new_browser(ip), user).status_code == 429


# "Try the demo"


def test_each_demo_is_a_new_person_who_can_set_up_and_order():
    for _ in range(2):
        browser = new_browser()
        assert browser.post("/api/demo").status_code == 201
        me = browser.get("/api/me").json()
        assert (me["email"], me["name"], me["profile"]) == (None, "Guest", None)
        assert set_up(browser, allergies=["peanut"]).status_code == 201
        assert browser.post("/api/cart/add", json={"dish_id": "D0008"}).status_code == 200
        assert browser.get("/api/cart").json()["item_count"] == 1  # nobody else's dish


def test_two_demo_visitors_never_share_a_cart(seeded):
    """Both get the same example person, and still they are two people."""
    visitors = [new_browser(), new_browser()]
    for browser in visitors:
        assert browser.post("/api/demo").status_code == 201
        set_up(browser, name="Priya", diet="veg", allergies=["peanut"], budget=500)
    first, second = visitors
    first.post("/api/cart/add", json={"dish_id": "D0001"})
    assert first.get("/api/cart").json()["item_count"] == 1
    assert second.get("/api/cart").json()["item_count"] == 0
    assert first.get("/api/me").json()["name"] == second.get("/api/me").json()["name"] == "Priya"
    chats = [browser.get("/api/chat").json()["conversation_id"] for browser in visitors]
    assert chats[0] != chats[1]


def test_thirty_demos_a_day_from_one_address():
    ip = new_ip()
    codes = [new_browser(ip).post("/api/demo").status_code for _ in range(31)]
    assert codes == [201] * 30 + [429]
    assert "sign up" in new_browser(ip).post("/api/demo").json()["message"]
    assert new_browser().post("/api/demo").status_code == 201


def test_another_website_cannot_start_a_demo():
    assert new_browser(origin="https://evil.example").post("/api/demo").status_code == 403
