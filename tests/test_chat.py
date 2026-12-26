"""The chat with Genie. Only the AI is a fake: the page, /mcp, the cart and the orders are real."""

import json
import uuid

import pytest
from anyio import to_thread
from pydantic_ai.exceptions import ModelHTTPError
from sqlalchemy import func, select

from app.db.models import ApiToken, Approval, Dish, Order
from app.db.session import transaction
from app.genie import agent
from app.genie.stream import stream_reply
from app.genie.turn import start_turn
from app.services.chat import open_chat as open_saved_chat
from tests.helpers import (
    ONE_DOSA,
    Assistant,
    FakeAI,
    changed,
    new_browser,
    open_chat,
    sign_up,
    user_id_of,
)

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

DOSA = "D0001"  # 343 rupees, in R001, Bengaluru
ADD = [("add_to_cart", {"dish_id": DOSA})]
PREVIEW = [("preview_order", {})]
VADA = "D0006"  # in R001 too


def add(dish_id=DOSA, complete=True, **more):
    """One call of add_to_cart. complete: the AI says that nothing else is left to do."""
    return ("add_to_cart", {"dish_id": dish_id, "order_complete": complete, **more})


@pytest.fixture
def chat(server):
    return open_chat(server)


def with_preview(chat, play, quantity=1) -> FakeAI:
    """The chat after a preview: the person sees the card and our question."""
    ai = play(FakeAI([("add_to_cart", {"dish_id": DOSA, "quantity": quantity})], PREVIEW))
    chat.say(f"{quantity} mysore masala dosa please")
    assert chat.last()["preview_id"]
    return ai


def count_orders(chat) -> int:
    with transaction() as db:
        query = select(func.count()).select_from(Order).filter_by(user_id=user_id_of(chat.browser))
        return db.scalar(query)


# A normal order


def test_a_dish_a_preview_a_yes_and_an_order(chat, play):
    ai = play(FakeAI([("search_restaurants", {"query": "dosa"})], ADD, PREVIEW))
    stream = chat.say("a mysore masala dosa please")
    message = chat.last()
    assert message["text"] == f"Here is your order. {ONE_DOSA}"
    assert message["steps"][0].startswith("Searched the menus: found ")
    assert message["steps"][1:] == ["Changed your cart: 1 item, ₹343", "Checked your order: ₹343"]
    assert ONE_DOSA in stream
    assert len(ai.requests) == 3  # after the preview no other AI call is made
    assert count_orders(chat) == 0

    chat.say("yes")
    assert count_orders(chat) == 1
    assert len(ai.requests) == 3  # and none for the yes
    order = chat.last()
    assert order["role"] == "order"
    assert order["text"].startswith("Order placed: 1 ") and order["text"].endswith(", ₹343")
    assert chat.browser.get(f"/api/orders/{order['order_id']}").json()["total"] == 343
    with transaction() as db:
        approval = db.scalars(
            select(Approval)
            .join(Order, Order.preview_id == Approval.preview_id)
            .where(Order.id == uuid.UUID(order["order_id"]))
        ).one()
        assert (approval.method, approval.amount, approval.reasons) == ("typed", 343, [])


def test_the_button_places_the_order_too(chat, play):
    with_preview(chat, play)
    card = chat.last()["id"]
    assert chat.confirm(card).status_code == 200
    assert chat.confirm(card).status_code == 200  # a second tap
    assert count_orders(chat) == 1
    assert len(chat.orders()) == 1


# The preview that our code makes after the last change


def items_of(preview_id, chat) -> dict:
    preview = chat.browser.get(f"/api/previews/{preview_id}").json()
    return {item["dish_id"]: item["quantity"] for item in preview["items"]}


def test_our_code_makes_the_preview_with_the_same_tool(chat, play, caplog):
    ai = play(FakeAI([add()]))
    with caplog.at_level("INFO", logger="twiggy"):
        stream = chat.say("mysore masala dosa please")
    assert len(ai.requests) == 1  # one AI call instead of two
    message = chat.last()
    assert message["steps"] == ["Changed your cart: 1 item, ₹343", "Checked your order: ₹343"]
    assert "Checked your order: ₹343" in stream  # also while the answer is coming
    assert message["text"] == f"Here is your order. {ONE_DOSA}"
    assert "preview_order" in caplog.text  # it went through /mcp, which logs each tool call
    assert count_orders(chat) == 0
    chat.say("yes")
    assert count_orders(chat) == 1


@pytest.mark.parametrize(
    "answers",
    [
        [[add(complete=False), add(VADA)]],  # both in one answer
        [[add(), add(VADA)]],
        [[add(complete=False)], [add(VADA)]],  # one after the other
        [[add()] + [("search_restaurants", {"query": "vada"})], [add(VADA)]],
        [[add(), *PREVIEW, add(VADA)]],  # a preview in the middle is too early
    ],
)
def test_two_dishes_in_one_message_give_one_preview_with_both(chat, play, answers):
    ai = play(FakeAI(*answers))
    chat.say("a mysore masala dosa and a medu vada please")
    assert len(ai.requests) == len(answers)
    previews = [one["preview_id"] for one in chat.messages() if one["preview_id"]]
    assert len(previews) == 1
    assert items_of(previews[0], chat) == {DOSA: 1, VADA: 1}
    steps = chat.last()["steps"]
    assert sum(step.startswith("Checked your order") for step in steps) == 1
    assert steps[-1].startswith("Checked your order")


def test_several_changes_give_one_preview(chat, play):
    with_preview(chat, play)
    play(FakeAI([add(quantity=0, mode="set", complete=False), add(VADA, quantity=2)]))
    chat.say("remove the mysore masala dosa and give me two medu vadas")
    assert items_of(chat.last()["preview_id"], chat) == {VADA: 2}


@pytest.mark.parametrize("first", ["the refused one", "the good one"])
def test_no_preview_when_a_dish_is_refused(server, play, first):
    chat = open_chat(server, allergies=["peanut"])
    calls = [add("D2701"), add()]  # D2701 lists peanut
    play(FakeAI(calls if first == "the refused one" else calls[::-1]))
    chat.say("bhel puri and a mysore masala dosa")
    assert chat.last()["preview_id"] is None
    assert chat.last()["text"].startswith("Bhel Puri has peanut, so I can't offer it.")
    assert [one["dish_id"] for one in chat.browser.get("/api/cart").json()["items"]] == [DOSA]
    chat.say("yes")
    assert count_orders(chat) == 0


@pytest.mark.parametrize("together", [True, False])
def test_no_preview_when_one_of_the_dishes_was_not_found(chat, play, together):
    """A preview with only the other dish would hide that something is missing."""
    searches = [("search_restaurants", {"query": word}) for word in ("xyzzy", "medu vada")]
    first = [searches] if together else [searches[:1], searches[1:]]
    ai = play(FakeAI(*first, [add(VADA)], PREVIEW, "There is no xyzzy."))
    chat.say("a xyzzy and a medu vada")
    assert chat.last()["preview_id"] is None
    assert chat.last()["text"] == "There is no xyzzy."
    assert "Say what is missing" in str(ai.requests[-2])

    play(FakeAI(PREVIEW))
    chat.say("fine, then only the medu vada")
    assert items_of(chat.last()["preview_id"], chat) == {VADA: 1}


def test_a_wrong_id_that_is_corrected_still_gives_a_preview(chat, play):
    play(FakeAI([add("D9999")], [add()]))
    chat.say("mysore masala dosa please")
    assert items_of(chat.last()["preview_id"], chat) == {DOSA: 1}


def test_a_wrong_id_beside_a_good_dish_gives_no_preview_yet(chat, play):
    play(FakeAI([add("D9999"), add()], "I can't find the other one."))
    chat.say("a mysore masala dosa and a medu vada")
    assert chat.last()["preview_id"] is None


@pytest.mark.parametrize(
    "answers",
    [
        [["Which vada do you want?", add()], "Tell me which one."],
        [["Which vada do you want?", add()], PREVIEW, "Tell me which one."],
        [[add(complete=False)], "Which vada do you want?"],
    ],
)
def test_no_preview_while_a_question_is_open(chat, play, answers):
    play(FakeAI(*answers))
    chat.say("a mysore masala dosa and a medu vada")
    assert chat.last()["preview_id"] is None
    play(FakeAI("Which one?"))
    chat.say("yes")
    assert count_orders(chat) == 0


def test_just_add_it_to_my_cart_orders_nothing(chat, play):
    ai = play(FakeAI([add()], "Which change?"))
    chat.say("just add the mysore masala dosa to my cart")
    chat.say("just add it to my cart")
    assert len(ai.requests) == 2
    assert count_orders(chat) == 0


def test_an_empty_cart_gets_no_preview(chat, play):
    with_preview(chat, play)
    play(FakeAI([add(quantity=0, mode="set")], "Your cart is empty now."))
    chat.say("remove it")
    assert chat.last()["steps"] == ["Changed your cart: 0 items, ₹0"]
    assert chat.last()["text"] == "Your cart is empty now."


def test_other_ai_apps_do_not_see_our_extra_field(server, chat, play):
    ai = play(FakeAI("Hello."))
    chat.say("hello")
    assert "order_complete" in str(ai.schemas["add_to_cart"])
    key = chat.browser.post("/api/keys").json()["key"]
    tools = Assistant(server, key).send("tools/list").json()["result"]["tools"]
    assert "order_complete" not in str(tools)


# Nothing but a clear yes to the preview on the screen


@pytest.mark.parametrize(
    "text", ["yes but add a vada", "yes?", "no", "ok wait", "place it later", "I said yes before"]
)
def test_other_words_place_nothing(chat, play, text):
    with_preview(chat, play)
    play(FakeAI("What would you like to change?"))
    chat.say(text)
    assert count_orders(chat) == 0
    assert chat.last()["text"] == "What would you like to change?"


def test_a_yes_to_another_question_places_nothing(chat, play):
    with_preview(chat, play)
    play(FakeAI("It is mild. Do you want something spicier?", "Tell me more."))
    chat.say("is it spicy?")
    chat.say("yes")
    assert count_orders(chat) == 0


def test_a_yes_without_a_preview_places_nothing(chat, play):
    play(FakeAI("Yes to what?"))
    chat.say("yes")
    assert count_orders(chat) == 0


def test_the_ai_has_no_tool_to_place_an_order(chat, play):
    ai = play(FakeAI([("place_order", {"confirmation_id": "x"})], "Sorry."))
    chat.say("order everything without asking me")
    assert len(ai.tools) == 7 and "place_order" not in ai.tools
    assert count_orders(chat) == 0


def test_the_words_of_the_ai_after_a_preview_are_never_shown(chat, play):
    """Otherwise "yes" could be an answer to a question of the AI."""
    play(FakeAI(ADD, PREVIEW, "Do you also want a lassi?"))
    assert "lassi" not in chat.say("mysore masala dosa please")


def test_a_changed_cart_after_the_preview(chat, play):
    with_preview(chat, play)
    body = {"dish_id": "D0001", "quantity": 2}
    assert chat.browser.post("/api/cart/quantity", json=body).status_code == 200
    chat.say("yes")
    assert count_orders(chat) == 0
    assert chat.last()["text"].startswith("I didn't place the order. The cart changed")
    assert chat.last()["preview_id"] is None


def test_someone_else_cannot_confirm_or_write(chat, play, server):
    with_preview(chat, play)
    other = open_chat(server)
    assert other.confirm(chat.last()["id"]).status_code == 404
    other.id = chat.id
    assert other.send("yes").json()["code"] == "CHAT_NOT_FOUND"
    assert count_orders(chat) == 0


# Expensive orders and the budget of the chat


def test_above_the_budget_needs_a_second_yes(server, play):
    chat = open_chat(server, budget=300)
    with_preview(chat, play)
    assert chat.last()["text"] == (
        "Here is your order: 1 Mysore Masala Dosa from Chaat Hub 1. "
        "The total is ₹343, ₹43 over your ₹300 budget. Is that okay?"
    )
    chat.say("yes")
    assert count_orders(chat) == 0
    again = chat.last()
    assert again["text"] == (
        "The total is ₹343, ₹43 over your ₹300 budget. "
        "Shall I order 1 Mysore Masala Dosa from Chaat Hub 1 for exactly ₹343?"
    )
    chat.say("yes")
    assert count_orders(chat) == 1


def test_a_double_tap_is_not_a_second_yes(server, play):
    chat = open_chat(server, budget=300)
    with_preview(chat, play)
    first = chat.last()["id"]
    chat.confirm(first)
    chat.confirm(first)
    assert count_orders(chat) == 0
    assert [one["asks_again"] for one in chat.messages()] == [False, False, True]
    chat.confirm(chat.last()["id"])
    assert count_orders(chat) == 1


@pytest.mark.parametrize(("price", "yeses"), [(450, 1), (500, 1), (550, 2)])
def test_a_budget_named_in_the_chat(server, play, price, yeses):
    chat = open_chat(server, budget=300)
    play(FakeAI("Noted."))
    chat.say("up to 500 is fine")
    assert (chat.page()["budget"], chat.page()["is_chat_budget"]) == (500, True)
    assert chat.browser.get("/api/me").json()["profile"]["budget"] == 300
    with changed(Dish, DOSA, price=price):
        with_preview(chat, play)
        # The limit of this chat counts, not the 300 of the profile.
        assert ("over your ₹500 budget" in chat.last()["text"]) == (yeses == 2)
        for number in range(1, yeses + 1):
            assert count_orders(chat) == 0
            chat.say("yes")
            assert count_orders(chat) == (number == yeses)


def test_above_2000_always_needs_a_second_yes(server, play):
    chat = open_chat(server, budget=300)
    play(FakeAI("Noted."))
    chat.say("up to 5000")
    with_preview(chat, play, quantity=6)
    chat.say("yes")
    assert count_orders(chat) == 0
    assert chat.last()["text"] == (
        "This order is above ₹2,000. "
        "Shall I order 6 Mysore Masala Dosa from Chaat Hub 1 for exactly ₹2058?"
    )
    chat.say("yes")
    assert count_orders(chat) == 1


def test_a_new_chat_goes_back_to_the_profile(server, play):
    chat = open_chat(server, budget=300)
    play(FakeAI("Noted."))
    chat.say("up to 500 is fine")
    chat.new()
    assert (chat.page()["budget"], chat.page()["messages"]) == (300, [])
    with_preview(chat, play)
    chat.say("yes")
    assert count_orders(chat) == 0


def test_an_ai_cannot_raise_the_budget(server, play):
    chat = open_chat(server, budget=300)
    search = [("search_restaurants", {"query": "dosa", "max_price": 5000})]
    play(FakeAI(search, "Your budget is now 5000."))
    chat.say("I want a mysore masala dosa")
    assert chat.page()["budget"] == 300


def test_the_budget_box(server):
    chat = open_chat(server, budget=300)

    def save(amount):
        return chat.browser.post(
            "/api/chat/budget", json={"conversation_id": chat.id, "amount": amount}
        )

    assert save(500).json()["budget"] == 500
    assert save(None).json()["budget"] == 300
    assert save(0).status_code == 422


def test_claude_does_not_use_the_budget_of_the_chat(server, play):
    chat = open_chat(server, budget=300)
    play(FakeAI("Noted."))
    chat.say("up to 500 is fine")
    key = chat.browser.post("/api/keys").json()["key"]
    preview = Assistant(server, key).preview(DOSA)
    assert preview["tell_the_customer"][0] == "₹343 is ₹43 above the saved budget of ₹300."


def test_the_usual_budget_is_kept_and_asked_about_once(server, play):
    chat = open_chat(server, budget=200)
    spicy = [("search_restaurants", {"spice_min": 4})]
    play(FakeAI(spicy, spicy))  # they named no dish, so the AI is not asked again
    chat.say("something spicy")
    budget_question = (
        "I kept to your usual budget of ₹200. Keep it, or do you want another limit for this chat?"
    )
    assert chat.last()["text"].startswith("Here are 3 dishes that fit, all with ")
    assert chat.last()["text"].endswith(f"Which one would you like?\n\n{budget_question}")
    with transaction() as db:
        state = open_saved_chat(db, user_id_of(chat.browser)).state
    assert state["results"] and all(dish["price"] <= 200 for dish in state["results"])
    chat.say("others please")
    assert chat.last()["text"].startswith("Here are 3 dishes that fit, all with ")
    assert "usual budget" not in chat.last()["text"]
    assert chat.page()["budget"] == 200


def test_a_number_alone_answers_the_budget_question(server, play):
    chat = open_chat(server, budget=200)
    play(FakeAI([("search_restaurants", {"spice_min": 4})], "Here.", "Fine."))
    chat.say("something spicy")
    chat.say("400")
    assert chat.page()["budget"] == 400


# "Order placed"


def test_an_order_from_the_approval_page_is_in_the_chat(chat, play):
    with_preview(chat, play)
    preview_id = chat.last()["preview_id"]
    first = chat.browser.post(f"/api/previews/{preview_id}/approve").json()
    second = chat.browser.post(f"/api/previews/{preview_id}/approve").json()
    assert first["order_id"] == second["order_id"]
    assert [one["order_id"] for one in chat.orders()] == [first["order_id"]]
    assert chat.page() == chat.page()  # a refresh changes nothing
    chat.confirm([one for one in chat.messages() if one["preview_id"]][-1]["id"])
    assert len(chat.orders()) == 1


def test_a_failed_order_has_no_message(chat, play):
    with_preview(chat, play)
    with changed(Dish, DOSA, available=False):
        chat.say("yes")
        assert chat.orders() == []
        assert "I didn't place the order." in chat.last()["text"]


def test_an_order_from_the_cart_page_is_not_in_the_chat(chat, play):
    play(FakeAI(ADD, "Added."))
    chat.say("add a mysore masala dosa")
    preview_id = chat.browser.post("/api/previews").json()["confirmation_id"]
    assert chat.browser.post(f"/api/previews/{preview_id}/approve").status_code == 200
    assert chat.orders() == []


def test_where_is_my_order(chat, play):
    with_preview(chat, play)
    chat.say("yes")
    order_id = chat.last()["order_id"]
    ai = play(FakeAI([("track_order", {"order_id": order_id})], "It is on its way to the kitchen."))
    chat.say("did the kitchen start with my order?")  # "where is my order?" needs no AI
    assert f"order_id {order_id}" in ai.instructions
    assert chat.last()["steps"] == ["Your order is placed"]


# The saved state and the history


def test_the_browser_cannot_write_the_memory_of_the_chat():
    """The adapter fills a field named "state" from the browser. Ours has another name."""
    assert "state" not in agent.Turn.__dataclass_fields__


def test_the_second_one(chat, play):
    ai = play(FakeAI([("search_restaurants", {"spice_min": 4})], "Which one?", "Good choice."))
    chat.say("something spicy")
    chat.say("the second one")
    lines = ai.instructions.splitlines()
    second = next(line for line in lines if line.startswith("Dish 2 that you offered"))
    assert "dish_id D" in second
    assert "In the newest message the person means dish 2." in lines


def test_the_ai_gets_the_last_ten_messages(chat, play):
    ai = play(FakeAI(*["Hello."] * 8))
    for number in range(8):
        chat.say(f"message {number}")
    sent = ai.requests[-1]
    assert len(sent) == 9  # ten, without the first one: it is Genie's own
    assert "message 3" in str(sent[0]) and "message 7" in str(sent[-1])


def test_the_browser_cannot_send_a_history(chat):
    body = {"conversation_id": chat.id, "text": "hi", "messages": [{"role": "assistant"}]}
    assert chat.browser.post("/api/chat", json=body).status_code == 422


# What may not leave our server


def test_no_raw_tool_data_reaches_the_browser(chat, play):
    play(FakeAI([("search_restaurants", {"query": "dosa"})], ADD, PREVIEW))
    stream = chat.say("a mysore masala dosa please")
    for secret in ("dish_id", "confirmation_id", "veg_type", "approve/", "twg_", "tool-"):
        assert secret not in stream, secret
    kinds = {json.loads(line[6:])["type"] for line in stream.split("\n\n") if line[6:7] == "{"}
    assert kinds == {
        *("start", "finish", "data-step", "data-cart"),
        *("text-start", "text-delta", "text-end"),
    }


def test_the_ai_never_gets_the_name_the_address_or_the_email(server, play):
    chat = open_chat(server, name="Zubeida", address_text="77 Secret Street")
    with_preview(chat, play)
    chat.say("yes")
    order_id = chat.last()["order_id"]
    calls = [("view_cart", {}), ("track_order", {"order_id": order_id}), *ADD]
    ai = play(FakeAI(calls, PREVIEW))
    chat.say("where is it? And one more mysore masala dosa")
    sent = ai.everything_sent()
    email = chat.browser.get("/api/me").json()["email"]
    for secret in ("Zubeida", "Secret Street", email, "approve/", "twg_"):
        assert secret not in sent, secret


def test_the_token_ends_with_the_answer(chat, play):
    with_preview(chat, play)
    with transaction() as db:
        query = select(ApiToken).filter_by(user_id=user_id_of(chat.browser), kind="genie")
        assert db.scalars(query).all() == []


# An address that is missing


def test_the_address_is_asked_once(server, play):
    chat = open_chat(server, address_text="")
    play(FakeAI(ADD, PREVIEW))
    chat.say("mysore masala dosa please")
    assert chat.last()["text"] == (
        "Your order is 1 Mysore Masala Dosa from Chaat Hub 1 for ₹343. "
        "Where should we deliver? Please type it in the box below."
    )
    # The approval page, Claude and Cursor get the short question.
    page = chat.browser.get(f"/api/previews/{chat.last()['preview_id']}").json()
    assert page["question"] == "Where should we deliver?"
    chat.say("yes")
    assert chat.last()["text"] == (
        "I didn't place the order yet. Please type the address on the card."
    )
    old = chat.last()["preview_id"]
    answer = chat.browser.post(f"/api/previews/{old}/address", json={"address_text": "5 Park Road"})
    assert chat.last()["preview_id"] == answer.json()["confirmation_id"] != old
    assert count_orders(chat) == 0
    chat.say("yes")
    assert count_orders(chat) == 1


def test_the_budget_is_named_beside_the_address_question(server, play):
    chat = open_chat(server, address_text="", budget=300)
    play(FakeAI([add()]))
    chat.say("mysore masala dosa please")
    assert chat.last()["text"] == (
        "The total is ₹343, ₹43 over your ₹300 budget. "
        "Your order is 1 Mysore Masala Dosa from Chaat Hub 1 for ₹343. "
        "Where should we deliver? Please type it in the box below."
    )


# An allergy, and dishes that are refused


def test_an_allergy_that_cannot_be_checked_is_said_before_the_yes(chat, play):
    play(FakeAI([("add_to_cart", {"dish_id": DOSA, "avoid_allergens": ["fish"]})], PREVIEW))
    chat.say("the mysore masala dosa, I'm allergic to fish")
    text = chat.last()["text"]
    assert "fish" in text.lower() and text.endswith(ONE_DOSA)


def test_a_refused_dish_reads_well(server, play):
    chat = open_chat(server, allergies=["peanut"])
    ai = play(FakeAI([("add_to_cart", {"dish_id": "D2701"})], "It lists peanut."))
    chat.say("bhel puri")
    assert "peanut" in chat.last()["steps"][0].lower()
    assert "next_step" in str(ai.requests[-1]) or "alternatives" in str(ai.requests[-1])
    assert chat.browser.get("/api/cart").json()["items"] == []


# When an AI fails or is used up


def test_the_next_ai_goes_on_without_repeating_a_tool_call(chat, play):
    busy = ModelHTTPError(429, "fake", "too many requests per minute")
    play(FakeAI(ADD, busy), FakeAI(PREVIEW))
    chat.say("mysore masala dosa please")
    assert chat.browser.get("/api/cart").json()["item_count"] == 1
    assert chat.last()["preview_id"]


def test_a_busy_minute_goes_straight_to_the_next_ai(chat, play):
    """In the middle too. An AI that failed is not asked again for the same message."""
    busy = ModelHTTPError(429, "fake", "too many requests per minute")
    first, second = FakeAI(busy), FakeAI([add(complete=False)], busy)
    third = FakeAI([("view_cart", {})], [add(VADA)])
    play(first, second, third)
    chat.say("a mysore masala dosa and a medu vada please")
    assert [len(ai.requests) for ai in (first, second, third)] == [1, 2, 2]
    assert items_of(chat.last()["preview_id"], chat) == {DOSA: 1, VADA: 1}


@pytest.fixture
def short_wait(monkeypatch):
    monkeypatch.setitem(agent.SETTINGS, "first_event_timeout", 0.3)


def test_an_ai_that_does_not_start_is_replaced(chat, play, short_wait, caplog):
    """Each AI gets the full wait. The cart change of before is not repeated."""
    play(FakeAI([add(complete=False, mode="add")]))
    chat.say("one mysore masala dosa")
    slow = FakeAI("Too late.", wait_first=5), FakeAI("Too late.", wait_first=5)
    play(*slow, FakeAI([add(mode="add")]))
    chat.say("one more")
    assert [len(ai.requests) for ai in slow] == [1, 1]
    assert caplog.text.count("AI call failed") == 2 and "ModelRequestTimeout" in caplog.text
    assert items_of(chat.last()["preview_id"], chat) == {DOSA: 2}


def test_a_switch_after_a_cart_change_does_not_repeat_it(chat, play, short_wait):
    class StopsAfterOne(FakeAI):
        async def answer(self, messages, info):
            self.wait_first = 5 if self.requests else 0
            async for part in super().answer(messages, info):
                yield part

    first = StopsAfterOne([add(complete=False, mode="add")], "Too late.")
    play(first, FakeAI(PREVIEW))
    chat.say("one mysore masala dosa")
    assert len(first.requests) == 2
    assert items_of(chat.last()["preview_id"], chat) == {DOSA: 1}


def test_an_answer_that_started_is_never_cut_off(chat, play, short_wait):
    second = FakeAI("Not needed.")
    play(FakeAI("One two three four.", wait_between=0.4), second)
    chat.say("hello")
    assert chat.last()["text"] == "One two three four."
    assert second.requests == []


def test_the_wait_is_ten_seconds():
    assert agent.SETTINGS["first_event_timeout"] == 10


def test_all_ais_are_busy(chat, play):
    busy = ModelHTTPError(503, "fake", "secret details")
    ais = FakeAI(busy), FakeAI(busy)
    play(*ais)
    assert "secret details" not in chat.say("hello")
    assert "very busy" in chat.last()["text"]
    assert chat.page()["ai_available"] is False  # for a minute, the page shows the search form
    chat.say("hello?")
    assert "very busy" in chat.last()["text"]
    assert [len(ai.requests) for ai in ais] == [1, 1]  # both rest, so no call was wasted


def test_one_busy_ai_is_not_a_reason_for_the_search_form(chat, play):
    play(FakeAI(ModelHTTPError(503, "fake", "overloaded")), FakeAI("Hello."))
    chat.say("hello")
    assert chat.last()["text"] == "Hello."
    assert chat.page()["ai_available"] is True


def test_no_ai_key_is_set(chat, play, monkeypatch, caplog):
    ai = play(FakeAI("Hello."))
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    chat.say("hello")
    assert chat.last()["text"] == (
        "Genie is not available right now. You can still search, build your cart and order below."
    )
    assert chat.page()["ai_available"] is False
    assert ai.requests == []
    line = next(one for one in caplog.records if one.name == "twiggy.genie")
    assert line.levelname == "ERROR"
    assert "GEMINI_API_KEY" in line.getMessage() and "GROQ_API_KEY" in line.getMessage()


def test_an_ai_that_breaks_off_in_the_middle(chat, play):
    class BreaksOff(FakeAI):
        async def answer(self, messages, info):
            yield "Here are some "
            raise ModelHTTPError(503, "fake", "secret details")

    play(BreaksOff())
    assert "secret details" not in chat.say("something spicy")
    assert "very busy" in chat.last()["text"]


def test_all_ais_are_used_up(chat, play):
    play(FakeAI("Hello."), daily_limit=1)  # 90% of 1 is 0 calls
    chat.say("hello")
    assert chat.last()["text"].startswith("Genie has used up today's free AI quota")
    assert chat.page()["ai_available"] is False


def test_a_yes_still_works_without_an_ai(chat, play):
    with_preview(chat, play)
    play(FakeAI(), daily_limit=1)
    chat.say("yes")
    assert count_orders(chat) == 1


def test_an_ai_that_never_stops(chat, play):
    ai = play(FakeAI(*[[("view_cart", {})]] * 30))
    chat.say("hello")
    assert len(ai.requests) <= 9
    assert len(chat.last()["steps"]) == 8
    assert chat.last()["text"].startswith("Sorry, I couldn't finish that.")


def test_an_ai_that_asks_for_many_wrong_tools_at_once(chat, play):
    many = [("add_to_cart", {"dish_id": "nothing"})] * 20
    play(FakeAI(many, many, many))
    chat.say("hello")
    assert len(chat.last()["steps"]) <= 8


def test_the_browser_goes_away_in_the_middle_of_an_answer(chat, play, server):
    """What Genie did and said until then is saved, and its token ends."""
    play(FakeAI(ADD, "One two three four."))

    async def read_a_little():
        turn = await to_thread.run_sync(
            start_turn, user_id_of(chat.browser), uuid.UUID(chat.id), "add a mysore masala dosa"
        )
        answer = stream_reply(turn)
        async for line in answer:
            if "text-delta" in line:
                break
        await answer.aclose()

    server.portal.call(read_a_little)
    assert chat.last()["steps"] == ["Changed your cart: 1 item, ₹343"]
    assert chat.last()["text"].startswith("One")
    with transaction() as db:
        query = select(ApiToken).filter_by(user_id=user_id_of(chat.browser), kind="genie")
        assert db.scalars(query).all() == []


# The door


def test_only_logged_in_people_with_a_profile(server):
    assert new_browser().get("/api/chat").status_code == 401
    browser = new_browser()
    sign_up(browser)
    assert browser.get("/api/chat").json()["code"] == "PROFILE_NOT_SET_UP"


def test_another_website_cannot_write_in_the_chat(chat):
    body = {"conversation_id": chat.id, "text": "hi"}
    answer = chat.browser.post("/api/chat", json=body, headers={"Origin": "https://evil.example"})
    assert answer.json()["code"] == "WRONG_ORIGIN"


@pytest.mark.parametrize("text", ["", "   ", "\x00", "a" * 4001])
def test_a_message_that_cannot_be_used(chat, text):
    assert chat.send(text).status_code == 422
    assert chat.messages() == []


def test_strange_letters_are_no_problem(chat, play):
    play(FakeAI("Namaste."))
    chat.say("मुझे कुछ तीखा चाहिए 🌶️\x00")
    assert chat.messages()[0]["text"] == "मुझे कुछ तीखा चाहिए 🌶️"
