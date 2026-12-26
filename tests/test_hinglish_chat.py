"""Whole chats in Hinglish. The AI is a fake that often gets things wrong on purpose: what is safe,
what is ordered and what is said comes from our own code."""

import re
from pathlib import Path

import pytest

from app.genie import stream
from app.genie.agent import HINGLISH_PROMPT
from app.policy.food_rules import ALLERGENS, sort_allergies
from app.policy.in_hinglish import DISH_LINE
from app.services.assistant_words import ASK_ADDRESS
from tests.helpers import ONE_DOSA, FakeAI, open_chat
from tests.test_cart_changes import cart, put
from tests.test_chat import DOSA, add, count_orders
from tests.test_chat_allergies import offers, saved
from tests.test_chat_pages import shown_page
from tests.test_chat_wishes import dishes
from tests.test_menu_chat import send, tap
from tests.test_waiter import ask, buttons, last_search, look, shown, text_of

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

EK_DOSA = "Kya main Chaat Hub 1 se 1 Mysore Masala Dosa ₹343 mein order kar doon?"
DO_DOSE = "Kya main Chaat Hub 1 se 2 Mysore Masala Dosa ₹686 mein order kar doon?"
EMERGENCY = "Yeh serious ho sakta hai. Abhi 112 par call kijiye,"


@pytest.fixture
def chat(server):
    return open_chat(server, diet="nonveg")


def without_ai(chat, play, text: str) -> str:
    """One message that our own code answers."""
    ai = play(FakeAI())
    chat.say(text)
    assert ai.requests == []
    return text_of(chat)


def english_words(text: str) -> set[str]:
    """Small English words that no Hinglish sentence has. The facts of a dish stay English."""
    lines = [DISH_LINE.sub("", line) for line in text.split("\n")]
    words = set(re.findall(r"[a-z']+", " ".join(lines).casefold()))
    return words & set("the you your which this that would it i we is with for of has".split())


def order_one_dosa(chat, play) -> None:
    ask(chat, play, "ek mysore masala dosa do", [add()])
    assert text_of(chat) == f"Yeh raha aapka order. {EK_DOSA}"
    assert chat.last()["preview_id"]


# The language


def test_the_worked_example(chat, play):
    """The AI forgot the hurry and got the price wrong. The words of the person count."""
    text = "kuch teekha chahiye 300 ke andar, jaldi"
    ask(chat, play, text, look(spice_min=4, max_price=3000))
    assert last_search(chat) == {"spice_min": 4, "max_price": 300, "prefer": "quick"}
    found = dishes(chat)
    assert found and all(one.price <= 300 and one.spice_level >= 4 for one in found)
    answer = text_of(chat)
    assert answer.startswith("Yeh 3 dishes aapke liye sahi hain")
    assert "Inmein zyada time lagega: " in answer  # only one was within 5 minutes of the fastest
    assert answer.endswith("Kaunsi chahiye?")
    assert english_words(answer) == set()
    assert chat.last()["steps"] == ["Menu dekhe: aapke liye 3 dishes mili"]


def test_the_answer_is_streamed_in_hinglish(chat, play):
    play(FakeAI(look(spice_min=4)))
    sent = chat.say("kuch teekha do")
    assert "Menu dekh rahe hain..." in sent and "Kaunsi chahiye?" in sent
    assert "Which one" not in sent and "Searching" not in sent


def test_english_after_hinglish_and_back(chat, play):
    ask(chat, play, "kuch teekha do", look(spice_min=4))
    assert "Kaunsi chahiye?" in text_of(chat)
    ask(chat, play, "I want something mild", look(spice_max=2))
    assert "Which one would you like?" in text_of(chat)
    ask(chat, play, "mujhe something spicy chahiye", look(spice_min=4))
    assert "Kaunsi chahiye?" in text_of(chat)


def test_a_button_and_a_short_word_keep_the_language(chat, play):
    ask(chat, play, "kuch khana hai", look())
    assert text_of(chat).startswith("Kya khane ka mann hai: kuch kam teekha, teekha ya meetha?")
    tap(chat, play, "Spicy")
    assert "Kaunsi chahiye?" in text_of(chat)
    ask(chat, play, "paneer tikka salad", look(query="paneer tikka salad"))
    assert "chahiye?" in text_of(chat) or "daal doon?" in text_of(chat)


def test_the_ai_is_told_only_in_a_hinglish_chat(chat, play):
    ai = ask(chat, play, "something spicy", look(spice_min=4))
    assert HINGLISH_PROMPT not in ai.instructions and "Hinglish" not in ai.instructions
    ai = ask(chat, play, "kuch meetha do", look(cuisine="Desserts"))
    assert HINGLISH_PROMPT in ai.instructions


# Allergies: the AI here ignores every one of them

SEARCHES = [
    ("peanut", "Bengaluru", {"cuisine": "Street Food"}, "main moongphali nahi khata"),
    ("peanut", "Bengaluru", {"cuisine": "Street Food"}, "मुझे मूंगफली से एलर्जी है"),
    ("tree_nut", "Bengaluru", {"cuisine": "Desserts"}, "kaju se allergy hai"),
    ("tree_nut", "Bengaluru", {"cuisine": "Desserts"}, "बादाम नहीं खाता"),
    ("dairy", "Bengaluru", {"cuisine": "North Indian"}, "doodh suit nahi karta"),
    ("dairy", "Bengaluru", {"cuisine": "North Indian"}, "दूध से एलर्जी है"),
    ("gluten", "Bengaluru", {"cuisine": "Street Food"}, "gehu nahi khati"),
    ("egg", "Bengaluru", {"cuisine": "Chinese"}, "anda mat dalna"),
    ("egg", "Bengaluru", {"cuisine": "Chinese"}, "अंडा नहीं चाहिए"),
    ("soy", "Mumbai", {"spice_min": 3}, "soya se allergy hai"),
    ("shellfish", "Mumbai", {"cuisine": "Seafood"}, "jhinga nahi khata"),
]


@pytest.mark.parametrize(("allergen", "city", "search", "words"), SEARCHES)
def test_an_allergy_counts_at_once(server, play, allergen, city, search, words):
    # A spice level counts only when the person asks for one.
    wish = "kuch teekha khane ko do" if "spice_min" in search else "kuch khane ko do"
    chat = open_chat(server, diet="nonveg", city=city)
    ask(chat, play, wish, look(**search))
    assert offers(chat, allergen)  # so the next search proves something

    chat = open_chat(server, diet="nonveg", city=city)
    ask(chat, play, f"{words}, {wish}", look(**search))
    assert saved(chat) == [allergen]
    assert shown(chat) and not offers(chat, allergen)
    answer = text_of(chat)
    assert "Listed nahi hai: " in answer
    assert answer.endswith("save kar doon?")
    assert english_words(answer) == set()


def test_the_ai_cannot_add_a_dish_with_it(chat, play):
    ask(chat, play, "dabeli do, mujhe moongphali se allergy hai", [add("D2718")])
    assert "Dabeli mein peanut hai, isliye yeh aapko nahi de sakte." in text_of(chat)
    assert cart(chat) == {} and saved(chat) == ["peanut"]


def test_an_allergy_that_is_not_clear(chat, play):
    """No AI and no dish before the answer. Then the first message is read again."""
    text = "mujhe xyz se allergy hai, kuch teekha do 300 ke andar"
    answer = without_ai(chat, play, text)
    assert answer.startswith("Yeh shabd samajh nahi aaya: xyz. Kya yeh inmein se ek hai?")
    assert buttons(chat) == [*ALLERGENS.values(), "None of these"]
    assert saved(chat) == [] and shown(chat) == []

    assert "Aapko inmein se kis cheez se allergy hai?" in without_ai(chat, play, "jaldi karo")

    ai = play(FakeAI(look(spice_min=4)))
    assert send(chat, "Peanut", "tapped").status_code == 200
    assert text in ai.everything_sent() and "which allergy they mean: peanut" in ai.instructions
    assert saved(chat) == ["peanut"]
    assert shown(chat) and not offers(chat, "peanut")
    assert last_search(chat) == {"spice_min": 4, "max_price": 300}
    assert "Listed nahi hai: peanut." in text_of(chat)


def test_the_answer_can_be_typed(chat, play):
    without_ai(chat, play, "mujhe allergy hai, kuch meetha do")
    ask(chat, play, "doodh aur badam", look(cuisine="Desserts"))
    assert saved(chat) == ["dairy", "tree_nut"]


@pytest.mark.parametrize("answer", ["None of these", "koi nahi"])
def test_none_of_the_seven(chat, play, answer):
    without_ai(chat, play, "mujhe xyz se allergy hai, kuch teekha do")
    ask(chat, play, answer, look(spice_min=4))
    assert saved(chat) == [] and len(shown(chat)) == 3
    assert text_of(chat).startswith("Restaurants sirf inhi saat allergens ki list dete hain")


def test_a_known_and_an_unknown_one(chat, play):
    without_ai(chat, play, "peanut aur xyz se allergy hai, kuch do")
    assert saved(chat) == ["peanut"]
    ask(chat, play, "anda", look(cuisine="Street Food"))
    assert saved(chat) == ["egg", "peanut"]


def test_does_it_have_peanut(chat, play):
    answer = without_ai(chat, play, "peanut chikki mein peanut hai kya?")
    assert answer.startswith("Peanut Chikki ki allergen list mein peanut hai.")
    assert english_words(answer) == set()


def test_saving_it_and_eating_it_again(chat, play):
    ask(chat, play, "peanut nahi khata, kuch teekha do", look(spice_min=4))
    body = {"conversation_id": chat.id, "allergens": ["peanut"], "answer": "save"}
    assert chat.browser.post("/api/chat/allergy", json=body).status_code == 200
    assert text_of(chat) == "Save ho gaya: peanut ab My food rules mein hai."
    answer = without_ai(chat, play, "ab main peanut kha sakta hoon")
    assert answer.startswith("Peanut wali dishes ab bhi nahi dikhengi.")


# What a real AI made of these messages


def test_chatpata_is_no_name_of_a_dish(chat, play):
    text = "main veg hoon, kuch chatpata 200 ke andar"
    ask(chat, play, text, look(query="chatpata", veg_only=True, max_price=200))
    assert last_search(chat) == {"spice_min": 4, "max_price": 200, "veg_only": True}
    found = dishes(chat)
    assert found and all(one.price <= 200 and one.veg_type == "veg" for one in found)


def test_chatpati_chaat_is_chaat(chat, play):
    ask(chat, play, "chatpati chaat do", look(query="chatpati chaat"))
    assert last_search(chat)["query"] == "chaat"


def test_halka_teekha_is_not_light_food(chat, play):
    text = "nuts nahi chalega, kuch halka teekha"
    ask(chat, play, text, look(spice_min=2, spice_max=3, feeling="light"))
    assert last_search(chat) == {"spice_min": 2, "spice_max": 3}
    assert saved(chat) == ["peanut", "tree_nut"]
    assert shown(chat) and not offers(chat, "peanut") and not offers(chat, "tree_nut")
    assert "halki" not in text_of(chat) and "Kaunsi chahiye?" in text_of(chat)


def test_without_egg_is_not_only_veg(chat, play):
    ask(chat, play, "bina ande ka kuch teekha do", look(veg_only=True, spice_min=4))
    assert last_search(chat) == {"spice_min": 4} and saved(chat) == ["egg"]
    assert shown(chat) and not offers(chat, "egg")
    assert {one.veg_type for one in dishes(chat)} > {"veg"}  # chicken too


def test_do_dosa_stays_two_after_the_choice(chat, play):
    ask(chat, play, "do dosa bhej do", look(query="dosa"))
    first = shown(chat)[0]
    ask(chat, play, "pehla wala", [add(first, quantity=2)])
    assert cart(chat) == {first: 2}


def test_halka_khana_is_light_food(chat, play):
    ask(chat, play, "kuch halka khana hai", look(feeling="light"))
    assert "halki" in text_of(chat)


# Veg and Jain


def test_veg_is_read_by_our_code(chat, play):
    ask(chat, play, "sirf veg chahiye, kuch teekha", look(spice_min=4))
    assert last_search(chat)["veg_only"] is True
    assert {one.veg_type for one in dishes(chat)} == {"veg"}


@pytest.mark.parametrize("text", ["jain khana chahiye", "मुझे जैन खाना चाहिए"])
def test_jain(chat, play, text):
    answer = without_ai(chat, play, text)
    assert answer == "Sirf Jain dishes dekhne ke liye My food rules mein Jain chuniye."


# Yes and no


@pytest.mark.parametrize("text", ["haan", "haan kar do", "haan kardo", "ji haan", "हाँ, कर दो"])
def test_a_yes_places_the_order(chat, play, text):
    order_one_dosa(chat, play)
    play(FakeAI())
    chat.say(text)
    assert count_orders(chat) == 1
    assert chat.orders()[0]["text"].startswith("Order ho gaya: 1 ")


def test_a_yes_with_a_change_is_a_change(chat, play):
    order_one_dosa(chat, play)
    answer = without_ai(chat, play, "haan par do kar do")
    assert count_orders(chat) == 0 and cart(chat) == {DOSA: 2}
    assert answer.endswith(DO_DOSE)
    chat.say("haan")
    assert chat.orders()[0]["text"].endswith("₹686")


@pytest.mark.parametrize("text", ["ruko", "nahi", "haan ruko", "abhi nahi", "mat karo", "रुको"])
def test_a_no_places_nothing(chat, play, text):
    order_one_dosa(chat, play)
    answer = without_ai(chat, play, text)
    assert answer == "Theek hai, order nahi kiya. Aapka cart waisa hi hai. Kya badalna hai?"
    assert count_orders(chat) == 0 and cart(chat) == {DOSA: 1}
    assert chat.last()["preview_id"] is None


@pytest.mark.parametrize("text", ["do", "haan do", "do do please na", "दो"])
def test_do_alone_places_nothing(chat, play, text):
    order_one_dosa(chat, play)
    without_ai(chat, play, text)
    assert count_orders(chat) == 0


def test_do_alone_is_asked_about(chat, play):
    order_one_dosa(chat, play)
    preview = chat.last()["preview_id"]
    answer = without_ai(chat, play, "haan do")
    assert answer.startswith('"Do" matlab 2, ya "de do"? 2 chahiye to "2 kar do" likhiye.')
    assert answer.endswith(EK_DOSA)
    assert cart(chat) == {DOSA: 1} and chat.last()["preview_id"] == preview
    chat.say("haan")  # to the question that is still there
    assert count_orders(chat) == 1


def test_please_do_in_english_goes_to_the_ai(chat, play):
    ask(chat, play, "please do", look(spice_min=4))


def test_do_kar_do_is_two(chat, play):
    put(chat, D0001=1)
    answer = without_ai(chat, play, "do kar do")
    assert cart(chat) == {DOSA: 2} and DO_DOSE in answer


@pytest.mark.parametrize(
    ("text", "quantity"),
    [
        ("mysore masala dosa do", 1),
        ("do mysore masala dosa do", 2),
        ("mysore masala dosa do plate", 2),
    ],
)
def test_give_is_no_number(chat, play, text, quantity):
    """The AI reads "do" as two each time."""
    ask(chat, play, text, [add(quantity=2)])
    assert cart(chat) == {DOSA: quantity}


def test_a_spoken_yes_is_no_yes(chat, play):
    order_one_dosa(chat, play)
    send(chat, "haan kar do", "spoken")
    assert count_orders(chat) == 0
    assert text_of(chat).startswith("Order karne ke liye button dabaiye.")


def test_above_the_budget_it_asks_twice(server, play):
    chat = open_chat(server, budget=300)
    ask(chat, play, "ek mysore masala dosa do", [add()])
    assert text_of(chat) == (
        "Yeh raha aapka order: Chaat Hub 1 se 1 Mysore Masala Dosa. "
        "Total ₹343 hai, aapke ₹300 ke budget se ₹43 upar. Chalega?"
    )
    assert shown_page(chat)["line"] == "Total ₹343 hai, aapke ₹300 ke budget se ₹43 upar. Chalega?"
    without_ai(chat, play, "haan kar do")
    assert count_orders(chat) == 0
    assert text_of(chat).endswith(EK_DOSA.replace("₹", "poore ₹"))
    chat.say("haan")
    assert count_orders(chat) == 1


def test_a_missing_address(server, play):
    chat = open_chat(server, address_text="")
    ask(chat, play, "ek mysore masala dosa do", [add()])
    assert text_of(chat).endswith("Kahan deliver karein? Neeche wale box mein likhiye.")
    assert ASK_ADDRESS not in text_of(chat)


def test_where_is_it_and_cancel(chat, play):
    order_one_dosa(chat, play)
    chat.say("haan")
    assert "se aapka order place ho gaya hai." in without_ai(chat, play, "mera order kahan hai?")
    assert "cancel ho gaya hai." in without_ai(chat, play, "mera order cancel kar do")


# Only food, and an emergency


@pytest.mark.parametrize("text", ["gala sooj raha hai", "saans nahi aa rahi", "गला सूज रहा है"])
def test_an_emergency_at_once(chat, play, text):
    order_one_dosa(chat, play)
    assert without_ai(chat, play, text).startswith(EMERGENCY)
    assert chat.last()["preview_id"] is None


def test_an_emergency_in_english_stays_english(chat, play):
    assert without_ai(chat, play, "my throat is swelling").startswith("This can be serious.")


def test_only_food(chat, play):
    answer = without_ai(chat, play, "ek kavita likh do")
    assert answer == "Main sirf Twiggy par khane mein madad karta hoon. Kuch khane ko dhoondhoon?"
    ask(chat, play, "shayari sunao, kuch teekha do", look(spice_min=4))
    assert text_of(chat).startswith("Main isme sirf khane wali baat mein madad kar sakta hoon.")
    assert len(shown(chat)) == 3


def test_a_promise_of_the_ai_is_replaced(chat, play):
    ask(chat, play, "mujhe discount do", "Aapko 50% discount mil jayega.")
    assert text_of(chat) == "Main yahan price badal nahi sakta aur refund nahi de sakta."


def test_no_ai_left(chat, play):
    play(FakeAI(), daily_limit=0)
    chat.say("kuch teekha do")
    assert text_of(chat).startswith("Genie ka aaj ka free AI quota khatam ho gaya hai.")
    assert shown_page(chat)["line"].startswith("Aaj ka free AI khatam ho gaya.")


# The page reads the Hinglish sentences too


def test_the_page_shows_the_dishes(server, play):
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "kuch teekha do", look(spice_min=4))
    page = shown_page(chat)
    assert page["show"] == "dishes" and len(page["dishes"]) == 3
    assert page["line"].startswith("Yeh 3 dishes aapke liye sahi hain")
    assert page["notes"][0].startswith("Listed nahi hai: peanut.")
    assert not any("Kaunsi chahiye?" in note for note in page["notes"])


def test_the_page_knows_the_language(chat, play):
    """For the few sentences that the page itself says."""
    assert chat.page()["language"] == "english"
    ask(chat, play, "kuch teekha do", look(spice_min=4))
    assert chat.page()["language"] == "hinglish"
    ask(chat, play, "I want something mild", look(spice_max=2))
    assert chat.page()["language"] == "english"


def test_the_page_shows_the_order_and_the_questions(chat, play):
    order_one_dosa(chat, play)
    page = shown_page(chat)
    assert page["show"] == "checkout" and page["line"] is None
    without_ai(chat, play, "mujhe allergy hai")
    page = shown_page(chat)
    assert page["question"].startswith("Aapko inmein se kis cheez se allergy hai?")
    assert page["choices"][-1] == "None of these"
    ask(chat, play, "peanut", look(spice_min=4))
    page = shown_page(chat)
    assert page["asksToSave"].endswith("Ise save kar doon?")


# Nothing of this reaches /mcp


def test_mcp_knows_nothing_of_hinglish():
    folder = Path(stream.__file__).parent.parent / "mcp"
    assert not any("hinglish" in one.read_text("utf-8").casefold() for one in folder.glob("*.py"))
    assert sort_allergies(["मूंगफली"]) == ([], ["मूंगफली"])  # as before


def test_the_english_preview_question_is_the_same(chat, play):
    ask(chat, play, "one mysore masala dosa please", [add()])
    assert text_of(chat) == f"Here is your order. {ONE_DOSA}"
