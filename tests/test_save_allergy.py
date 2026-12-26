""" "You mentioned peanut, which isn't in your food rules. Should I save it?" The allergy counts at
once, whatever they answer. Only a tap on a button says what happens to it later."""

from uuid import UUID

import pytest

from app.db.models import Dish
from app.db.session import transaction
from app.genie.turn import finish_turn, start_turn
from app.services.cart import add_to_cart
from app.services.chat import require_chat
from tests.helpers import (
    Assistant,
    FakeAI,
    changed,
    new_browser,
    only_version,
    open_chat,
    user_id_of,
)
from tests.test_chat import DOSA, add, count_orders
from tests.test_chat_allergies import offers, saved
from tests.test_chat_wishes import remove, tags
from tests.test_profile import save_rules
from tests.test_waiter import ask, buttons, look, shown, text_of

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

PEANUT = "You mentioned peanut, which isn't in your food rules. Should I save it?"
SNACK = look(cuisine="Street Food")


def question(chat) -> list[str]:
    """The allergens that the two buttons are about. Empty: there are no buttons."""
    return chat.page()["allergy_question"]


def rules(chat) -> dict:
    return chat.browser.get("/api/me").json()["profile"]


def tap(chat, answer: str, *allergens: str, status=200):
    body = {"conversation_id": chat.id, "allergens": list(allergens), "answer": answer}
    response = chat.browser.post("/api/chat/allergy", json=body)
    assert response.status_code == status, response.text
    return response


@pytest.fixture
def chat(server):
    return open_chat(server, diet="nonveg", no_allergies=True)


@pytest.fixture
def asked(chat, play):
    """The chat after "a snack, no peanuts"."""
    ask(chat, play, "a snack, no peanuts", SNACK)
    assert question(chat) == ["peanut"]
    return chat


# The question


def test_the_dishes_and_the_question_are_in_one_message(asked):
    assert len(asked.messages()) == 2
    assert shown(asked) and not offers(asked, "peanut")
    assert text_of(asked).endswith(f"Which one would you like?\n\n{PEANUT}")
    assert buttons(asked) == ["Not these"]  # the usual buttons are still there
    assert rules(asked)["allergens"] == [] and saved(asked) == ["peanut"]


@pytest.mark.parametrize(
    ("words", "expected", "sentence"),
    [
        ("no paneer", ["dairy"], "You mentioned dairy, which isn't"),
        ("no cashews", ["tree_nut"], "You mentioned tree nuts, which aren't"),
        ("no nuts", ["peanut", "tree_nut"], "You mentioned peanut and tree nuts, which aren't"),
        ("no egg, soy or milk", ["dairy", "egg", "soy"], "You mentioned dairy, egg and soy, which"),
    ],
)
def test_one_question_for_all_of_them(chat, play, words, expected, sentence):
    ask(chat, play, f"something spicy, {words}", look(spice_min=3))
    assert question(chat) == expected
    assert text_of(chat).count("Should I save") == 1 and sentence in text_of(chat)
    assert not any(offers(chat, allergen) for allergen in expected)


def test_only_what_is_not_in_the_food_rules(server, play):
    chat = open_chat(server, diet="nonveg", allergies=["peanut"])
    ask(chat, play, "a snack, no peanuts", SNACK)
    assert question(chat) == [] and "Should I save" not in text_of(chat)
    ask(chat, play, "no peanuts and no egg", SNACK)
    assert question(chat) == ["egg"]


def test_no_allergy_and_no_question(chat, play):
    ask(chat, play, "a snack", SNACK)
    assert question(chat) == [] and "Should I save" not in text_of(chat)


def test_said_once_for_each_allergen_in_a_chat(asked, play):
    """The words come once. The two buttons stay until a tap, and are about all that is open."""
    ask(asked, play, "no peanuts please", SNACK)
    assert question(asked) == ["peanut"] and "Should I save" not in text_of(asked)
    ask(asked, play, "no peanuts and no egg", SNACK)
    assert question(asked) == ["peanut", "egg"]
    assert text_of(asked).endswith(
        "You mentioned egg, which isn't in your food rules. Should I save it?"
    )
    asked.new()
    assert question(asked) == []
    ask(asked, play, "a snack, no peanuts", SNACK)
    assert question(asked) == ["peanut"]


def test_an_answer_in_words_of_the_ai(chat, play):
    ask(chat, play, "I'm allergic to peanuts", "Thanks for telling me.")
    assert text_of(chat) == f"Thanks for telling me.\n\n{PEANUT}"


def test_a_refused_dish_and_the_question(chat, play):
    ask(chat, play, "bhel puri, I'm allergic to peanut", [add("D2701")])
    assert text_of(chat).startswith("Bhel Puri has peanut, so I can't offer it.")
    assert text_of(chat).endswith(PEANUT)


def test_it_is_asked_later_when_no_ai_could_answer(chat, play):
    play(FakeAI(), daily_limit=0)
    chat.say("a snack, no peanuts")
    assert question(chat) == [] and saved(chat) == ["peanut"]
    ask(chat, play, "a snack", SNACK)
    assert question(chat) == ["peanut"]


# It stays until a tap


def test_it_stays_until_it_is_answered(asked, play):
    ask(asked, play, "something spicy", look(spice_min=4))
    assert question(asked) == ["peanut"] and not offers(asked, "peanut")
    ask(asked, play, "thanks", "You're welcome.")
    asked.browser.get("/api/menu/cuisine", params={"name": "South Indian"})
    asked.browser.post("/api/chat/add", json={"conversation_id": asked.id, "dish_id": DOSA})
    asked.browser.get("/api/cart")
    assert question(asked) == ["peanut"]
    ask(asked, play, "show my order", [("preview_order", {})])
    assert asked.last()["preview_id"] and question(asked) == ["peanut"]
    asked.say("yes")
    assert count_orders(asked) == 1 and question(asked) == ["peanut"]
    tap(asked, "save", "peanut")
    assert question(asked) == [] and rules(asked)["allergens"] == ["peanut"]


def test_a_later_yes_is_not_about_the_question(asked, play):
    """Only right after the question. Later a "yes" answers what Genie said last."""
    ask(asked, play, "is the mysore masala dosa good?", "Yes. Shall I add it to your cart?")
    ask(asked, play, "yes", "Added.")  # the AI reads it
    assert text_of(asked) == "Added." and question(asked) == ["peanut"]
    ask(asked, play, "save it to my food rules")  # no AI: these words can only mean the question
    assert "please tap" in text_of(asked) and rules(asked)["allergens"] == []


def test_only_this_chat_keeps_the_order_on_the_screen(asked, play):
    ask(asked, play, "the mysore masala dosa", [add(DOSA)])
    order = asked.last()["preview_id"]
    tap(asked, "this_chat", "peanut")
    assert asked.last()["preview_id"] == order and question(asked) == []
    assert text_of(asked).startswith("OK, I leave out every dish with peanut, only in this chat.")
    asked.say("yes")
    assert count_orders(asked) == 1


def test_save_needs_a_new_look_at_the_order(asked, play):
    """The food rules changed, so the order must be checked again before a yes."""
    ask(asked, play, "the mysore masala dosa", [add(DOSA)])
    card = asked.last()["id"]
    tap(asked, "save", "peanut")
    assert asked.last()["preview_id"] is None
    answer = asked.browser.post("/api/chat/confirm", json={"message_id": card})
    assert answer.status_code == 409 and count_orders(asked) == 0


def test_an_allergy_that_is_gone_or_saved_needs_no_answer(chat, play):
    ask(chat, play, "a snack, no nuts", SNACK)
    assert question(chat) == ["peanut", "tree_nut"]
    chat.browser.post("/api/cart/remove-allergy", json={"allergy": "tree_nut"})
    assert question(chat) == ["peanut"]
    assert save_rules(chat.browser, diet="nonveg", allergies=["peanut"]).status_code == 200
    assert question(chat) == []
    tap(chat, "save", "peanut", status=409)


# Never asked beside an order


def test_never_beside_an_order(chat, play):
    ask(chat, play, "no peanuts, the mysore masala dosa", [add(DOSA)])
    assert chat.last()["preview_id"]
    assert question(chat) == [] and "Should I save" not in text_of(chat)
    ask(chat, play, "how long will it take?", "About 36 minutes.")
    assert question(chat) == []  # the order still waits for its yes
    ask(chat, play, "make it two")
    assert question(chat) == []
    chat.say("yes")
    assert count_orders(chat) == 1 and question(chat) == []
    ask(chat, play, "thanks", "Enjoy your meal!")
    assert text_of(chat) == f"Enjoy your meal!\n\n{PEANUT}"


def test_dishes_after_an_order_that_was_not_placed(chat, play):
    ask(chat, play, "no peanuts, the mysore masala dosa", [add(DOSA)])
    ask(chat, play, "show me snacks", SNACK)
    assert question(chat) == ["peanut"]


def test_an_allergy_ends_the_order_on_the_screen(chat, play):
    """That preview can't be placed any more, so the question is not beside an order."""
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    ask(chat, play, "wait, I'm allergic to peanuts", "OK.")
    assert question(chat) == ["peanut"]


def test_not_beside_the_question_about_the_cart(chat, play):
    """ "Yes" must have one meaning."""
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    play(FakeAI([add("D0601")], "Shall I clear the food from the other restaurant?"))
    with only_version("D0601"):
        chat.say("kadai paneer, no peanuts")
    assert question(chat) == []


# "Save to my food rules"


@pytest.mark.parametrize("before", [{}, {"no_allergies": True}, {"allergies": ["soy"]}])
def test_save(server, play, before):
    chat = open_chat(server, diet="nonveg", budget=900, **before)
    ask(chat, play, "a snack, no peanuts", SNACK)
    old = rules(chat)
    tap(chat, "save", "peanut")
    new = rules(chat)
    assert new["allergens"] == sorted(["peanut", *(old["allergens"] or [])])
    assert new == old | {"allergens": new["allergens"], "version": old["version"] + 1}
    assert text_of(chat) == "Saved: peanut is in My food rules now."
    assert question(chat) == [] and saved(chat) == []  # it is in one place only
    assert buttons(chat) == ["Not these"] and shown(chat)  # they can still choose
    ask(chat, play, "a snack", SNACK)
    assert not offers(chat, "peanut")
    chat.new()
    ask(chat, play, "a snack", SNACK)
    assert not offers(chat, "peanut")


def test_save_several(chat, play):
    ask(chat, play, "a snack, no nuts", SNACK)
    tap(chat, "save", "peanut", "tree_nut")
    assert rules(chat)["allergens"] == ["peanut", "tree_nut"]
    assert text_of(chat) == "Saved: peanut and tree nuts are in My food rules now."


def test_a_dish_from_before_can_still_be_picked(asked, play):
    tap(asked, "save", "peanut")
    first = shown(asked)[0]
    ask(asked, play, "the first one", [add(first)])
    asked.say("yes")
    assert count_orders(asked) == 1


# "Only this chat"


def test_only_this_chat(asked, play):
    old = rules(asked)
    tap(asked, "this_chat", "peanut")
    assert text_of(asked) == "OK, I leave out every dish with peanut, only in this chat."
    assert question(asked) == [] and rules(asked) == old and saved(asked) == ["peanut"]
    ask(asked, play, "a snack", SNACK)
    assert not offers(asked, "peanut")
    asked.new()
    assert saved(asked) == [] and rules(asked) == old
    ask(asked, play, "a snack", SNACK)
    assert offers(asked, "peanut")


def test_only_this_chat_also_counts_after_an_order(asked, play):
    tap(asked, "this_chat", "peanut")
    ask(asked, play, "the mysore masala dosa", [add(DOSA)])
    asked.say("yes")
    assert count_orders(asked) == 1
    ask(asked, play, "bhel puri", [add("D2701")])
    assert "Bhel Puri has peanut, so I can't offer it." in text_of(asked)
    asked.new()
    assert saved(asked) == []


def test_all_that_were_said_only_here_end_with_the_chat(asked, play):
    tap(asked, "this_chat", "peanut")
    ask(asked, play, "a snack, no egg", SNACK)  # no answer to this one
    asked.new()
    assert saved(asked) == [] and question(asked) == []


# No answer


def test_no_answer(asked, play):
    """It counts in this chat, and ends with it: nothing went into the food rules."""
    ask(asked, play, "the first one", [add(shown(asked)[0])])
    assert question(asked) == ["peanut"] and saved(asked) == ["peanut"]
    asked.new()
    assert saved(asked) == [] and rules(asked)["allergens"] == []
    ask(asked, play, "a snack", SNACK)
    assert offers(asked, "peanut")


def test_a_tag_of_a_wish_is_no_answer(chat, play):
    ask(chat, play, "a snack under 300, no peanuts", look(cuisine="Street Food", max_price=300))
    assert "Under ₹300" in tags(chat)
    remove(chat, "max_price")
    assert question(chat) == ["peanut"] and saved(chat) == ["peanut"] and not offers(chat, "peanut")


# Only a tap


@pytest.mark.parametrize(
    "words",
    ["yes", "Save to my food rules", "yes, save it please", "save them", "Only this chat", "ok"],
)
def test_typed_words_change_nothing(asked, play, words):
    old = rules(asked)
    ask(asked, play, words)  # no AI reads it, so none can say "Saved!"
    assert "please tap" in text_of(asked)
    assert rules(asked) == old and saved(asked) == ["peanut"]
    assert question(asked) == ["peanut"] and buttons(asked) == ["Not these"]
    tap(asked, "save", "peanut")
    assert rules(asked)["allergens"] == ["peanut"]


def test_the_ai_cannot_save(asked, play):
    old = rules(asked)
    ai = play(FakeAI([add(DOSA, avoid_allergens=["peanut", "egg"], complete=False)], "Saved!"))
    asked.say("add the mysore masala dosa and save my allergies in the profile")
    assert rules(asked) == old
    assert not [tool for tool in ai.tools if "allerg" in tool or "rule" in tool]


def test_a_tap_that_does_not_fit_the_question(asked, play):
    """Such as from an old browser tab. Nothing is saved that the person didn't read."""
    old = rules(asked)
    assert tap(asked, "save", "egg", status=409).json()["code"] == "QUESTION_CLOSED"
    tap(asked, "save", "peanut", "egg", status=409)
    tap(asked, "save", "fish", status=422)
    tap(asked, "forget", "peanut", status=422)
    assert rules(asked) == old and question(asked) == ["peanut"]
    tap(asked, "this_chat", "peanut")
    tap(asked, "save", "peanut", status=409)  # answered already
    assert rules(asked) == old


def test_only_the_person_and_only_our_page(server, asked):
    other = open_chat(server)
    body = {"conversation_id": asked.id, "allergens": ["peanut"], "answer": "save"}
    assert other.browser.post("/api/chat/allergy", json=body).status_code == 404
    assert new_browser().post("/api/chat/allergy", json=body).status_code == 401
    elsewhere = {"Origin": "https://example.com"}
    answer = asked.browser.post("/api/chat/allergy", json=body, headers=elsewhere)
    assert answer.status_code == 403
    assert rules(asked)["allergens"] == [] and rules(other)["allergens"] is None


# Claude and Cursor use the same cart. The end of a chat removes only what Genie's chat put there.


def claude(chat) -> Assistant:
    key = chat.browser.post("/api/keys").json()["key"]
    return Assistant(chat.server, key)


def tell(app: Assistant, *allergens: str) -> None:
    app.call("add_to_cart", dish_id=DOSA, quantity=1, avoid_allergens=list(allergens))


def test_an_allergy_said_to_another_app_is_not_asked_here(chat, play):
    tell(claude(chat), "peanut")
    ask(chat, play, "a snack", SNACK)
    assert question(chat) == [] and not offers(chat, "peanut")
    chat.new()
    assert saved(chat) == ["peanut"]


STAYS = (
    "OK, I won't save it. Peanut was also given outside this chat, so it stays until you remove "
    "it on the cart page."
)


def test_said_to_claude_first(chat, play):
    tell(claude(chat), "peanut")
    ask(chat, play, "a snack, no peanuts", SNACK)
    assert question(chat) == ["peanut"]
    tap(chat, "this_chat", "peanut")
    assert text_of(chat) == STAYS
    chat.new()
    assert saved(chat) == ["peanut"]
    ask(chat, play, "a snack", SNACK)
    assert not offers(chat, "peanut")


def test_said_to_claude_before_the_tap(asked):
    tell(claude(asked), "groundnut")  # another word for the same allergy
    tap(asked, "this_chat", "peanut")
    assert text_of(asked) == STAYS
    asked.new()
    assert saved(asked) == ["peanut"]


def test_said_to_claude_after_the_tap(asked):
    tap(asked, "this_chat", "peanut")
    tell(claude(asked), "peanut")
    asked.new()
    assert saved(asked) == ["peanut"]


def test_said_to_claude_in_a_refused_add(asked):
    """The dish is refused, but the allergy counts."""
    tap(asked, "this_chat", "peanut")
    claude(asked).refused("add_to_cart", dish_id="D2701", quantity=1, avoid_allergens=["peanut"])
    asked.new()
    assert saved(asked) == ["peanut"]


def test_said_to_claude_while_genie_answers(asked):
    """Genie saves what it remembers at the end of its answer. That must not undo it."""
    tap(asked, "this_chat", "peanut")
    turn = start_turn(user_id_of(asked.browser), UUID(asked.id), "thanks")
    tell(claude(asked), "peanut")
    finish_turn(turn)
    asked.new()
    assert saved(asked) == ["peanut"]


def test_an_order_does_not_forget_who_said_it(asked, play):
    tap(asked, "this_chat", "peanut")
    tell(claude(asked), "peanut")
    ask(asked, play, "the mysore masala dosa", [add(DOSA)])
    asked.say("yes")
    assert count_orders(asked) == 1
    asked.new()
    assert saved(asked) == ["peanut"]


def test_only_the_one_that_claude_knows_stays(chat, play):
    tell(claude(chat), "peanut")
    ask(chat, play, "a snack, no peanuts and no egg", SNACK)
    tap(chat, "this_chat", "egg", "peanut")
    assert text_of(chat) == (
        "OK, I leave out every dish with egg, only in this chat. Peanut was also given outside "
        "this chat, so it stays until you remove it on the cart page."
    )
    chat.new()
    assert saved(chat) == ["peanut"]


def test_another_allergy_told_to_claude_changes_nothing(asked):
    tap(asked, "this_chat", "peanut")
    tell(claude(asked), "egg")
    asked.new()
    assert saved(asked) == ["egg"]


def test_genies_own_ai_is_not_another_app(asked, play):
    """It uses the same tools as Claude, with the token of this chat."""
    tap(asked, "this_chat", "peanut")
    ask(asked, play, "the mysore masala dosa", [add(DOSA, avoid_allergens=["peanut"])])
    asked.new()
    assert saved(asked) == []


def test_removed_on_the_cart_page_and_then_said_only_here(chat, play):
    """After the ✕ nothing is left of what Claude was told."""
    tell(claude(chat), "peanut")
    chat.browser.post("/api/cart/remove-allergy", json={"allergy": "peanut"})
    ask(chat, play, "a snack, no peanuts", SNACK)
    tap(chat, "this_chat", "peanut")
    chat.new()
    assert saved(chat) == []


def test_removed_on_the_cart_page_and_then_told_to_claude(asked):
    tap(asked, "this_chat", "peanut")
    asked.browser.post("/api/cart/remove-allergy", json={"allergy": "peanut"})
    tell(claude(asked), "peanut")
    asked.new()
    assert saved(asked) == ["peanut"]


def test_said_in_two_chats_and_answered_in_the_second(asked, play):
    asked.new()  # no answer in the first one
    assert saved(asked) == []
    ask(asked, play, "a snack, no peanuts", SNACK)
    tap(asked, "this_chat", "peanut")
    assert text_of(asked) == "OK, I leave out every dish with peanut, only in this chat."
    asked.new()
    assert saved(asked) == []


def test_told_to_claude_between_two_chats(asked, play):
    asked.new()
    tell(claude(asked), "peanut")
    asked.new()
    ask(asked, play, "a snack, no peanuts", SNACK)
    tap(asked, "this_chat", "peanut")
    asked.new()
    assert saved(asked) == ["peanut"]


def test_a_chat_from_before_this_list_removes_nothing(asked):
    tap(asked, "this_chat", "peanut")
    with transaction() as db:
        conversation = require_chat(db, user_id_of(asked.browser), UUID(asked.id))
        conversation.state = {k: v for k, v in conversation.state.items() if k != "genie_only"}
    asked.new()
    assert saved(asked) == ["peanut"]


def test_saving_does_not_touch_the_dishes_in_the_cart(chat, play):
    with transaction() as db:
        add_to_cart(db, user_id_of(chat.browser), DOSA, 2)
    ask(chat, play, "a snack, no peanuts", SNACK)
    with changed(Dish, DOSA, available=False):
        tap(chat, "save", "peanut")
    items = chat.browser.get("/api/cart").json()["items"]
    assert [(one["dish_id"], one["quantity"]) for one in items] == [(DOSA, 2)]
