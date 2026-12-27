"""Which dish does a message name? Pure rules: no database and no AI.

Genie adds a dish at once only when the message names it, or picks it from the list on the screen.
An AI often says "they named it" for "whatever they recommend", so it never decides this. When it
is not clear, the answer here is no, and the person chooses.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache

from app.policy.allergy_words import by_sound
from app.policy.chat_words import (
    HINDI_ORDINALS,
    ORDINALS,
    chosen_numbers,
    lets_us_choose,
    price_said,
)
from app.policy.food_rules import is_typo
from app.policy.hindi_names import HINDI_NAMES
from app.policy.hinglish import same_spelling


@dataclass(frozen=True)
class MenuNames:
    """All dish names without their size, and all restaurant names."""

    dishes: tuple[str, ...]
    places: tuple[str, ...]


@dataclass(frozen=True)
class Shown:
    """A dish on the list that the person sees."""

    dish_id: str
    name: str
    place: str
    price: int
    spice: int


@dataclass(frozen=True)
class Meant:
    clear: frozenset[str]  # ids of the dishes that can be added
    open: frozenset[str]  # two or more of these fit the same words: ask which one


# Words

SIZES = {"regular", "large", "combo", "special"}
# Alone, these say what is in a dish or what kind it is: "something with paneer" names no dish.
NO_NAME_ALONE = set(
    "aloo bowl butter chaat chettinad chicken chilli chocolate coastal crab curry dal dum egg fish"
    " fried fruit fry grilled hyderabadi jeera lemon masala millet mutton mysore pani paneer peanut"
    " prawn quinoa rice roll sprouts tikka veg".split()
)
OTHER_SPELLINGS = {
    **dict.fromkeys(("anda", "ande"), "egg"),
    **dict.fromkeys(("chawal", "chaval"), "rice"),
    **dict.fromkeys(("murg", "murgh", "murgi"), "chicken"),
    **dict.fromkeys(("machli", "machhli", "macchi"), "fish"),
    **dict.fromkeys(("jhinga", "prawns"), "prawn"),
    **dict.fromkeys(("moongphali", "groundnut"), "peanut"),
    **dict.fromkeys(("karahi", "karhai"), "kadai"),
    **dict.fromkeys(("szechwan", "szechuan", "schezuan"), "schezwan"),
    "dose": "dosa",
    "pau": "pav",
}
# One letter away from a word on the menu, and something else.
NO_TYPO = set(
    "better bhaari bhari bitter button carry carried chart cheat child chill chilly chose drawn"
    " friend friends halka halki hurry katha melon teekha teekhi tikha tikhi tried whole".split()
)
# The restaurants' words in Hindi letters. Those of the dishes come from HINDI_NAMES.
PLACES_IN_HINDI = {
    **{"कोस्टल": "coastal", "देसी": "desi", "ड्रैगन": "dragon", "ग्रीन": "green", "ग्रिल": "grill"},
    **{"रॉयल": "royal", "स्पाइस": "spice", "स्वीट": "sweet", "तड़का": "tadka", "टिफिन": "tiffin"},
    **{"अर्बन": "urban", "कैफे": "cafe", "कॉर्नर": "corner", "दरबार": "darbar", "हब": "hub"},
    **{"एक्सप्रेस": "express", "हाउस": "house", "जंक्शन": "junction", "किचन": "kitchen"},
    "पॉइंट": "point",
}

SMALL = {"the", "a", "an", "any", "that", "this", "my", "more"}
NOT_BEFORE = {"no", "not", "without", "bina", "avoid", "except", "dont", "don't", "never"}
NOT_BEFORE |= {"instead", "swap", "replace"}  # "instead of the dosa", "swap the dosa for"
NOT_AFTER = re.compile(
    r"(?:(?:se )?nahi|mat|free|allergy|se allergy|ki jagah|ke badle|ke bajaye|hata\w*|nikal\w*)\b"
)
PUT_IN = {"do", "dena", "dijiye", "dein", "dijie"}  # "dal do" is "put it in", and no lentils

WORD = re.compile(r"[\w'\u0900-\u097f]+|[^\w\s-]")


def words_of(name: str) -> tuple[str, ...]:
    """ "Veg Thali (Coastal) (Large)" is "veg thali"."""
    return tuple(name.partition(" (")[0].casefold().split())


def size_of(name: str) -> str:
    return next((size for size in SIZES if f"({size})" in name.casefold()), "")


def hindi_sound(word: str) -> str:
    """The same for "भटूरे" and "भटुरे": without the dot, and with short vowels."""
    word = word.replace("\u093c", "")
    for dotted, plain in (("\u095c", "\u0921"), ("\u095d", "\u0922"), ("\u095b", "\u091c")):
        word = word.replace(dotted, plain)
    return word.translate(str.maketrans("ीूँ", "िुं"))


def words_in_hindi() -> dict[str, str]:
    """ "डोसा" is "dosa"."""
    pairs = [
        pair
        for name, hindi in HINDI_NAMES.items()
        for pair in zip(hindi.split(), words_of(name), strict=True)
    ]
    return {hindi_sound(hindi): word for hindi, word in (*pairs, *PLACES_IN_HINDI.items())}


IN_HINDI = words_in_hindi()


def sound(word: str) -> str:
    return by_sound(word).replace("w", "v").replace("y", "i").replace("chh", "ch")


def nearest(typed: str, known: frozenset[str]) -> str | None:
    """The word with the same sound, or else one with a single wrong letter. In short words only
    two letters that changed places: "nice" is not "rice"."""
    heard = sound(typed)
    for word in sorted(known):
        if sound(word) == heard:
            return word
    for word in sorted(known):
        pairs = ((typed, word), (heard, sound(word)))
        if any(min(map(len, pair)) >= 5 and is_typo(*pair) for pair in pairs):
            return word
        if sorted(typed) == sorted(word) and is_typo(typed, word):
            return word
    return None


# Reading a message


@dataclass(frozen=True)
class Mention:
    words: frozenset[str]  # one dish: all of its words stand together
    number: int | None  # "the second dosa"


@dataclass(frozen=True)
class Read:
    mentions: tuple[Mention, ...]
    places: tuple[tuple[str, str], ...]  # ("dosa junction", "7"). No number: ""
    others: frozenset[str]  # all words that are not part of a restaurant's name
    refused: tuple[frozenset[str], ...] = ()  # "not the masala dosa": they said no to these


def known_word(token: str, known: frozenset[str]) -> str | None:
    """The word on the menu that is meant. None: it is another word."""
    if token in known:
        return token
    if word := OTHER_SPELLINGS.get(token):
        return word
    if re.search(r"[\u0900-\u097f]", token):
        heard = hindi_sound(token)
        near = (IN_HINDI[one] for one in IN_HINDI if is_typo(heard, one))
        return IN_HINDI.get(heard) or next(near, None)
    if token in NO_TYPO or len(token) < 3:
        return None
    for one in (token, token.removesuffix("s")):
        if one in known:
            return one
    return nearest(token.removesuffix("s"), known)


@lru_cache(8)
def vocabulary(menu: MenuNames) -> tuple[frozenset[str], frozenset[str], dict[str, tuple]]:
    """The words of the dishes, those of the restaurants, and the names people write together."""
    dishes = frozenset(word for name in menu.dishes for word in words_of(name)) | SIZES
    places = frozenset(word for name in menu.places for word in base_place(name).split())
    joined = {sound("".join(words_of(name))): words_of(name) for name in menu.dishes}
    return dishes, places, joined


def base_place(name: str) -> str:
    """ "Dosa Junction 7" is "dosa junction"."""
    return re.sub(r"\s*\d+$", "", name.casefold())


def place_number(name: str) -> str:
    found = re.search(r"\d+$", name)
    return found[0] if found else ""


def tokens_of(text: str, menu: MenuNames) -> list[tuple[str, str | None]]:
    """Each word as it was written, and the word on the menu that it means."""
    dishes, places, joined = vocabulary(menu)
    raw = WORD.findall(same_spelling(text.replace("’", "'")).casefold())
    tokens = []
    at = 0
    while at < len(raw):
        token, after = raw[at], raw[at + 1] if at + 1 < len(raw) else ""
        if token in ("dal", "daal", "डाल") and after in PUT_IN:
            tokens.append((token, None))
        elif token in ("non", "not") and after == "veg":  # it is no part of "veg biryani"
            tokens.append(("nonveg", None))
            at += 1
        elif (pair := f"{token}{after}") in dishes and token not in dishes:  # "ras malai"
            tokens.append((pair, pair))
            at += 1
        elif len(token) > 5 and token not in dishes and (whole := joined.get(sound(token))):
            tokens += [(word, word) for word in whole]  # "panipuri"
        else:
            tokens.append((token, known_word(token, dishes) or known_word(token, places)))
        at += 1
    return tokens


@lru_cache(64)
def read(text: str, menu: MenuNames) -> Read:
    dishes = vocabulary(menu)[0]
    tokens = tokens_of(text, menu)
    # A restaurant's name goes first: the "Dosa" of Dosa Junction 7 is no dish.
    places = take_out_places(tokens, menu)
    mentions, refused, run, start = [], [], [], 0
    for place, (_, word) in enumerate([*tokens, ("|", None)]):
        if word in dishes:
            start = place if not run else start
            run.append(word)
            continue
        dish = [one for one in run if one not in SIZES]
        if dish and is_refused([token for token, _ in tokens], start, place):
            refused.append(frozenset(dish))
        elif dish:
            number = number_before(tokens, start)
            mentions += [Mention(one, number) for one in split_run(tuple(dish), menu)]
        run = []
    others = frozenset(word or raw for raw, word in tokens)
    return Read(tuple(mentions), tuple(places), others, tuple(refused))


def take_out_places(tokens: list[tuple[str, str | None]], menu: MenuNames) -> list[tuple]:
    """Puts a "|" in the place of each restaurant, and returns those that they didn't refuse."""
    names, places, at = {base_place(name) for name in menu.places}, [], 0
    while at + 1 < len(tokens):
        name = f"{tokens[at][1]} {tokens[at + 1][1]}"
        if name in names:
            end = at + 2
            number = tokens[end][0] if end < len(tokens) and tokens[end][0].isdecimal() else ""
            end += bool(number)
            if not is_refused([token for token, _ in tokens], at, end):
                places.append((name, number))
            tokens[at:end] = [("|", None)]
        at += 1
    return places


def is_only_refused(text: str, food: str, menu: MenuNames) -> bool:
    """ "No paneer, show me something else": the message names this food only to say no to it. An
    AI may still send it as the dish that they want."""
    words, asked = {word for _, word in tokens_of(food, menu)}, read(text, menu)
    return words in asked.refused and not any(words & one.words for one in asked.mentions)


def is_refused(tokens: list[str], start: int, end: int) -> bool:
    """ "Not the masala dosa", "masala dosa nahi", "instead of masala dosa"."""
    before = start - 1
    while before >= 0 and tokens[before] in SMALL | {"of", "place", "in", "from", "at"}:
        before -= 1
    is_before = before >= 0 and tokens[before] in NOT_BEFORE
    return is_before or bool(NOT_AFTER.match(" ".join(tokens[end : end + 2])))


def number_before(tokens: list[tuple[str, str | None]], start: int) -> int | None:
    word = tokens[start - 1][0] if start else ""
    return ORDINALS.get(word) or HINDI_ORDINALS.get(word)


def split_run(run: tuple[str, ...], menu: MenuNames) -> list[frozenset[str]]:
    """ "Masala dosa gulab jamun" is two dishes. Words that fit no dish together, such as "paneer
    dosa", stay one mention: it is no dish on the menu, and never half of another."""
    names = [frozenset(words_of(name)) for name in menu.dishes]
    if any(name.issuperset(run) for name in names):
        return [frozenset(run)]
    if "veg" in run and len(run) > 1:  # "a veg masala dosa"
        return split_run(tuple(word for word in run if word != "veg"), menu)
    return whole_names(run, set(names)) or [frozenset(run)]


def whole_names(run: tuple[str, ...], names: set[frozenset[str]]) -> list[frozenset[str]]:
    for end in range(len(run), 0, -1):
        first = frozenset(run[:end])
        if first in names:
            if end == len(run):
                return [first]
            if rest := whole_names(run[end:], names):
                return [first, *rest]
    return []


# Is this dish named?


def is_named(text: str, name: str, menu: MenuNames, here: Iterable[str] = ()) -> bool:
    """The message has the whole name, or words that only this dish has. `here`: the dishes of the
    restaurant, when the message is about one. Then only those count."""
    wanted = frozenset(words_of(name))
    whole = {frozenset(words_of(one)) for one in menu.dishes}
    around = {frozenset(words_of(one)) for one in here} or whole
    for mention in read(text, menu).mentions:
        words = mention.words
        if words in whole:
            fits = {words}
        elif words <= NO_NAME_ALONE:
            continue
        else:
            fits = {one for one in around if words <= one}
        if fits == {wanted}:
            return True
    return False


def whole_names_in(text: str, menu: MenuNames) -> list[str]:
    """The dishes that the message names with their whole name."""
    mentioned = [one.words for one in read(text, menu).mentions]
    return [name for name in menu.dishes if frozenset(words_of(name)) in mentioned]


def is_inside(name: str, longer: str) -> bool:
    """ "Masala Dosa" is inside "Mysore Masala Dosa", and is another dish."""
    return {*words_of(name)} < {*words_of(longer)}


def names_place(text: str, place: str, menu: MenuNames) -> bool:
    return any(
        name == base_place(place) and number in ("", place_number(place))
        for name, number in read(text, menu).places
    )


def other_place(text: str, place: str, menu: MenuNames) -> str | None:
    """The restaurant that the message names, when it is not this one."""
    places = read(text, menu).places
    if not places or names_place(text, place, menu):
        return None
    name, number = places[0]
    known = [
        one for one in menu.places if base_place(one) == name and number in ("", place_number(one))
    ]
    return known[0] if len(known) == 1 else f"{name} {number}".strip().title()


# Which of the dishes on the screen?

BOTH = re.compile(r"\b(?:both|dono|donon)\b")
ALL = re.compile(
    r"\b(?:all (?:of (?:them|these|those)|three|3)|add (?:them )?all|(?:each|one) of each"
    r"|teeno|teenon|sabhi|saare|sab (?=add|de|dal|mangwa|manga|order|kar))\b"
)
CHEAPEST = re.compile(r"\b(?:cheap(?:er|est)|least expensive|less expensive|sast[aie])\b")
MILDEST = re.compile(r"\b(?:less spicy|least spicy|mild(?:er|est)?|kam (?:teekh|tikh|mirch)\w*)\b")
SPICIEST = re.compile(
    r"\b(?:spicier|spiciest|(?:more|most) spicy|hott(?:er|est)|(?:zyada|sabse) (?:teekh|tikh)\w*)\b"
)


SPICE_LEVEL = re.compile(r"\bspice (?:level )?(\d)\b")


def dishes_meant(text: str, shown: list[Shown], menu: MenuNames, is_short: bool = False) -> Meant:
    """ "Add dosa" means a dish on the list only when one fits. When more fit, we never guess.
    `is_short`: see fitting()."""
    if shown and lets_us_choose(text):
        return meant([shown[0]], [])
    words, asked = same_spelling(text).casefold(), read(text, menu)
    if BOTH.search(words) or ALL.search(words):
        groups = [fitting(one, shown, menu, is_short) for one in asked.mentions] or [shown]
        every = [dish for group in groups for dish in group]
        if BOTH.search(words) and len(every) != 2:
            return meant([], every)
        return meant(every, [])

    clear, unclear = [], []
    numbers = chosen_numbers(text, len(shown))
    numbered = [shown[number - 1] for number in sorted(numbers)]
    for one in asked.mentions:
        fits = narrow(fitting(one, shown, menu, is_short), words, asked)
        if one.number:  # "the second dosa": the second on the list, or the second dosa on it?
            could_be = {*fits[one.number - 1 : one.number], *(d for d in numbered if d in fits)}
            numbered = []
            fits = list(could_be) if len(could_be) == 1 else fits
        elif any(dish in fits for dish in numbered):
            continue  # "the second one, the dosa"
        (clear if len(fits) == 1 else unclear).extend(fits)
    if numbered:
        clear += numbered
    elif not asked.mentions:
        fits = narrow(shown, words, asked)
        (clear if len(fits) == 1 else unclear).extend(fits)
    return meant(clear, unclear)


def meant(clear: list[Shown], unclear: list[Shown]) -> Meant:
    is_clear = frozenset(dish.dish_id for dish in clear)
    return Meant(is_clear, frozenset(dish.dish_id for dish in unclear) - is_clear)


def fitting(
    mention: Mention, shown: list[Shown], menu: MenuNames, is_short: bool = False
) -> list[Shown]:
    """A whole name means only that dish: "masala dosa" is not Mysore Masala Dosa. With `is_short`
    it can also be a short name for that one, when the list has no Masala Dosa."""
    if mention.words in {frozenset(words_of(name)) for name in menu.dishes}:
        exact = [dish for dish in shown if mention.words == {*words_of(dish.name)}]
        if exact or not is_short:
            return exact
    return [dish for dish in shown if mention.words <= {*words_of(dish.name)}]


def narrow(dishes: list[Shown], words: str, asked: Read) -> list[Shown]:
    """What else they said about it: the restaurant, the size, the price, "the cheaper one"."""
    if asked.places:  # a dish of another restaurant is not meant
        dishes = [
            dish
            for dish in dishes
            if (base_place(dish.place), place_number(dish.place)) in asked.places
            or (base_place(dish.place), "") in asked.places
        ]
    amounts = {int(one) for one in re.findall(r"\d{2,6}", " ".join(asked.others))}
    amounts -= {price_said(words)}  # "under 300" is no price of a dish
    spice = {int(one) for one in SPICE_LEVEL.findall(words)}
    for same in (
        [dish for dish in dishes if size_of(dish.name) in asked.others],
        [dish for dish in dishes if dish.price in amounts],
        [dish for dish in dishes if dish.spice in spice],
    ):
        kept = [dish for dish in dishes if dish in same]
        dishes = kept or dishes
    if dishes and CHEAPEST.search(words):
        dishes = [one for one in dishes if one.price == min(dish.price for dish in dishes)]
    if dishes and MILDEST.search(words):
        dishes = [one for one in dishes if one.spice == min(dish.spice for dish in dishes)]
    if dishes and SPICIEST.search(words):
        dishes = [one for one in dishes if one.spice == max(dish.spice for dish in dishes)]
    return dishes
