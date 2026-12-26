"""The saved budget and the budget of one chat: who changes which, and an order that is open while
one of them changes."""

import pytest

from app.genie.find import Find
from app.genie.waiter import tool_inputs
from tests.helpers import ONE_DOSA, FakeAI, open_chat
from tests.test_chat import count_orders, with_preview

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")


def save_rules(chat, budget, **changes):
    """The Save button of the page with the food rules."""
    body = {"name": "Asha", "diet": "veg", "allergies": [], "budget": budget} | changes
    answer = chat.browser.put("/api/profile/food-rules", json=body)
    assert answer.status_code == 200, answer.text


def set_for_chat(chat, amount):
    """The Set button, and "Usual" with None."""
    body = {"conversation_id": chat.id, "amount": amount}
    answer = chat.browser.post("/api/chat/budget", json=body)
    assert answer.status_code == 200, answer.text


def budgets(chat) -> tuple:
    """What the chat uses, if it is only for this chat, and what is saved."""
    page = chat.page()
    saved = chat.browser.get("/api/me").json()["profile"]["budget"]
    return page["budget"], page["is_chat_budget"], saved


@pytest.mark.parametrize("new", [800, None])
def test_a_new_saved_budget_is_the_budget_of_the_chat_too(server, new):
    chat = open_chat(server, budget=300)
    set_for_chat(chat, 500)
    save_rules(chat, new)
    assert budgets(chat) == (new, False, new)


def test_saving_other_things_leaves_the_budget_of_the_chat_alone(server):
    chat = open_chat(server, budget=300)
    set_for_chat(chat, 500)
    save_rules(chat, 300, diet="jain", allergies=["peanut"], name="Asha R")
    assert budgets(chat) == (500, True, 300)


def test_the_budget_of_a_chat_ends_with_it_and_usual_goes_back(server, play):
    chat = open_chat(server, budget=300)
    set_for_chat(chat, 500)
    assert budgets(chat) == (500, True, 300)
    set_for_chat(chat, None)
    assert budgets(chat) == (300, False, 300)
    play(FakeAI("Noted."))
    chat.say("my budget is 450")
    assert budgets(chat) == (450, True, 300)
    chat.new()
    assert budgets(chat) == (300, False, 300)


def test_genie_searches_with_the_new_budget(server, play):
    chat = open_chat(server, budget=100)
    save_rules(chat, 250)
    play(FakeAI([("search_restaurants", {"spice_min": 4})], "Here."))
    chat.say("something spicy")
    prices = [dish["price"] for dish in chat.page()["offered"]]
    assert prices and max(prices) <= 250 and max(prices) > 100


def test_a_price_limit_that_was_the_old_budget_goes_with_it(server, play):
    """ "Spicy, under 100" had set both: the wish and the budget of the chat."""
    chat = open_chat(server, budget=None)
    play(FakeAI([("search_restaurants", {"spice_min": 4, "max_price": 200})], "Here."))
    chat.say("something spicy under 200")
    assert "Under ₹200" in [wish["label"] for wish in chat.page()["wishes"]]
    save_rules(chat, 400)
    assert budgets(chat) == (400, False, 400)
    assert [wish["label"] for wish in chat.page()["wishes"]] == ["Spicy"]


def test_an_answer_that_is_still_being_written_does_not_bring_the_old_budget_back(server, play):
    chat = open_chat(server, budget=300)
    set_for_chat(chat, 500)

    class SlowAI(FakeAI):
        """The person saves a new budget while Genie writes."""

        async def answer(self, messages, info):
            save_rules(chat, 800)
            async for part in super().answer(messages, info):
                yield part

    play(SlowAI("Hello."))
    chat.say("hello")
    assert budgets(chat) == (800, False, 800)


# An order that is open meanwhile


@pytest.mark.parametrize("new", [200, 1000, None])
def test_a_new_saved_budget_makes_an_open_order_be_checked_again(server, play, new):
    chat = open_chat(server, budget=500)
    with_preview(chat, play)
    old = chat.last()["preview_id"]
    save_rules(chat, new)
    refused = chat.browser.post(f"/api/previews/{old}/approve")
    assert (refused.status_code, refused.json()["code"]) == (409, "PREVIEW_STALE")
    chat.say("yes")
    assert count_orders(chat) == 0
    # The order page makes a new one, and that one knows the new budget.
    now = chat.browser.post("/api/previews").json()
    codes = [reason["code"] for reason in now["approval"]["reasons"]]
    assert codes == (["OVER_BUDGET"] if new == 200 else [])


def test_a_smaller_budget_for_the_chat_needs_a_second_yes(server, play):
    chat = open_chat(server, budget=500)
    with_preview(chat, play)
    set_for_chat(chat, 200)
    assert chat.last()["text"] == (
        "Your budget for this chat is ₹200 now. "
        "Here is your order: 1 Mysore Masala Dosa from Chaat Hub 1. "
        "The total is ₹343, ₹143 over your ₹200 budget. Is that okay?"
    )
    chat.say("yes")
    assert count_orders(chat) == 0 and chat.last()["asks_again"]
    chat.say("yes")
    assert count_orders(chat) == 1


def test_a_second_question_about_an_old_budget_is_asked_again(server, play):
    chat = open_chat(server, budget=300)
    with_preview(chat, play)
    chat.say("yes")
    old = chat.last()
    assert old["asks_again"]
    set_for_chat(chat, 200)
    chat.confirm(old["id"])  # a page that was open before the change
    assert count_orders(chat) == 0
    assert "₹143 over your ₹200 budget." in chat.last()["text"] and chat.last()["asks_again"]
    chat.confirm(chat.last()["id"])
    assert count_orders(chat) == 1


def test_a_bigger_budget_for_the_chat_needs_one_yes(server, play):
    chat = open_chat(server, budget=300)
    with_preview(chat, play)
    set_for_chat(chat, 600)
    assert chat.last()["text"] == (f"Your budget for this chat is ₹600 now. {ONE_DOSA}")
    chat.say("yes")
    assert count_orders(chat) == 1


def test_the_same_budget_again_says_nothing(server, play):
    chat = open_chat(server, budget=500)
    with_preview(chat, play)
    before = chat.messages()
    set_for_chat(chat, 500)
    assert chat.messages() == before


def test_a_rough_wish_uses_the_budget_it_is_given():
    assert tool_inputs(None, None, Find({"spice_min": 4}), 250)[0]["max_price"] == 250
