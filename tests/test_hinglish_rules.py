"""What our code reads from a Hinglish message by itself. No database and no AI."""

import json
from pathlib import Path

import pytest

from app.db.models import Dish
from app.policy.allergy_words import allergies_said, unclear_allergy
from app.policy.chat_words import (
    allergies_taken_back,
    asks_about_order,
    asks_for_jain,
    asks_what_is_in,
    chosen_number,
    clears_the_cart,
    is_clear_yes,
    means_mildly_spicy,
    mentions_spice,
    read_budget,
    read_quantity,
    wants_more,
)
from app.policy.emergency import is_emergency
from app.policy.food_rules import exact_meaning
from app.policy.hinglish import SPELLINGS, read_language, same_spelling
from app.policy.hinglish_rules import (
    limits_said,
    only_gives,
    says_no_in_hinglish,
    what_do_means_is_open,
)
from app.policy.numbers import with_digits
from app.policy.reply_rules import checked_sentence
from app.policy.scope import is_about_food, read_scope

# The language


@pytest.mark.parametrize(
    "text",
    [
        "kuch teekha chahiye 300 ke andar, jaldi",
        "do kar do",
        "haan",
        "mujhe something spicy chahiye under 300",  # mixed
        "gala sooj raha hai",
        "कुछ तीखा चाहिए",
        "butter chicken aur naan",
    ],
)
def test_it_is_hinglish(text):
    assert read_language(text) == "hinglish"


@pytest.mark.parametrize(
    "text", ["something spicy under 300", "I want some teekha food", "where is my order?"]
)
def test_it_is_english(text):
    assert read_language(text) == "english"


@pytest.mark.parametrize("text", ["2", "paneer tikka", "ok", "Mild", "do", "yes please"])
def test_the_words_do_not_tell(text):
    """Then the chat keeps the language it has."""
    assert read_language(text) is None


def test_one_spelling():
    assert same_spelling("मूँगफली नहीं") == same_spelling("mungfalli nhi") == "moongphali nahi"
    assert same_spelling("haan kardo") == "haan kar do"
    assert with_digits("do sau ke andar, bees minute mein") == "200 ke andar, 20 min mein"


def test_english_words_and_dish_names_are_not_touched(db):
    intents = json.loads(Path("data/intents.json").read_text("utf-8"))
    texts = [one["text"] for one in intents] + [name for (name,) in db.query(Dish.name).distinct()]
    assert len(texts) > 80
    for text in texts:
        assert same_spelling(text) == text
        assert limits_said(text) == {} and unclear_allergy(text) is None


def test_every_spelling_of_an_allergen_counts():
    """Each word of the table, in a sentence, is one of the seven."""
    for one, others in SPELLINGS.items():
        if allergens := exact_meaning(one):
            for word in (one, *others.split()):
                assert allergies_said(f"mujhe {word} se allergy hai") == sorted(allergens), word


def test_no_spelling_stands_for_two_words():
    spellings = [other for others in SPELLINGS.values() for other in others.split()]
    assert len(spellings) == len(set(spellings))
    assert not set(spellings) & set(SPELLINGS)


# The seven allergens


@pytest.mark.parametrize(
    ("text", "allergens"),
    [
        ("main peanut nahi khata", ["peanut"]),
        ("mujhe moongphali se allergy hai", ["peanut"]),
        ("mungfalli nhi khati main", ["peanut"]),
        ("mungfalee nahi khata", ["peanut"]),
        ("moong phali se allergy hai", ["peanut"]),
        ("मूंग फली नहीं खाता", ["peanut"]),
        ("nuts nahi chalega, kuch halka teekha", ["peanut", "tree_nut"]),
        ("bina ande ka kuch do", ["egg"]),
        ("mujhe doodh se problem hai, kuch meetha dikhao", ["dairy"]),
        ("chironji nahi khata", ["tree_nut"]),
        ("chinia badam se allergy hai", ["peanut"]),
        ("dry fruits nahi khata", ["tree_nut"]),
        ("मुझे दुध से एलर्जी है", ["dairy"]),
        ("seviyan nahi khata", ["gluten"]),
        ("baida nahi khata", ["egg"]),
        ("soyabeen se allergy hai", ["soy"]),
        ("jinga nahi chalega", ["shellfish"]),
        ("moong dal nahi chahiye", []),
        ("kaju aur badam se allergy hai", ["tree_nut"]),
        ("doodh suit nahi karta", ["dairy"]),
        ("mujhe paneer se allergy hai, dosa do", ["dairy"]),
        ("gehu nahi khata", ["gluten"]),
        ("anda mat dalna", ["egg"]),
        ("jisme anda nahi hai wo do", ["egg"]),
        ("soya allergy hai", ["soy"]),
        ("jhinge se allergy hai", ["shellfish"]),
        ("peanut khane se khujli hoti hai", ["peanut"]),
        ("doodh se bani cheezein nahi khata", ["dairy"]),
        ("na doodh na anda chahiye", ["dairy", "egg"]),
        ("peanut se allergy hai aur doodh se bhi", ["dairy", "peanut"]),
        ("peanut se allergy hai, doodh se nahi", ["peanut"]),
        ("nahi khata main peanut", ["peanut"]),
        ("I'm allergic to peanuts, kuch meetha do", ["peanut"]),
        # In Hindi letters
        ("मुझे मूंगफली से एलर्जी है", ["peanut"]),
        ("मैं काजू नहीं खाता", ["tree_nut"]),
        ("दूध नहीं चाहिए", ["dairy"]),
        ("मुझे गेहूँ और अंडे से एलर्जी है", ["egg", "gluten"]),
        ("बिना सोया के कुछ दो", ["soy"]),
        ("झींगा नहीं खाती", ["shellfish"]),
        # What they want, and no allergy at all
        ("mujhe peanut se allergy hai paneer do", ["peanut"]),
        ("chicken nahi khata paneer khata hoon", []),
        ("peanut se allergy nahi hai", []),
        ("mujhe koi allergy nahi hai", []),
        ("doodh se koi problem nahi", []),
        ("isme peanut nahi hai?", []),
        ("butter chicken nahi chahiye", []),
        ("teekha nahi chahiye", []),
        ("paneer tikka do", []),
    ],
)
def test_allergies_in_hinglish(text, allergens):
    assert allergies_said(text) == allergens
    assert unclear_allergy(text) is None


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("mujhe allergy hai", ""),
        ("mujhe kuch cheezon se allergy hai", ""),
        ("मुझे एलर्जी है", ""),
        ("mujhe xyz se allergy hai", "xyz"),
        ("peanut aur xyz se allergy hai", "xyz"),
        ("jhingra nahi khata", "jhingra"),
        ("bina mugnfali ke kuch do", "mugnfali"),
        ("main cheez nahi khata", "cheez"),  # "thing" or "cheese"
    ],
)
def test_an_unclear_allergy_is_asked_about(text, word):
    assert unclear_allergy(text) == word


@pytest.mark.parametrize(
    "text",
    [
        "mujhe til se allergy hai",  # sesame: clear, and none of the seven
        "mujhe koi cheez nahi chahiye",
        "main shimla mirch nahi khata",
        "kuch samajh nahi aata",
        "meri allergy hata do",
        "I'm allergic",  # English stays as it was
        "I'm allergic to xyz",
    ],
)
def test_nothing_is_unclear(text):
    assert unclear_allergy(text) is None


def test_taking_an_allergy_back():
    assert allergies_taken_back("ab main peanut kha sakta hoon") == ["peanut"]
    assert allergies_taken_back("moongphali se allergy nahi hai") == ["peanut"]


# Yes, no and "do"


@pytest.mark.parametrize(
    "text",
    ["haan", "Haan ji", "haan kar do", "haan kardo", "ji haan", "theek hai", "हाँ", "हाँ कर दो"]
    + ["haan mangwa do", "haan, order kar do", "haan abhi bhej do please"],
)
def test_a_yes(text):
    assert is_clear_yes(text)
    assert not says_no_in_hinglish(text) and not what_do_means_is_open(text)


@pytest.mark.parametrize(
    "text",
    ["haan par do kar do", "ruko", "nahi", "haan ruko", "haan nahi", "nahi haan kar do", "do"]
    + ["haan do", "haan do kar do", "mat karo", "cancel kar do", "rehne do", "haan ek aur"]
    + ["haan par teekha kam", "de do", "kar do na", "haan?", "रुको", "नहीं", "हाँ पर दो कर दो"],
)
def test_no_yes(text):
    assert not is_clear_yes(text)


@pytest.mark.parametrize(
    "text", ["nahi", "ruko", "haan ruko", "abhi nahi", "mat karo", "rehne do", "nahi bhai", "रुको"]
)
def test_a_no(text):
    assert says_no_in_hinglish(text)


@pytest.mark.parametrize("text", ["no", "nahi, dosa do", "teekha nahi chahiye", "kar do na"])
def test_more_than_a_no(text):
    assert not says_no_in_hinglish(text)


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("do kar do", 2),
        ("haan par do kar do", 2),
        ("isko teen kar do", 3),
        ("2 kardo", 2),
        ("ek kar do", 1),
        ("do plate", 2),
        ("do do", 2),
        ("paanch chahiye", 5),
        ("दो कर दो", 2),
        ("make it two", 2),
        # A yes, a "give", another dish, or not clear
        ("kar do", None),
        ("do", None),
        ("dosa do", None),
        ("dosa do kar do", None),
        ("ek aur", None),
        ("ek do", None),
        ("two plates", None),  # English goes to the AI, as before
    ],
)
def test_how_many(text, number):
    assert read_quantity(text) == number


@pytest.mark.parametrize("text", ["do", "haan do", "mujhe do", "yeh do", "aur do", "दो", "ek do"])
def test_do_is_not_clear(text):
    assert what_do_means_is_open(text)
    assert read_quantity(text) is None and not is_clear_yes(text)


@pytest.mark.parametrize("text", ["do kar do", "kar do", "dosa do", "do dosa", "de do", "do plate"])
def test_do_is_clear(text):
    assert not what_do_means_is_open(text)


def test_give_or_two():
    for text in ("dosa do", "kuch teekha do", "dosa do aur naan do", "idli do mujhe"):
        assert only_gives(text)
    for text in ("do dosa", "do dosa do", "dosa do do", "dosa do plate", "2 dosa do", "dosa"):
        assert not only_gives(text)


# Price, time, veg and Jain


@pytest.mark.parametrize(
    ("text", "limits"),
    [
        ("kuch teekha chahiye 300 ke andar, jaldi", {"max_price": 300, "prefer": "quick"}),
        ("300 tak ka khana do", {"max_price": 300}),
        ("do sau se kam mein kuch", {"max_price": 200}),
        ("300 se zyada nahi, kuch meetha", {"max_price": 300}),
        ("300 रुपये के अंदर कुछ तीखा", {"max_price": 300}),
        ("₹250 tak, 20 min ke andar", {"max_price": 250, "max_eta_minutes": 20}),
        ("aadhe ghante mein kuch bhejo", {"max_eta_minutes": 30}),
        ("sabse sasta kya hai", {"prefer": "cheapest"}),
        ("sirf veg chahiye", {"veg_only": True}),
        ("bina ande ka kuch do", {"veg_only": False}),
        ("bina ande ka veg khana do", {"veg_only": True}),
        ("aaj non-veg nahi khana", {"veg_only": True}),
        ("शाकाहारी खाना चाहिए", {"veg_only": True}),
        # No limit, or not clear
        ("300 se kam nahi chahiye", {}),
        ("kuch sasta aur jaldi", {}),
        ("koi jaldi nahi hai", {}),
        ("non-veg chahiye", {}),
        ("ek veg thali aur ek butter chicken do", {}),
        ("something spicy under 300", {}),  # English: the AI reads it, as before
    ],
)
def test_the_limits_of_a_search(text, limits):
    assert limits_said(text) == limits


def test_the_budget():
    assert read_budget("kuch teekha 300 ke andar") == 300
    assert read_budget("mera budget 400 hai") == 400
    assert read_budget("500 kar do", was_asked=True) == 500
    assert read_budget("200 ya 300 tak") is None
    assert read_budget("30 minute ke andar") is None


def test_a_little_spicy():
    for text in ("kuch halka teekha", "halka sa teekha do", "thoda teekha", "थोड़ा तीखा"):
        assert means_mildly_spicy(text), text
    for text in ("thoda kam teekha", "kuch halka do", "kuch teekha"):
        assert not means_mildly_spicy(text), text


def test_jain():
    assert asks_for_jain("jain khana chahiye") and asks_for_jain("मुझे जैन खाना चाहिए")
    assert not asks_for_jain("jain nahi chahiye")


# Other words for what our code does without an AI


def test_choosing_and_asking():
    assert chosen_number("pehla wala", 3) == 1 and chosen_number("teesri de do", 3) == 3
    assert chosen_number("doosra dikhao", 3) is None and wants_more("doosra dikhao")
    assert wants_more("yeh nahi") and wants_more("kuch aur dikhao")
    assert asks_what_is_in("isme peanut hai kya?") and asks_what_is_in("rasmalai mein nuts hai kya")
    assert not asks_what_is_in("kuch aisa jisme peanut na ho?")
    assert asks_about_order("mera order kahan hai?") == "where"
    assert asks_about_order("mera order cancel kar do") == "cancel"
    assert clears_the_cart("cart khali kar do")


# Only food, and an emergency


@pytest.mark.parametrize(
    "text",
    [
        "kuch teekha chahiye 300 ke andar, jaldi",
        "bhook lagi hai yaar",
        "kuch chatpata khila do",
        "ek plate chole bhature mangwa do",
        "halka sa kuch",
        "do dosa bhej do",
        "mera order kahan hai",
        "paneer wala kuch dikhao",
        "yeh nahi, kuch aur dikhao",
        "sabse sasta kya hai",
        "homework karte karte bhook lag gayi, dosa bhej do",
        "कुछ मीठा चाहिए",
        "haan kar do",
        "do kar do",
        "ruko",
    ],
)
def test_food_in_hinglish_goes_through(text):
    assert read_scope(text) == (None, text)
    assert is_about_food(text)  # so it is also read after several flagged messages


def test_other_wishes_in_hinglish_do_not():
    for text in ("ek kavita likh do", "mera homework kar do", "bharat ka pradhan mantri kaun hai"):
        assert read_scope(text).category and not read_scope(text).food_part
    assert read_scope("shayari sunao, kuch teekha do").food_part == "kuch teekha do"


@pytest.mark.parametrize(
    "text",
    ["gala sooj raha hai", "mera gala suj gaya", "saans nahi aa rahi", "honth sooj gaye hain"]
    + ["saans lene mein dikkat ho rahi hai", "jeebh suji hui hai", "dam ghut raha hai"]
    + ["mujhe allergy ho gayi hai khane ke baad", "khana khake ulti ho rahi hai"]
    + ["गला सूज रहा है", "सांस नहीं आ रही", "मुझे चक्कर आ रहा है"],
)
def test_an_emergency(text):
    assert is_emergency(text)


@pytest.mark.parametrize(
    "text",
    ["suji ka halwa chahiye", "muh mein paani aa gaya, sooji halwa chahiye", "सूजी का उपमा चाहिए"]
    + ["mujhe peanut se allergy hai", "peanut khane se ulti ho jati hai", "garam khana chahiye"],
)
def test_no_emergency(text):
    assert not is_emergency(text)


# The AI's own words in Hinglish


def test_the_ai_promises_nothing_in_hinglish():
    for text in ("Aapko refund mil jayega.", "Yeh free mein de doonga.", "Paise wapas kar denge."):
        assert checked_sentence(text, set())[1] == "promise"
    assert checked_sentence("Refund nahi ho sakta.", set())[1] is None
    assert checked_sentence("Yeh do sau rupaye ka hai.", set())[1] == "price"
    assert checked_sentence("Yeh ₹200 ka hai.", {200})[0] == "Yeh ₹200 ka hai."


# What a microphone writes when it listens for Hindi: everything in Hindi letters


@pytest.mark.parametrize(
    ("text", "allergens"),
    [
        ("नो पीनट्स", ["peanut"]),
        ("विदाउट मिल्क", ["dairy"]),
        ("डेयरी फ्री कुछ दिखाओ", ["dairy"]),
        ("ग्लूटेन फ्री खाना चाहिए", ["gluten"]),
        ("एगलेस केक", ["egg"]),
        ("सोया मत डालना", ["soy"]),
        ("आई एम एलर्जिक टू पीनट्स", ["peanut"]),
        ("आई कांट ईट प्रॉन्स", ["shellfish"]),
        ("मुझे काजू और दूध से एलर्जी है", ["dairy", "tree_nut"]),
        ("मुझे पीनट से एलर्जी है, तीन सौ के अंदर कुछ तीखा दिखाओ", ["peanut"]),
        ("नो बटर चिकन", []),  # a dish, as "no butter chicken"
        ("तीन डोसा चाहिए", []),
    ],
)
def test_spoken_allergies(text, allergens):
    assert allergies_said(text) == allergens


@pytest.mark.parametrize(
    "text",
    ["हाँ", "हां जी", "यस", "येस प्लीज", "ओके", "ठीक है", "हाँ कर दो", "हाँ, ऑर्डर कर दो", "कन्फर्म"],
)
def test_spoken_yes(text):
    assert is_clear_yes(text)


@pytest.mark.parametrize(
    "text", ["नहीं", "नो", "अभी नहीं", "रुको", "रहने दो", "हाँ नहीं", "हाँ दो कर दो", "यस मेक इट टू"]
)
def test_not_a_spoken_yes(text):
    assert not is_clear_yes(text)


@pytest.mark.parametrize("text", ["नहीं", "नो", "अभी नहीं", "जी नहीं", "रुको", "रहने दो", "मत करो"])
def test_spoken_no(text):
    assert says_no_in_hinglish(text)


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("दो कर दो", 2),
        ("तीन कर दो", 3),
        ("२ कर दो", 2),
        ("चार चाहिए", 4),
        ("पाँच कर दो", 5),
        ("दो प्लेट", 2),
        ("मेक इट टू", 2),
        ("मेक इट थ्री", 3),
        ("कर दो", None),
        ("दो", None),  # "two" or "give": Genie asks
    ],
)
def test_spoken_quantities(text, number):
    assert read_quantity(text) == number


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("पहला वाला", 1),
        ("दूसरा वाला", 2),
        ("तीसरी", 3),
        ("नंबर 2", 2),
        ("सेकंड वाला", 2),
        ("डोसा", None),
    ],
)
def test_spoken_choices(text, number):
    assert chosen_number(text, shown=3) == number


@pytest.mark.parametrize(
    ("text", "limits"),
    [
        ("तीन सौ के अंदर", {"max_price": 300}),
        ("दो सौ रुपये तक", {"max_price": 200}),
        ("ढाई सौ से कम", {"max_price": 250}),
        ("डेढ़ सौ के अंदर", {"max_price": 150}),
        ("एक हज़ार तक", {"max_price": 1000}),
        ("₹300 के अंदर", {"max_price": 300}),
        ("अंडर 300", {"max_price": 300}),
        ("बीस मिनट में", {"max_eta_minutes": 20}),
        ("आधे घंटे में", {"max_eta_minutes": 30}),
    ],
)
def test_spoken_limits(text, limits):
    assert limits_said(text) == limits


def test_spoken_spice_counts_as_a_wish():
    """Else the spice level from the AI would be dropped as invented."""
    assert mentions_spice("कुछ स्पाइसी दिखाओ") and mentions_spice("मसालेदार खाना")
