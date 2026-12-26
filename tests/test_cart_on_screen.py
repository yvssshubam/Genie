"""After Genie changes the cart or an order, the page shows what the server has now.

The chats are real and only the AI is a fake. Node runs the website's own code, and gets the real
answers of our server.
"""

import json
import subprocess
from pathlib import Path

import pytest

from app.db.models import Dish
from app.db.session import transaction
from tests.helpers import FakeAI, only_version, open_chat
from tests.test_answer_steps import needs_packages
from tests.test_chat import with_preview
from tests.test_waiter import ask, look

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

SRC = Path(__file__).parent.parent / "web" / "src"
DOSA, OTHER, THIRD = "D0001", "D0005", "D0006"  # from one restaurant
# Our server, as it answers after the change: "GET /api/cart" and so on.
START = """
globalThis.window = globalThis
let text = ''
for await (const part of process.stdin) text += part
const given = JSON.parse(text)
const calls = []
globalThis.fetch = async (path, { method }) => {
  calls.push(`${method} ${path}`)
  const [status, answer] = given.server[`${method} ${path}`] ?? [404, { code: 'NOT_FOUND' }]
  return new Response(JSON.stringify(answer), { status })
}
const { callServer } = await import('./api.js')
const loadCart = () => callServer('GET', '/api/cart')
const loadOrders = () => callServer('GET', '/api/orders')
"""
AFTER = """
const { afterAnswer } = await import('./menu/afterAnswer.js')
const now = await afterAnswer({ ...given, loadCart, loadOrders })
console.log(JSON.stringify({ ...now, calls }))
"""


def in_node(code: str, **given):
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", START + code],
        input=json.dumps(given),
        capture_output=True,
        cwd=SRC,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def server_now(chat, *more: str) -> dict:
    """The answers of the real server now, for the calls that the page may make."""
    cart = chat.browser.get("/api/cart").json()
    paths = ["/api/cart", "/api/orders", *more]
    if cart["restaurant"]:
        paths.append(f"/api/restaurants/{cart['restaurant']['restaurant_id']}/menu")
    answers = {}
    for path in paths:
        answer = chat.browser.get(path)
        answers[f"GET {path}"] = [answer.status_code, answer.json()]
    new = chat.browser.post("/api/previews")
    return answers | {"POST /api/previews": [new.status_code, new.json()]}


def open_checkout(chat, *dishes: str) -> dict:
    """The person opens the cart page: the order that is on the screen then."""
    for dish in dishes:
        body = {"dish_id": dish, "quantity": 1}
        assert chat.browser.post("/api/cart/add", json=body).status_code == 200
    preview = chat.browser.post("/api/previews").json()
    return {
        "cart": chat.browser.get("/api/cart").json(),
        "more": [],
        "preview": preview,
        "message": None,
        "problem": None,
    }


def after(chat, shown: dict | None, path: str = "/cart") -> dict:
    """What the page shows after the newest answer."""
    old = [f"/api/previews/{shown['preview']['confirmation_id']}"] if shown else []
    if preview_id := chat.last()["preview_id"]:
        old.append(f"/api/previews/{preview_id}")
    given = {"chat": chat.page(), "path": path, "shown": shown, "server": server_now(chat, *old)}
    return in_node(AFTER, **given)


def genie_does(chat, play, *calls, text="please change my order") -> None:
    """The AI only answers in words after it, so the server shows no new order in the chat."""
    play(FakeAI(*([call] for call in calls), "Done."))
    chat.say(text)


def set_to(dish: str, quantity: int):
    return "add_to_cart", {"dish_id": dish, "quantity": quantity, "mode": "set"}


@pytest.mark.parametrize(
    "calls",
    [
        [set_to(OTHER, 0)],  # remove
        [set_to(OTHER, 3)],  # another number
        [("add_to_cart", {"dish_id": THIRD})],  # add
        [set_to(OTHER, 0), set_to(DOSA, 0)],  # clear
    ],
    ids=["remove", "number", "add", "clear"],
)
def test_the_cart_page_shows_the_new_cart_after_a_text_answer(server, play, calls):
    chat = open_chat(server, address_text="1 Test Street")
    shown = open_checkout(chat, DOSA, OTHER)
    with transaction() as db:
        third = db.get_one(Dish, THIRD).name
    with only_version(THIRD):
        genie_does(chat, play, *calls, text=f"please change my order, with a {third}")
    cart = chat.browser.get("/api/cart").json()
    assert cart["version"] > shown["cart"]["version"]
    now = after(chat, shown)
    if not cart["items"]:
        assert now["path"] == "/" and now["isEmptyNow"]
        return
    assert now["path"] == "/cart"
    assert now["order"]["cart"] == cart
    assert now["order"]["preview"]["total"] == cart["total"]
    old_id = shown["preview"]["confirmation_id"]
    assert now["order"]["preview"]["confirmation_id"] != old_id


def test_a_new_number_from_the_chat_shows_its_new_order(server, play):
    """ "Make it two" needs no AI, and its answer comes with a new order."""
    chat = open_chat(server, address_text="1 Test Street")
    shown = open_checkout(chat, DOSA)
    chat.say("make it two")
    now = after(chat, shown)
    assert [item["quantity"] for item in now["order"]["cart"]["items"]] == [2]
    assert now["order"]["preview"]["confirmation_id"] == chat.last()["preview_id"]


def test_an_answer_that_changes_nothing_keeps_the_order(server, play):
    """Also its button in the chat, which knows the budget of this chat."""
    chat = open_chat(server, address_text="1 Test Street")
    with_preview(chat, play)
    first = after(chat, None, path="/chat")["order"]
    ask(chat, play, "tell me about the spice levels", "Spice goes from 0 to 5.")
    now = after(chat, first)
    assert now["order"] == first and first["message"]
    assert "POST /api/previews" not in now["calls"]


def test_every_answer_reads_the_cart_and_the_orders_again(server, play):
    """The cart button, its total and the orders on their way: after an order, and after Genie
    cancels one."""
    chat = open_chat(server, address_text="1 Test Street")
    with_preview(chat, play)
    chat.say("yes")
    now = after(chat, None)
    order_id = chat.last()["order_id"]
    assert now["path"] == f"/orders/{order_id}"
    assert {"GET /api/cart", "GET /api/orders"} <= set(now["calls"])
    assert chat.browser.get("/api/cart").json()["item_count"] == 0
    genie_does(chat, play, ("cancel_order", {"order_id": order_id}))
    assert chat.browser.get(f"/api/orders/{order_id}").json()["status"] == "CANCELLED"
    now = after(chat, None, path=f"/orders/{order_id}")
    assert now["path"] == "/chat"
    assert {"GET /api/cart", "GET /api/orders"} <= set(now["calls"])


def test_dishes_to_choose_from_open_their_own_page(server, play):
    chat = open_chat(server)
    ask(chat, play, "something spicy", look(spice_min=4))
    assert after(chat, None)["path"] == "/chat"


NOW = """
const { orderNow } = await import('./menu/readOrder.js')
console.log(JSON.stringify(given.carts.map((cart) => orderNow(given.shown, cart))))
"""


def test_an_old_order_cannot_be_placed_while_the_new_one_is_made(server, play):
    """The page has the new cart before the new preview: its dishes and its total show at once."""
    chat = open_chat(server, address_text="1 Test Street")
    shown = open_checkout(chat, DOSA, OTHER)
    genie_does(chat, play, set_to(OTHER, 0))
    changed = chat.browser.get("/api/cart").json()
    genie_does(chat, play, set_to(DOSA, 0))
    empty = chat.browser.get("/api/cart").json()
    same, checking, gone = in_node(NOW, shown=shown, carts=[shown["cart"], changed, empty])
    assert same == shown
    assert checking["isChecking"] and checking["cart"] == changed
    assert gone == {"cart": empty, "isEmpty": True}


def test_the_server_refuses_the_old_order_after_every_change(server, play):
    chat = open_chat(server, address_text="1 Test Street")
    for number in (0, 3, 1):
        old = open_checkout(chat, DOSA, OTHER)["preview"]["confirmation_id"]
        genie_does(chat, play, set_to(OTHER, number))
        answer = chat.browser.post(f"/api/previews/{old}/approve")
        assert (answer.status_code, answer.json()["code"]) == (409, "CART_CHANGED")
    assert chat.browser.get("/api/orders").json()["orders"] == []


SIGNAL = """
const { talk } = await import('./menu/talk.js')
const headers = { 'Content-Type': 'text/event-stream' }
globalThis.fetch = async () => new Response(given.answer, { headers })
let signals = 0
const onCart = () => { signals++ }
await talk({ conversationId: 'c', text: 'hi', how: 'typed', onMessage: () => {}, onCart })
console.log(signals)
"""


@needs_packages
def test_the_page_hears_of_a_change_while_the_answer_still_comes(server, play):
    chat = open_chat(server)
    play(FakeAI([("add_to_cart", {"dish_id": DOSA})], [set_to(DOSA, 3)], "Done."))
    assert in_node(SIGNAL, answer=chat.say("a mysore masala dosa, no, three")) == 2


# When the cart can't be read, or is empty

NO_ANSWER = [503, {"code": "NOT_READY", "message": "Please try again."}]


@pytest.mark.parametrize("path", ["/api/cart", "/api/restaurants/R001/menu"])
def test_an_order_that_could_not_be_checked_can_not_be_placed(server, play, path):
    """The old order stayed on the page with its button, although Genie had removed the dish."""
    chat = open_chat(server, address_text="1 Test Street")
    shown = open_checkout(chat, DOSA, OTHER)
    genie_does(chat, play, set_to(OTHER, 0))
    cart = chat.browser.get("/api/cart").json()
    path = path.replace("R001", cart["restaurant"]["restaurant_id"])
    answers = server_now(chat, f"/api/previews/{shown['preview']['confirmation_id']}")
    given = {"chat": chat.page(), "path": "/cart", "shown": shown}
    now = in_node(AFTER, **given, server=answers | {f"GET {path}": NO_ANSWER})
    assert now["path"] == "/cart" and now["order"]["isChecking"]


def test_a_new_order_that_can_not_be_read_opens_the_page_that_tries_again(server, play):
    chat = open_chat(server, address_text="1 Test Street")
    with_preview(chat, play)
    given = {"chat": chat.page(), "path": "/chat", "shown": None}
    now = in_node(AFTER, **given, server=server_now(chat) | {"GET /api/cart": NO_ANSWER})
    assert (now["path"], now["order"]) == ("/cart", None)


@pytest.mark.parametrize("text", ["please change my order", "ye dosa hata do"])
def test_an_empty_cart_leads_back_to_the_menu(server, play, text):
    chat = open_chat(server, address_text="1 Test Street")
    shown = open_checkout(chat, DOSA)
    genie_does(chat, play, set_to(DOSA, 0), text=text)
    now = after(chat, shown)
    assert now["path"] == "/" and now["order"] is None and now["isEmptyNow"]


def test_also_when_it_was_emptied_in_another_tab(server, play):
    """The answer has nothing to do with the cart."""
    chat = open_chat(server, address_text="1 Test Street")
    shown = open_checkout(chat, DOSA)
    body = {"dish_id": DOSA, "quantity": 0}
    assert chat.browser.post("/api/cart/quantity", json=body).status_code == 200
    ask(chat, play, "tell me about the spice levels", "Spice goes from 0 to 5.")
    now = after(chat, shown)
    assert now["path"] == "/" and now["isEmptyNow"]


TRY = """
const { keepTrying } = await import('./keepTrying.js')
let tries = 0
const read = async () => {
  if (++tries < 3) throw new Error('away')
  return 'the cart'
}
const waits = []
const wait = async (time) => waits.push(time)
const found = await keepTrying(read, { wait })
tries = -100
let stopped = null
await keepTrying(read, { times: 4, wait }).catch((error) => { stopped = error.message })
let isGone = false
tries = -100
const gone = await keepTrying(read, { wait: async () => { isGone = true }, isGone: () => isGone })
console.log(JSON.stringify({ found, stopped, waits: waits.length, tries, gone: gone ?? null }))
"""


def test_the_cart_is_read_again_until_it_works():
    now = in_node(TRY)
    assert now == {"found": "the cart", "stopped": "away", "waits": 5, "tries": -99, "gone": None}
