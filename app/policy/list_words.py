"""Do they choose a dish from the list on the screen by its name? Pure rules: no database, no AI.

"Masala dosa kar do", right after a list with one masala dosa, means that one. So does a short name
that fits only one dish: "masala dosa" is the Mysore Masala Dosa, when no other one is there. When
every word of the message is known here, our own code takes it. With other words in it the AI reads
the message, and is told which dish was named. "Show me other dosas" is no choice: that is a new
search.
"""

import re
from dataclasses import dataclass

from app.policy.chat_words import (
    HINDI_ORDINALS,
    ORDINALS,
    asks_to_remove,
    compares,
    names_swap,
    plain_words,
    price_said,
    wants_more,
)
from app.policy.dish_names import (
    NO_NAME_ALONE,
    SIZES,
    MenuNames,
    Shown,
    dishes_meant,
    is_inside,
    read,
    size_of,
    take_out_places,
    tokens_of,
    vocabulary,
    words_of,
)
from app.policy.hinglish import same_spelling
from app.policy.hinglish_rules import AFTER_GIVE, VERBS, minutes_said
from app.policy.how_many import NUMBER_WORDS, UNITS, number_in
from app.policy.location import CITY_POINTS


@dataclass(frozen=True)
class Named:
    """Dishes on the list that the message names."""

    ids: tuple[str, ...]  # in the order of the list
    is_open: bool  # they fit the same words: ask which one
    is_plain: bool  # the message says nothing else, so no AI has to read it


ENGLISH = set(
    "i i'd i'll i'm we we'd we'll let's you me us my can could may would will like want need have"
    " having take taking get give add order ordering send bring book go going with for choose pick"
    " select the a an that this it one now then so just only yes yeah yep ok okay sure to of from"
    " at in cart please pls plz thanks thank genie hey hi hello final finalise finalize confirm"
    " place do also too".split()
)
HINGLISH = set(
    "karo karna karni kare karein karu karun karunga karungi kijiye dijiye dijie dena dein dedo hai"
    " hain ho hoon hoga chahiye chahie chahta chahti chahte mangao mangwao mangana mangwana mangaun"
    " mangwaun bhejo bhejna bhijwao lao lana lo lena le lunga lungi lenge leta leti loonga loongi"
    " lagao khana khaunga khaungi khaun khilao mujhe mujhko hume humein hamein hum main mere mera"
    " meri liye ke ko ka ki se wala wali wale yeh ye woh wo vo wahi wohi hi isko ise usko use toh"
    " to ji haan bas sirf bhi mein dalo dalna daal dal theek accha chalega naam".split()
)
IN_HINDI_LETTERS = set(
    "द ए आई वांट वॉन्ट गिव मी गेट हैव विल टेक ऐड एड फॉर कैन प्लीज थैंक्स वो वह वही ले लो लेना लूंगा लूंगी"
    " लेंगे लाओ ला लगा लगाओ भेजो भिजवा मेरे मेरा मेरी लिए हम हमें हमको मैं कार्ट डाल डालो दीजिएगा दीजियेगा"
    " करना करनी करूंगा चाहता चाहती भाई यार पैक इस उस ही जी तो बस में से का के की को".split()
)
# "Do" and numbers: how_many.py decides what they count.
KNOWN = ENGLISH | HINGLISH | IN_HINDI_LETTERS | VERBS | AFTER_GIVE | UNITS
KNOWN |= {*NUMBER_WORDS, *ORDINALS, *HINDI_ORDINALS, "₹", "rs", "rupees", "rupaye", ".", ",", "!"}
# These have a meaning of their own: a dish more, or another one.
KNOWN -= {"aur", "ya", "par", "lekin", "bina", "kuch", "jisme", "dikha", "bata", "hata", "nikal"}
KNOWN -= {"badal", "suna"}
KNOWN = frozenset(word for one in KNOWN for word in (one, *same_spelling(one).casefold().split()))

# "Do masala dosa" is two, and "do you have" is a question.
QUESTION = re.compile(
    r"^(?:(?:hey|hi|genie|and|so|but) )*(?:do (?:you|u|they|we|i)|does|did|is|are|was|how|what|why"
    r"|where|when|who|has|any|tell)\b|\b(?:kya|kaisa|kaisi|kaise|kitn[aei]|kaun\w*)\b"
)
ASKS_POLITELY = re.compile(r"^(?:(?:hey|hi|genie|and|so|ok|okay) )*(?:can|could|may|will|would) ")
SAYS_NO = re.compile(
    r"\b(?:no|not|never|without|nahi|mat|bina|avoid|except|cancel|don't|dont|can't|cant|free)\b"
)
NO_THEN = re.compile(r"^\s*(?:no|nahi|nah)\s*[,.!]\s*")  # "no, the masala dosa"
ELSEWHERE = re.compile(
    r"\b(?:show|find|search|look\w*|list|browse|see|compare|others?|another|else|elsewhere"
    r"|different|instead|more|again|options?|choices|which|similar|restaurants?|dikh\w*|bata\w*"
    r"|dekh\w*|dhoond\w*|dhund\w*|doosr\w*|dusr\w*|alag|aur (?:kahin|koi|kuch|jagah)"
    r"|(?:kahin|kisi|koi|kuch) aur)\b"
    r"|दिखा|बता|देख|ढूंढ|दूसर|अलग|और (?:कहीं|कोई|कुछ|जगह)|(?:कहीं|किसी) (?:और|aur)"
)
CITY = re.compile(rf"\b(?:{'|'.join(CITY_POINTS)}|bangalore|bombay|madras)\b", re.I)
# "The normal one": the dish without the extra word, and not the Mysore one.
NORMAL = set("normal plain simple ordinary sada saada sadi saadi sade".split())
NORMAL |= set("नॉर्मल नार्मल प्लेन सिंपल सादा सादी सादे".split())
# Beside them: "no, I mean the normal one"
NOT = {"no", "not", "nahi", "nah", "nope", "mat", "without", "matlab", "mean", "meant"}
NO_FIRST = re.compile(r"^\s*(?:no|nahi|nah|nope)\b[\s,.!]*")
POINTS_AT_IT = re.compile(r"\b(?:the|that|this|one|wal[aei]|yeh|ye|woh|wo|wahi|wohi)\b")


def named_on_list(text: str, shown: list[Shown], menu: MenuNames) -> Named | None:
    """None: no dish of the list is named, or they want to look further."""
    text = NO_THEN.sub("", same_spelling(text.replace("’", "'")).casefold())
    text = re.sub(r"\bchaar\b", "char", text)  # four, and no typo of "chaat"
    if not shown or looks_further(text):
        return None
    asked, meant = read(text, menu), dishes_meant(text, shown, menu, is_short=True)
    if not asked.mentions or asked.refused:
        return None
    is_a_kind = False  # "chicken" can be a wish. "The chicken one" is on the list
    if all(is_only_a_kind(one.words, menu) for one in asked.mentions):
        is_a_kind = not POINTS_AT_IT.search(plain_words(text))
    if is_a_kind and any(one.words == {"veg"} for one in asked.mentions):
        return None  # a diet
    is_open = not meant.clear
    chosen = [dish for dish in shown if dish.dish_id in (meant.open if is_open else meant.clear)]
    chosen = [dish for dish in chosen if any(fits(one.words, dish) for one in asked.mentions)]
    sizes = SIZES & asked.others
    if sizes and any(size_of(dish.name) not in sizes for dish in chosen):
        return None  # "a large one" is not the regular one on the list
    is_exact = all(any(one.words == {*words_of(d.name)} for one in asked.mentions) for d in chosen)
    if not chosen or not is_exact and says_another_word(text, chosen, asked.others):
        return None
    known = only_known_words(text, chosen, menu)
    if known is None or is_a_kind and not known:
        return None
    is_one = len(asked.mentions) == 1 and (is_open or len(chosen) == 1)
    return Named(tuple(dish.dish_id for dish in chosen), is_open, known and is_one)


def says_another_word(text: str, chosen: list[Shown], words: frozenset[str]) -> bool:
    """A word for the dish that its name doesn't have: "normal masala dosa", "veg masala dosa"."""
    has_veg = all("veg" in words_of(dish.name) for dish in chosen)
    return bool(NORMAL & {*plain_words(text).split()}) or "veg" in words and not has_veg


def normal_one(text: str, name: str, menu: MenuNames) -> str | None:
    """ "No, the normal one", when the total of a Mysore Masala Dosa is on the screen: they want
    the Masala Dosa. `name` is the dish of that total. None: they say something else."""
    normal = [one for one in menu.dishes if is_inside(one, name)]
    if not normal:
        return None
    normal = max(normal, key=len)
    text = same_spelling(text.replace("’", "'")).casefold()
    rest = re.sub(r"\binstead\b", "", NO_FIRST.sub("", text))
    rest = re.sub(r"\bwal[aei] (?=nahi|mat)", "", rest)  # "mysore wala nahi" is "not the mysore"
    if "?" in text or ELSEWHERE.search(plain_words(rest)) or CITY.search(rest):
        return None
    asked, whole = read(rest, menu), {*words_of(name)}
    if asked.places or any(not one.words <= {*words_of(normal)} for one in asked.mentions):
        return None
    if any(not words <= whole or words <= {*words_of(normal)} for words in asked.refused):
        return None  # they don't want that one either
    said = {*plain_words(rest).split()}
    dishes = vocabulary(menu)[0]
    tokens = tokens_of(rest, menu)
    if any(raw not in KNOWN | NORMAL | NOT and word not in dishes for raw, word in tokens):
        return None
    names_it = any(one.words == {*words_of(normal)} for one in asked.mentions)
    says_no_first = NO_FIRST.match(text) is not None
    return normal if said & NORMAL or asked.refused or says_no_first and names_it else None


def looks_further(text: str) -> bool:
    words = plain_words(text)
    if "?" in text and not ASKS_POLITELY.search(words):
        return True
    return bool(
        QUESTION.search(words)
        or SAYS_NO.search(words)
        or ELSEWHERE.search(words)
        or CITY.search(words)
        or wants_more(text)
        or compares(text)
        or names_swap(text)
        or asks_to_remove(text)
        or price_said(text)
        or minutes_said(text)
    )


def is_only_a_kind(words: frozenset[str], menu: MenuNames) -> bool:
    is_whole = words in {frozenset(words_of(name)) for name in menu.dishes}
    return not is_whole and words <= NO_NAME_ALONE


def fits(words: frozenset[str], dish: Shown) -> bool:
    return words <= {*words_of(dish.name)}


def only_known_words(text: str, chosen: list[Shown], menu: MenuNames) -> bool | None:
    """True: the message only chooses. False: it says something else too. None: it has another
    price or another restaurant than these dishes."""
    dishes, places, _ = vocabulary(menu)
    tokens = tokens_of(text, menu)
    take_out_places(tokens, menu)
    here = {word for dish in chosen for word in dish.place.casefold().split()}
    prices = {dish.price for dish in chosen}
    is_known = True
    for raw, word in tokens:
        if raw in KNOWN or word in dishes or raw in ("|", "?") or number_in(raw):
            continue
        if raw.isdecimal():
            if int(raw) in prices or raw in here:
                continue
            return None
        if word in places:
            if word in here:
                continue
            return None
        is_known = False
    return is_known
