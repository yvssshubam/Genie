"""The chat with Genie. Only the AI is a fake: the page, /mcp, the cart and the orders are real."""

import json
import uuid

import pytest
from anyio import to_thread
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import func, select

from app.db.models import ApiToken, Approval, Dish, Order
from app.db.session import transaction
from app.genie import agent
from app.genie.stream import stream_reply
from app.genie.turn import start_turn
from app.services.chat import open_chat as open_saved_chat
from tests.helpers import Assistant, Chat, FakeAI, changed, new_browser, set_up, sign_up, user_id_of

DOSA = "D0001"  # 343 rupees, in R001, Bengaluru
ADD = [("add_to_cart", {"dish_id": DOSA})]
PREVIEW = [("preview_order", {})]


@pytest.fixture
def play(monkeypatch):
    """play(ai) puts fake AIs in the place of the real ones, in their order."""
    monkeypatch.setenv("GEMINI_API_KEY", "not a real key")

    def start(*ais: FakeAI, daily_limit=1000) -> FakeAI:
        names = {f"fake-{uuid.uuid4().hex}": ai for ai in ais}
        order = ",".join(f"google:{name}={daily_limit}" for name in names)
        monkeypatch.setenv("AI_PROVIDER_ORDER", order)

        def make_model(choice):
            return FunctionModel(stream_function=names[choice.model].answer)

        monkeypatch.setattr(agent, "make_model", make_model)
        return ais[0]

    return start


def open_chat(server, **profile) -> Chat:
    browser = new_browser()
    sign_up(browser)
    assert set_up(browser, **profile).status_code == 201
    return Chat(server, browser)


@pytest.fixture
def chat(server):
    return open_chat(server)


def with_preview(chat, play, quantity=1) -> FakeAI:
    """The chat after a preview: the person sees the card and our question."""
    ai = play(FakeAI([("add_to_cart", {"dish_id": DOSA, "quantity": quantity})], PREVIEW))
    chat.say("masala dosa please")
    assert chat.last()["preview_id"]
    return ai


def count_orders(chat) -> int:
    with transaction() as db:
        query = select(func.count()).select_from(Order).filter_by(user_id=user_id_of(chat.browser))
        return db.scalar(query)


# A normal order


def test_a_dish_a_preview_a_yes_and_an_order(chat, play):
    ai = play(FakeAI([("search_restaurants", {"query": "dosa"})], ADD, PREVIEW))
    stream = chat.say("a dosa please")
    message = chat.last()
    assert message["text"] == "Here is your order. Shall I place it for ₹343?"
    assert message["steps"][0].startswith("Searched the menus: found ")
    assert message["steps"][1:] == ["Changed your cart: 1 item, ₹343", "Checked your order: ₹343"]
    assert "Shall I place it for ₹343?" in stream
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


# Nothing but a clear yes to the preview on the screen


@pytest.mark.parametrize(
    "text", ["yes but make it two", "yes?", "no", "ok wait", "place it later", "I said yes before"]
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
    assert "lassi" not in chat.say("masala dosa please")


def test_a_changed_cart_after_the_preview(chat, play):
    with_preview(chat, play)
    chat.browser.post("/api/cart/clear")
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
    chat.say("yes")
    assert count_orders(chat) == 0
    again = chat.last()
    assert again["text"] == (
        "This order is above your budget of ₹300. Shall I place it for exactly ₹343?"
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
        "This order is above ₹2,000. Shall I place it for exactly ₹2058?"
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
    chat.say("I want a dosa")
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
    assert [reason["code"] for reason in preview["approval"]["reasons"]] == ["OVER_BUDGET"]


def test_the_usual_budget_is_kept_and_asked_about_once(server, play):
    chat = open_chat(server, budget=200)
    spicy = [("search_restaurants", {"spice_min": 4})]
    play(FakeAI(spicy, "Here are three.", spicy, "Three more.", "Fine.", spicy, "And more."))
    chat.say("something spicy")
    assert chat.last()["text"] == (
        "Here are three.\n\nI kept to your usual budget of ₹200. "
        "Keep it, or do you want another limit for this chat?"
    )
    with transaction() as db:
        state = open_saved_chat(db, user_id_of(chat.browser)).state
    assert state["results"] and all(dish["price"] <= 200 for dish in state["results"])
    chat.say("others please")
    assert chat.last()["text"] == "Three more."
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
    chat.say("add a dosa")
    preview_id = chat.browser.post("/api/previews").json()["confirmation_id"]
    assert chat.browser.post(f"/api/previews/{preview_id}/approve").status_code == 200
    assert chat.orders() == []


def test_where_is_my_order(chat, play):
    with_preview(chat, play)
    chat.say("yes")
    order_id = chat.last()["order_id"]
    ai = play(FakeAI([("track_order", {"order_id": order_id})], "It is on its way to the kitchen."))
    chat.say("where is my order?")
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
    stream = chat.say("a dosa please")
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
    chat.say("where is it? And one more dosa")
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


def test_the_address_is_asked_on_the_card(server, play):
    chat = open_chat(server, address_text="")
    play(FakeAI(ADD, PREVIEW))
    chat.say("masala dosa please")
    assert chat.last()["text"].endswith("Please answer on the card.")
    chat.say("yes")
    assert "type it on the card" in chat.last()["text"]
    old = chat.last()["preview_id"]
    answer = chat.browser.post(f"/api/previews/{old}/address", json={"address_text": "5 Park Road"})
    assert chat.last()["preview_id"] == answer.json()["confirmation_id"] != old
    assert count_orders(chat) == 0
    chat.say("yes")
    assert count_orders(chat) == 1


# An allergy, and dishes that are refused


def test_an_allergy_that_cannot_be_checked_is_said_before_the_yes(chat, play):
    play(FakeAI([("add_to_cart", {"dish_id": DOSA, "avoid_allergens": ["fish"]})], PREVIEW))
    chat.say("the dosa, I'm allergic to fish")
    text = chat.last()["text"]
    assert "fish" in text.lower() and text.endswith("Shall I place it for ₹343?")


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
    chat.say("masala dosa please")
    assert chat.browser.get("/api/cart").json()["item_count"] == 1
    assert chat.last()["preview_id"]


def test_all_ais_are_busy(chat, play):
    busy = ModelHTTPError(503, "fake", "secret details")
    play(FakeAI(busy), FakeAI(busy))
    assert "secret details" not in chat.say("hello")
    assert "very busy" in chat.last()["text"]
    assert chat.page()["ai_available"] is True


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
            start_turn, user_id_of(chat.browser), uuid.UUID(chat.id), "add a dosa"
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


@pytest.mark.parametrize("text", ["", "   ", "\x00", "a" * 1001])
def test_a_message_that_cannot_be_used(chat, text):
    assert chat.send(text).status_code == 422
    assert chat.messages() == []


def test_strange_letters_are_no_problem(chat, play):
    play(FakeAI("Namaste."))
    chat.say("मुझे कुछ तीखा चाहिए 🌶️\x00")
    assert chat.messages()[0]["text"] == "मुझे कुछ तीखा चाहिए 🌶️"
