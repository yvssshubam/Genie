"""The status lines that come into the chat by themselves, and the stream that brings them."""

import json
import re
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.api import order_stream
from app.db.models import ChatMessage, Order
from app.db.session import transaction
from app.policy.in_hinglish import still_english
from app.policy.order_status import reached_after, status_after
from app.services.cart import add_to_cart
from app.services.chat_rows import newest_conversation
from app.services.order_updates import LINES, dishes_in_short, line_for
from tests.helpers import eval_token, new_browser, set_up, sign_up, user_id_of

DOSA, VADA, OTHER = "D0001", "D0006", "D0005"  # all from Chaat Hub 1
UPDATES = "/api/orders/updates"
LIVE = "/api/orders/live"


def order_now(browser, *dishes: str) -> str:
    """An order from the cart page. Gives its id."""
    with transaction() as db:
        for dish_id in dishes or (DOSA,):
            add_to_cart(db, user_id_of(browser), dish_id, 1)
    preview = browser.post("/api/previews").json()
    placed = browser.post(f"/api/previews/{preview['confirmation_id']}/approve")
    assert placed.status_code == 200, placed.text
    return placed.json()["order_id"]


def make_older(order_id: str, minutes: float) -> None:
    with transaction() as db:
        db.get_one(Order, uuid.UUID(order_id)).placed_at -= timedelta(minutes=minutes)


def updates(browser) -> list[dict]:
    answer = browser.get(UPDATES)
    assert answer.status_code == 200, answer.text
    return answer.json()["orders"]


def speak_hinglish(browser) -> None:
    browser.get("/api/chat")
    with transaction() as db:
        chat = newest_conversation(db, user_id_of(browser))
        chat.state = chat.state | {"language": "hinglish"}


# When a status began, and the words


@pytest.mark.parametrize(("prep", "eta"), [(10, 30), (25, 25), (2, 12), (1, 2), (0, 0)])
def test_the_start_of_each_status_fits_the_order_rules(prep, eta):
    for minute in range(0, 40):
        status = status_after(minute, prep, eta)
        began = reached_after(status, prep, eta)
        assert began <= minute
        assert status_after(began, prep, eta) == status
        assert began == 0 or status_after(began - 0.01, prep, eta) != status


def test_every_line_names_the_dish_and_has_hinglish():
    assert set(LINES) == {"ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"}
    for status in LINES:
        for food in ("Medu Vada", "Medu Vada (2 pcs), Idli (Dosa Co, 7:42 PM)"):
            line = line_for("english", status, food)
            assert line.endswith(f": {food}.") and still_english(line) == []
            hinglish = line_for("hinglish", status, food)
            assert hinglish.endswith(f": {food}.") and hinglish != line
    assert line_for("english", "PLACED", "Medu Vada") is None  # the chat says it already


def test_a_long_order_stays_one_short_line():
    assert dishes_in_short(["Idli"]) == "Idli"
    assert dishes_in_short(["Idli", "Dosa"]) == "Idli, Dosa"
    assert dishes_in_short(["Idli", "Dosa", "Vada", "Chai"]) == "Idli + 3 more"


# The answer that the page asks for


def test_an_order_from_placed_to_delivered(browser):
    order_id = order_now(browser)
    (now,) = updates(browser)
    assert (now["order_id"], now["status"], now["line"]) == (order_id, "PLACED", None)
    steps = []
    eta = now["eta_minutes"]
    for minutes in (1, 2, eta - 4, 1):
        make_older(order_id, minutes)
        (now,) = updates(browser)
        steps.append((now["status"], now["line"]))
    assert steps == [
        ("ACCEPTED", "The restaurant accepted your order: Mysore Masala Dosa."),
        ("PREPARING", "Your order is being prepared: Mysore Masala Dosa."),
        ("OUT_FOR_DELIVERY", "Your order is out for delivery: Mysore Masala Dosa."),
        ("DELIVERED", "Your order was delivered: Mysore Masala Dosa."),
    ]
    assert now["since"] > now["placed_at"]


def test_a_cancelled_order(browser):
    order_id = order_now(browser)
    browser.post(f"/api/orders/{order_id}/cancel")
    (now,) = updates(browser)
    assert (now["status"], now["line"]) == (
        "CANCELLED",
        "Your order was cancelled: Mysore Masala Dosa.",
    )
    assert now["since"] >= now["placed_at"]


def test_the_line_is_hinglish_in_a_hinglish_chat(browser):
    order_id = order_now(browser)
    speak_hinglish(browser)
    make_older(order_id, 3)
    (now,) = updates(browser)
    assert now["line"] == "Aapka order ban raha hai: Mysore Masala Dosa."


def test_two_active_orders_say_which_one(browser):
    first = order_now(browser, DOSA)
    make_older(first, 4)
    second = order_now(browser, VADA)
    make_older(second, 1)
    lines = [one["line"] for one in updates(browser)]  # the newest first
    assert lines == [
        "The restaurant accepted your order: Medu Vada (Chaat Hub 1).",
        "Your order is being prepared: Mysore Masala Dosa (Chaat Hub 1).",
    ]


def test_two_active_orders_of_the_same_food_have_their_time(browser):
    for minutes in (4, 2):
        make_older(order_now(browser, DOSA), minutes)
    lines = [one["line"] for one in updates(browser)]
    end = re.compile(r": Mysore Masala Dosa \(Chaat Hub 1, (\d+:\d\d [AP]M)\)\.$")
    times = {end.search(line)[1] for line in lines}
    assert len(times) == 2


def test_an_order_that_arrives_while_the_same_food_is_on_its_way(browser):
    first, _ = order_now(browser), order_now(browser)
    make_older(first, 200)
    line = updates(browser)[1]["line"]
    assert line.startswith("Your order was delivered: Mysore Masala Dosa (Chaat Hub 1, ")


def test_a_page_that_slept_for_days_hears_that_the_order_arrived(browser):
    order_id = order_now(browser)
    make_older(order_id, 60 * 24 * 6)
    assert [one["status"] for one in updates(browser)] == ["DELIVERED"]
    make_older(order_id, 60 * 24 * 2)  # no login is that old
    assert updates(browser) == []


def test_no_update_is_saved_in_the_chat(browser):
    """A yes counts only for the last message, so a status line must never become one."""
    chat = browser.get("/api/chat").json()
    order_id = order_now(browser)
    make_older(order_id, 5)
    updates(browser)
    stream(browser, [])
    with transaction() as db:
        query = select(func.count()).select_from(ChatMessage)
        count = db.scalar(query.filter_by(conversation_id=uuid.UUID(chat["conversation_id"])))
    assert count == 0


# The stream


class Clock:
    """Time that only moves when the stream waits. Before each check, the next change happens."""

    def __init__(self, changes) -> None:
        self.now = 0.0
        self.pauses = 0
        self.changes = list(changes)

    async def pause(self, seconds: float) -> None:
        assert seconds == 3
        self.now += seconds
        self.pauses += 1
        if self.changes:
            change = self.changes.pop(0)
            if change:
                change()


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """No test really waits."""
    clock = Clock([])
    monkeypatch.setattr(order_stream, "pause", clock.pause)
    monkeypatch.setattr(order_stream, "seconds_now", lambda: clock.now)
    stream.clock = clock
    return clock


def stream(browser, changes) -> list[tuple[str, dict]]:
    """Everything the stream sent until it ended: (name of the event, data)."""
    stream.clock.changes = list(changes)
    answer = browser.get(LIVE)
    assert answer.status_code == 200, answer.text
    assert answer.headers["content-type"].startswith("text/event-stream")
    assert "no-cache" in answer.headers["cache-control"]
    events = []
    for part in answer.text.split("\n\n"):
        if not part:
            continue
        lines = dict(line.split(": ", 1) for line in part.split("\n"))
        events.append((lines.get("event", "message"), json.loads(lines["data"])))
    return events


def statuses(events) -> list[list[str]]:
    return [[one["status"] for one in data["orders"]] for name, data in events if name == "message"]


def test_the_stream_sends_each_change_once_and_ends_after_the_delivery(browser, clock):
    order_id = order_now(browser)
    eta = updates(browser)[0]["eta_minutes"]
    moves = [None, 1, None, None, 2, eta - 4, None, 1]
    changes = [move and (lambda move=move: make_older(order_id, move)) for move in moves]
    events = stream(browser, changes)
    assert statuses(events) == [
        ["PLACED"],
        ["ACCEPTED"],
        ["PREPARING"],
        ["OUT_FOR_DELIVERY"],
        ["DELIVERED"],
    ]
    assert clock.pauses == len(moves)  # it ended at once
    assert events[-1][0] == "message"  # and says no "again"


def test_the_first_event_has_the_status_now(browser):
    """So after a reconnect the page knows what happened meanwhile."""
    order_id = order_now(browser)
    make_older(order_id, 5)
    events = stream(browser, [lambda: browser.post("/api/logout")])
    assert statuses(events) == [["PREPARING"]]


def test_the_stream_ends_after_four_minutes_and_asks_to_come_again(browser, clock):
    order_now(browser)
    events = stream(browser, [])
    names = [name for name, _ in events]
    assert names[0] == "message" and names[-1] == "again"
    assert set(names[1:-1]) == {"ping"} and len(names) > 10  # the page hears that it is alive
    assert 237 <= clock.now <= 243


def test_without_an_active_order_the_stream_ends_at_once(browser, clock):
    assert statuses(stream(browser, [])) == [[]]
    assert clock.pauses == 0


def test_a_cancelled_order_ends_the_stream(browser):
    order_id = order_now(browser)
    events = stream(browser, [lambda: browser.post(f"/api/orders/{order_id}/cancel")])
    assert statuses(events) == [["PLACED"], ["CANCELLED"]]


def test_a_new_order_comes_into_an_open_stream(browser):
    first = order_now(browser)
    make_older(first, 5)
    done = [lambda: order_now(browser, VADA), lambda: browser.post("/api/logout")]
    assert statuses(stream(browser, done)) == [["PREPARING"], ["PLACED", "PREPARING"]]


def test_the_stream_holds_no_connection_while_it_waits(browser, seeded):
    order_id = order_now(browser)
    before = seeded.pool.checkedout()
    seen = []
    changes = [
        lambda: seen.append(seeded.pool.checkedout()),
        lambda: browser.post(f"/api/orders/{order_id}/cancel"),
    ]
    stream(browser, changes)
    assert seen == [before]


def test_a_problem_with_the_database_ends_the_stream_quietly(browser, monkeypatch):
    order_now(browser)
    real = order_stream.look

    def fail():
        def broken(*_):
            raise OperationalError("select", {}, Exception("gone"))

        monkeypatch.setattr(order_stream, "look", broken)

    events = stream(browser, [fail])
    monkeypatch.setattr(order_stream, "look", real)
    assert statuses(events) == [["PLACED"]] and events[-1][0] == "message"


def test_too_many_streams_are_refused(browser):
    order_now(browser)
    codes = [browser.get(LIVE).status_code for _ in range(order_stream.STREAMS_PER_MINUTE + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {200}


# Whose orders


def test_only_a_logged_in_person_gets_updates(seeded):
    for path in (UPDATES, LIVE):
        answer = new_browser().get(path)
        assert (answer.status_code, answer.json()["code"]) == (401, "NOT_LOGGED_IN")
        with_token = new_browser().get(path, headers={"Authorization": f"Bearer {eval_token()}"})
        assert with_token.status_code == 401  # a key for /mcp is no login


def test_nobody_gets_the_updates_of_somebody_else(browser):
    order_id = order_now(browser)
    other = new_browser()
    sign_up(other)
    set_up(other)
    owner = user_id_of(browser)
    for path in (UPDATES, LIVE):
        # What the request says about the person or the order changes nothing.
        query = f"?user_id={owner}&order_id={order_id}"
        answer = other.get(path + query, headers={"Last-Event-ID": order_id})
        assert answer.status_code == 200
        assert order_id not in answer.text and "Dosa" not in answer.text
    assert updates(browser)[0]["order_id"] == order_id


def test_a_demo_guest_gets_their_own(seeded):
    guest = new_browser()
    assert guest.post("/api/demo").status_code < 300
    assert set_up(guest).status_code == 201
    # The sample orders are days old: none of them is on its way.
    assert {one["status"] for one in updates(guest)} <= {"DELIVERED"}
    guest.post("/api/cart/add", json={"dish_id": VADA, "quantity": 1})
    preview = guest.post("/api/previews").json()
    path = f"/api/previews/{preview['confirmation_id']}/approve"
    order_id = guest.post(path).json()["order_id"]
    events = stream(guest, [lambda: guest.post(f"/api/orders/{order_id}/cancel")])
    assert [one[0] for one in statuses(events)] == ["PLACED", "CANCELLED"]
    assert events[0][1]["orders"][0]["order_id"] == order_id


def test_the_stream_ends_when_the_person_logs_out(browser, clock):
    order_id = order_now(browser)
    changes = [lambda: browser.post("/api/logout"), lambda: make_older(order_id, 1)]
    assert statuses(stream(browser, changes)) == [["PLACED"]]
    assert clock.pauses == 1


def test_no_address_is_sent(browser):
    order_id = order_now(browser)
    make_older(order_id, 5)
    assert "12 MG Road" not in browser.get(UPDATES).text
