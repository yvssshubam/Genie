"""What Claude and Cursor are told to pass on: the budget, the approval page and the place."""

import json

import pytest

from app.mcp.server import INSTRUCTIONS
from app.policy.approval import above_saved_budget
from app.policy.in_hinglish import SENTENCES
from tests.helpers import (
    ONE_DOSA,
    Assistant,
    FakeAI,
    eval_token,
    new_browser,
    open_chat,
    set_up,
    sign_up,
)

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

DOSA = "D0001"  # 343 rupees, in R001, Bengaluru
ONE = {"dish_id": DOSA, "quantity": 1}
EVERY_ORDER = (
    "Every order from an assistant is approved on the Twiggy website. Approving places the order."
)


def connect(server, **profile):
    """A person's browser, and the assistant that has their personal key."""
    browser = new_browser()
    sign_up(browser)
    set_up(browser, **profile)
    return browser, Assistant(server, browser.post("/api/keys").json()["key"])


def prices(answer) -> list[int]:
    return [pick["price"] for pick in answer["picks"]]


# Search


def test_search_says_when_all_dishes_are_above_the_saved_budget(server):
    _, with_budget = connect(server, budget=50)
    _, without = connect(server)
    answer = with_budget.call("search_restaurants")
    assert len(answer["picks"]) == 3 and min(prices(answer)) > 50
    note = "All 3 dishes are above the saved budget of ₹50. Tell the customer."
    assert answer.pop("budget_note") == note
    assert answer == without.call("search_restaurants")  # nothing is hidden, and no note there


def test_search_counts_only_the_dishes_above_the_budget(server):
    _, without = connect(server)
    low, _, high = sorted(prices(without.call("search_restaurants")))
    assert low < high
    _, person = connect(server, budget=high - 1)
    answer = person.call("search_restaurants")
    above = sum(price > high - 1 for price in prices(answer))
    assert 0 < above < 3
    start = f"{above} of the 3 dishes {'is' if above == 1 else 'are'} above the saved budget"
    assert answer["budget_note"].startswith(start)


def test_search_a_dish_at_exactly_the_budget_is_not_above_it(server):
    _, exact = connect(server, budget=343)
    wishes = {"query": "Mysore Masala Dosa", "restaurant_name": "Chaat Hub 1", "max_price": 343}
    answer = exact.call("search_restaurants", **wishes)
    assert prices(answer) and max(prices(answer)) <= 343
    assert "budget_note" not in answer
    _, below = connect(server, budget=342)
    answer = below.call("search_restaurants", **wishes)
    assert "budget of ₹342. Tell the customer" in answer["budget_note"]


def test_search_speaks_of_the_other_dishes_in_its_list(server):
    _, person = connect(server, budget=250)
    answer = person.call("search_restaurants", prefer="cheapest")
    listed = [dish["price"] for match in answer["restaurants"] for dish in match["dishes"]]
    assert max(prices(answer)) <= 250
    assert ("budget_note" in answer) == (max(listed) > 250)


def test_search_also_checks_what_is_offered_instead(server):
    _, person = connect(server, budget=1)
    answer = person.call("search_restaurants", query="dosa", max_price=1)
    offers = answer["no_match"]["alternatives"]
    assert offers and not answer["picks"]
    assert "above the saved budget of ₹1. Tell the customer." in answer["budget_note"]


# The preview


def test_the_preview_says_the_budget_first_with_the_real_numbers(server):
    _, person = connect(server, budget=150)
    preview = person.preview(DOSA)
    assert list(preview)[0] == "tell_the_customer"  # an AI reads from the top
    assert preview["tell_the_customer"] == [
        "₹343 is ₹193 above the saved budget of ₹150.",
        EVERY_ORDER,
        preview["approval"]["url"],
    ]


@pytest.mark.parametrize("budget", [None, 343])
def test_a_normal_order_says_only_how_it_is_approved(server, budget):
    _, person = connect(server, budget=budget)
    preview = person.preview(DOSA)
    assert preview["tell_the_customer"] == [EVERY_ORDER, preview["approval"]["url"]]


def test_an_order_above_2000_has_its_own_sentence(server):
    _, person = connect(server, budget=300)
    words = person.preview(DOSA, 6)["tell_the_customer"]
    assert words[:3] == [
        "₹2,058 is ₹1,758 above the saved budget of ₹300.",
        "This order is above ₹2,000.",
        EVERY_ORDER,
    ]


def test_food_from_another_city_has_its_own_sentences(server):
    browser, person = connect(server, city="Hyderabad", budget=300)
    first = person.preview(DOSA)
    assert first["question"].endswith("Are you ordering for someone in Bengaluru?")
    question = f"{first['question']} The Twiggy website asks this, and for the delivery address."
    assert first["tell_the_customer"][1:3] == [question, EVERY_ORDER]
    path = f"/api/previews/{first['confirmation_id']}/address"
    new = browser.post(path, json={"address_text": "5 Church Street"}).json()
    assert (new["deliver_to"], new["address_text"]) == (
        "Another address, Bengaluru",
        "5 Church Street",
    )
    error = person.refused("place_order", confirmation_id=new["confirmation_id"])
    assert error["tell_the_customer"][1:] == [EVERY_ORDER, new["approval"]["url"]]


def test_a_missing_home_address_is_asked_for_on_the_website(server):
    _, person = connect(server, address_text="")
    words = person.preview(DOSA)["tell_the_customer"]
    assert words[0] == "There is no delivery address yet. The Twiggy website asks for it."
    assert words[1] == EVERY_ORDER


@pytest.mark.parametrize(("city", "quantity"), [("Bengaluru", 1), ("Bengaluru", 6), ("Pune", 6)])
def test_nothing_connects_the_approval_to_the_budget(server, city, quantity):
    """Claude said: "it is above your budget, so you have to approve it"."""
    _, person = connect(server, city=city, budget=150)
    preview = person.preview(DOSA, quantity)
    assert preview["approval"]["required"] is True
    assert preview["approval"]["reasons"] == []  # beside "required" they look like the reason
    for sentence in preview["tell_the_customer"]:
        assert not ("budget" in sentence and "approv" in sentence.lower())
        assert not {"so", "because", "therefore"} & set(sentence.lower().replace(",", "").split())


def test_place_order_without_the_yes_says_the_same(server):
    _, person = connect(server, budget=150)
    preview = person.preview(DOSA)
    error = person.refused("place_order", confirmation_id=preview["confirmation_id"])
    assert error["code"] == "APPROVAL_REQUIRED"
    assert error["tell_the_customer"] == preview["tell_the_customer"]
    assert "budget" not in error["message"] and error["reasons"] == []


def test_the_numbers():
    assert above_saved_budget(272, 150) == "₹272 is ₹122 above the saved budget of ₹150."
    assert above_saved_budget(150, 150) is None
    assert above_saved_budget(5000, None) is None


# The texts of the tools


def test_both_descriptions_say_that_the_note_must_be_passed_on(server):
    tools = Assistant(server, eval_token()).send("tools/list").json()["result"]["tools"]
    texts = {tool["name"]: " ".join(tool["description"].split()) for tool in tools}
    assert "budget_note" in texts["search_restaurants"]
    assert "tell_the_customer" in texts["preview_order"]
    for name in ("search_restaurants", "preview_order"):
        assert "must pass" in texts[name] and "budget" in texts[name]
    assert "never the reason" in texts["preview_order"] and "never the reason" in INSTRUCTIONS


# Who gets these words


def test_a_test_token_gets_the_same_answers_as_before(server):
    assistant = Assistant(server, eval_token(diet="veg", budget=150))
    assert "budget_note" not in assistant.call("search_restaurants")
    preview = assistant.preview(DOSA)
    assert "tell_the_customer" not in preview
    assert [one["code"] for one in preview["approval"]["reasons"]] == ["OVER_BUDGET"]
    error = assistant.refused("place_order", confirmation_id=preview["confirmation_id"])
    assert "tell_the_customer" not in error
    assert [one["code"] for one in error["reasons"]] == ["OVER_BUDGET"]


def test_genie_keeps_its_own_words(server, play):
    """Its chat has its own budget, so the saved one would be the wrong number there."""
    chat = open_chat(server, budget=150)
    preview = [("preview_order", {})]
    ai = play(FakeAI([("search_restaurants", {"query": "dosa"})], [("add_to_cart", ONE)], preview))
    chat.say("a mysore masala dosa please, up to 500 is fine")
    assert chat.last()["text"].endswith(ONE_DOSA)
    assert len(ai.requests) == 3
    for word in ("budget_note", "tell_the_customer", "saved budget"):
        assert word not in str(ai.requests)


# The place


def test_the_assistant_and_the_approval_page_name_the_same_place(server):
    browser, person = connect(server, address_text="77 Secret Street")
    preview = person.preview(DOSA)
    page = browser.get(f"/api/previews/{preview['confirmation_id']}").json()
    assert preview["deliver_to"] == page["deliver_to"] == "Home, Bengaluru"
    assert page["address_text"] == "77 Secret Street"  # only on the person's own page
    assert "Secret" not in json.dumps(preview)
    assert page["approval"]["reasons"] == [] and "tell_the_customer" not in page


def test_the_approval_page_still_warns_about_the_budget(server):
    browser, person = connect(server, budget=150)
    page = browser.get(f"/api/previews/{person.preview(DOSA)['confirmation_id']}").json()
    [reason] = page["approval"]["reasons"]
    assert reason["code"] == "OVER_BUDGET"
    assert reason["message"] == "The total is ₹343, ₹193 over your ₹150 budget. Is that okay?"


NOT_FRIENDLY = ("zyada", "too expensive", "exceeds", "you can't")


def test_no_word_about_a_total_judges_the_customer():
    about_money = {
        english: hinglish
        for english, hinglish in SENTENCES.items()
        if "budget" in english or "total" in english or "₹2,000" in english or "limit" in english
    }
    assert len(about_money) >= 8
    for words in (*about_money, *about_money.values()):
        assert not any(one in words.casefold() for one in NOT_FRIENDLY), words
