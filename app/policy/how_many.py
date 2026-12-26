"""How many of a dish did the person say? Pure rules: no database and no AI.

An AI can take the polite "do" of "order kar do" for the number 2, also one message later. So its
number counts only when it is here. "Do masala dosa" is two. "Masala dosa do", "masala dosa order
kar do" and "masala dosa" have no number, and that means one.
"""

import re

from pydantic import BaseModel

from app.policy.chat_words import MOST_OF_ONE_DISH, NUMBERS, plain_words
from app.policy.dish_names import (
    SIZES,
    MenuNames,
    Shown,
    dishes_meant,
    read,
    take_out_places,
    tokens_of,
    vocabulary,
    words_of,
)
from app.policy.hinglish import same_spelling
from app.policy.hinglish_rules import VERBS, is_two
from app.policy.numbers import NUMBERS as HINDI_NUMBERS
from app.policy.numbers import with_digits


class Count(BaseModel):
    number: int
    dish: list[str] = []  # the words of the dish that it counts. []: it stands alone


NUMBER_WORDS = {word: number for number, word in enumerate(NUMBERS, 1)} | HINDI_NUMBERS
NUMBER_WORDS |= {"a": 1, "an": 1, "couple": 2, "pair": 2, "double": 2, "dozen": 12}
JUST_ONE = {"a", "an", "one"}  # only with a dish behind it: "the first one" counts nothing

UNITS = set("plate plates piece pieces pcs portion portions serving servings x".split())
# With one of these beside it, a number is a price, a time, a place on the list or a rating.
NOT_BEHIND = set("₹ rs under below above over spice level option number no rating rated".split())
NOT_BEFORE = set(
    "rs rupees rupee rupaye rupay min mins hour hours ghanta ghante baje am pm km star stars"
    " people person persons log logon number no wala wali tak ke se / %".split()
)
AND = {"aur", "and"}
# English: "do you have dosa", "do send it"
ENGLISH_DO = set("you we i they not it this that send add bring get have".split())
NEAR = 3  # "do teekhe wale dosa"


def counts_in(text: str, menu: MenuNames) -> list[Count]:
    words = re.sub(r"\d+[.,]\d+", " | ", with_digits(same_spelling(text).casefold()))
    tokens = tokens_of(words, menu)
    take_out_places(tokens, menu)  # "Chaat Hub 1" has no number for a dish
    raw = [word for word, _ in tokens]
    names = vocabulary(menu)[0] - SIZES
    # A number is no dish, also when it looks like a typo of one.
    dishes = [word if word in names and not number_in(one) else None for one, word in tokens]
    counts = []
    for place, word in enumerate(raw):
        number = number_in(word)
        if not number or is_something_else(raw, place):
            continue
        behind, before = dish_behind(raw, dishes, place), dish_before(raw, dishes, place)
        if word in JUST_ONE and not behind:
            continue
        # As a microphone can write "kar do"
        if word == "2" and at(raw, place - 1) in VERBS and not behind:
            if at(raw, place + 1) not in UNITS:
                continue
        counts.append(Count(number=number, dish=[*before, *behind]))
    return counts


def number_in(word: str) -> int | None:
    """ "2", "x2", "2x", "two" and "do"."""
    digits = re.fullmatch(r"x?(\d{1,2})x?", word)
    number = int(digits[1]) if digits else NUMBER_WORDS.get(word, 0)
    return number if 1 <= number <= MOST_OF_ONE_DISH else None


def is_something_else(raw: list[str], place: int) -> bool:
    before, after = at(raw, place - 1), at(raw, place + 1)
    if before in NOT_BEHIND or after in NOT_BEFORE or raw[place + 1 : place + 3] == ["of", "us"]:
        return True
    return raw[place] == "do" and (after in ENGLISH_DO or not is_two(raw, place))


def at(raw: list[str], place: int) -> str:
    return raw[place] if 0 <= place < len(raw) else ""


def dish_behind(raw: list[str], dishes: list[str | None], place: int) -> list[str]:
    """The masala dosa of "do plate masala dosa". Not the idli of "dosa 2 aur idli"."""
    start = place + 1
    if at(raw, start) in AND and dish_before(raw, dishes, place):
        return []
    while start < len(raw) and not dishes[start]:
        is_end = number_in(raw[start]) or raw[start] in VERBS or not re.match(r"\w", raw[start])
        if is_end or start - place >= NEAR:
            return []
        start += 1
    end = start
    while end < len(raw) and dishes[end]:
        end += 1
    return [word for word in dishes[start:end] if word]


def dish_before(raw: list[str], dishes: list[str | None], place: int) -> list[str]:
    """The masala dosa of "masala dosa 2" and "masala dosa x 2"."""
    end = place - 1 if at(raw, place - 1) in UNITS else place
    start = end
    while start > 0 and dishes[start - 1]:
        start -= 1
    return [word for word in dishes[start:end] if word]


def counts_for(counts: list[Count], name: str) -> list[Count]:
    """The numbers that can be meant for this dish. Empty: they said none, so it is one."""
    shared = [len({*one.dish} & {*words_of(name)}) for one in counts]
    most = max(shared, default=0)
    return [
        one
        for one, words in zip(counts, shared, strict=True)
        if not one.dish or (words and words == most)
    ]


def without_dish(counts: list[Count], name: str) -> list[Count]:
    """The dish is in the cart now, so its number is used up."""
    return [one for one in counts if one.dish and not {*one.dish} & {*words_of(name)}]


def still_counting(
    earlier: list[Count], text: str, new: list[Count], menu: MenuNames, shown: list[Shown]
) -> list[Count]:
    """ "Do masala dosa" and then "the first one" is still two. But "masala dosa order kar do" is a
    new wish, and has no number."""
    asked = read(text, menu)
    is_choice = bool(dishes_meant(text, shown, menu).clear)

    def ends(old: Count) -> bool:
        if any(not one.dish or not old.dish or {*one.dish} & {*old.dish} for one in new):
            return True  # they say another number now
        for mention in asked.mentions:
            if old.dish and not mention.words & {*old.dish}:
                continue
            says_more = mention.words != {*old.dish} or asked.places
            if not (is_choice and says_more):
                return True
        return False

    return [one for one in earlier if not ends(one)]


MORE = re.compile(
    r"\b(?:more|another|again|extra|also|too|same|repeat|add|aur|bhi|dobara|phir se|daal|dal)\b"
)


def adds_to_it(text: str) -> bool:
    """ "Another dosa", "dosa bhi". Not in "dosa order kar do", which can mean the one in the
    cart."""
    return bool(MORE.search(plain_words(text)))
