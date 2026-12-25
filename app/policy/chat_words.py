"""What our code reads from a chat message by itself. Pure rules: no database and no AI.

These answers can place an order or move a limit, so an AI never decides them. When a message is
not clear, the answer is "no" or None, and the person is asked again.
"""

import re

# Is it a clear yes?

YES = (
    "yes|yeah|yep|yup|ok|okay|sure|confirm|confirmed|go ahead"
    "|(?:place|confirm) (?:it|the order|my order|this order)|order it|do it"
    "|haan|han|haa|ji|theek hai|thik hai|theek he|kar do|order kar do"
    "|हाँ|हां|जी|ठीक है|कर दो"
)
# May stand beside a yes, and changes nothing about it.
POLITE = "please|pls|thanks|thank you|now|genie|👍"

ONLY_YES = re.compile(rf"(?:(?:{YES}|{POLITE})(?: |$))+")
HAS_YES = re.compile(rf"(?:^| )(?:{YES})(?: |$)")
MAX_YES_LENGTH = 60


def is_clear_yes(text: str) -> bool:
    """True only when the whole message is a yes. One other word, or a "?", makes it something
    else: "yes but make it two" is a change."""
    if len(text) > MAX_YES_LENGTH:
        return False
    words = " ".join(re.sub(r"[.,!]", " ", text).casefold().split())
    return bool(ONLY_YES.fullmatch(words) and HAS_YES.search(words))


# Which budget did the person name?

MIN_BUDGET, MAX_BUDGET = 10, 100_000

AMOUNT = r"(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)"
LIMIT_BEFORE = (
    r"\b(?:up ?to|under|below|within|less than|no more than|not more than|max(?:imum)?"
    r"|(?:don't|dont|do not|not) (?:go )?(?:over|above)|budget(?: is| of|:)?)\s*"
)
FINE_AFTER = r"\s*(?:rupees|rs\.?)?\s+is\s+(?:also\s+)?(?:fine|ok|okay|alright|good)\b"
# What follows a number that is not an amount of money for the whole order.
OTHER_UNIT = re.compile(
    r"\s*(?:min|hour|hr|km|k\b|cal|kcal|people|person|gram|g\b|ml|star|%|each|per|a dish|a person"
    r"|(?:rupees|rs\.?)\s+(?:each|per|a dish|a person))"
)
NAMED = re.compile(rf"{LIMIT_BEFORE}{AMOUNT}")
FINE = re.compile(rf"(?P<before>\S+\s+)?{AMOUNT}{FINE_AFTER}")
ANSWER = re.compile(rf"(?:(?:change|make|set|raise) it (?:to )?)?{AMOUNT}(?: rupees)?(?: please)?")
UNCLEAR = re.compile(r"\b(?:or|between|around|about|roughly|not under|not below|not within)\b|\?")
NOT_A_LIMIT = re.compile(r"(?:over|above|than|to|around|about|and|or|under|below)\s+")


def read_budget(text: str, was_asked: bool = False) -> int | None:
    """The amount, when the person clearly names one limit for the order. Otherwise None.

    `was_asked`: our last message asked about the budget, so "500" alone is an answer.
    """
    text = text.casefold().replace("’", "'").strip()
    if UNCLEAR.search(text):
        return None
    found = [match for match in NAMED.finditer(text)]
    found += [
        match for match in FINE.finditer(text) if not NOT_A_LIMIT.fullmatch(match["before"] or "")
    ]
    amounts = {
        match.group(match.lastindex)
        for match in found
        if not OTHER_UNIT.match(text, match.end(match.lastindex))
    }
    if not amounts and was_asked and (answer := ANSWER.fullmatch(text.rstrip(".!"))):
        amounts = {answer.group(1)}
    if len(amounts) != 1:
        return None
    number = amounts.pop().replace(",", "")
    if not number.isdecimal() or not MIN_BUDGET <= int(number) <= MAX_BUDGET:
        return None
    return int(number)


# Which of the dishes that we showed?

ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3}
ORDINALS |= {"fourth": 4, "4th": 4, "fifth": 5, "5th": 5}
CHOICE = re.compile(
    rf"(?<!one )\b(?P<word>{'|'.join(ORDINALS)}|last)\b"
    r"|(?:\b(?:option|number|no\.)\s*|#)(?P<digit>\d)\b"
)


def chosen_number(text: str, shown: int) -> int | None:
    """ "the second one" is 2. None when it isn't clear, or when we showed fewer dishes."""
    numbers = set()
    for match in CHOICE.finditer(text.casefold()):
        word = match["word"]
        numbers.add(int(match["digit"]) if word is None else ORDINALS.get(word, shown))
    if len(numbers) != 1:
        return None
    number = numbers.pop()
    return number if 1 <= number <= shown else None


# How does the person want to choose?

ANYTHING = re.compile(
    r"(?:(?:anything|whatever|any)(?: is| works)?(?: (?:fine|ok|okay|good))?"
    r"|(?:i )?(?:don't|dont|do not) (?:mind|care|know)|no preference|no idea|kuch bhi|koi bhi)"
    r"(?: (?:for me|please|chalega|theek hai))*"
)
YOU_CHOOSE = re.compile(
    r"(?:(?:ok|okay|please|genie) )*(?:you (?:choose|pick|decide|select)|surprise me"
    r"|(?:choose|pick|decide) for me|(?:aap|tum|tu) (?:hi )?(?:choose|decide) kar(?:o| do| lo)?)"
    r"(?: (?:for me|please|one|genie))*"
)
DIET = re.compile(r"\b(?:jain|(?:pure |non[ -]?)?veg(?:etarian)?|eggetarian)\b")


MILDLY_SPICY = re.compile(
    r"(?<!not )(?<!less )\b(?:mildly|mild|slightly|a little|little|medium|thoda|thodi) spicy\b"
)


# A follow-up changes the list that is on the screen. "less than 200" is only a price.
MORE = re.compile(
    r"\b(?:not|none of) (?:these|those|them|this|that)\b|\b(?:something|anything) else\b"
    r"|\b(?:show|give) (?:me )?more\b|\bmore options\b|\bother (?:ones|dishes|options)\b"
    r"|\baur dikhao\b"
)
NARROWS = re.compile(
    r"\b(?:cheaper|milder|spicier|hotter|faster|quicker|same|ones|(?:less|more)(?! than)"
    r"|make (?:it|them)|(?:of|from) (?:these|those|them|there)"
    r"|kam (?=teekh|tikh|spic|mirch)|sasta|saste|sasti|wala|wale|wali)"
)
SWEET = re.compile(r"(?<!not )\b(?:sweets?|desserts?|meeth[aei]|mithai)\b")
SPICE = re.compile(r"\b(?:spic|mild|teekh|tikh|mirch)")


def plain_words(text: str) -> str:
    return " ".join(re.sub(r"[.,!]", " ", text.replace("’", "'")).casefold().split())


def means_anything(text: str) -> bool:
    """ "Anything is fine", as an answer to our question. Not "anything spicy"."""
    return bool(ANYTHING.fullmatch(plain_words(text)))


def lets_us_choose(text: str) -> bool:
    """ "You choose": they take our first pick."""
    return bool(YOU_CHOOSE.fullmatch(plain_words(text)))


def means_mildly_spicy(text: str) -> bool:
    """ "Mild spicy" is spice 2 to 3, and not "mild". An AI mixes these up easily."""
    return bool(MILDLY_SPICY.search(plain_words(text)))


def wants_more(text: str) -> bool:
    """ "Not these" and "show more": the same wish, with other dishes."""
    return bool(MORE.search(plain_words(text)))


def narrows(text: str) -> bool:
    """ "Cheaper", "less spicy", "South Indian ones": a change of the last search."""
    return bool(NARROWS.search(plain_words(text)))


def names_sweet(text: str) -> bool:
    return bool(SWEET.search(plain_words(text)))


def names_spice(text: str) -> bool:
    return bool(SPICE.search(plain_words(text)))


def names_diet(text: str) -> bool:
    """ "A light Jain lunch" says enough to search. The saved diet is what really counts."""
    return bool(DIET.search(text.casefold()))


# "Jain" in a message. The words between "not" and "Jain" may only be small ones, so that "not
# spicy Jain food" still asks for Jain food.
JAIN = re.compile(r"\b(?:jain|जैन)\b")
NOT_JAIN = re.compile(
    r"\b(?:not|non|no|without|isn't|aren't|don't|dont|doesn't|needn't)[ -]+"
    r"(?:(?:a|an|any|the|strictly|really|necessarily|only|just|be|want|need|eat|have to be|to be"
    r"|looking for) )*jain\b"
    r"|\bjain(?: (?:food|khana))? (?:nahi|nahin|nhi)\b"
)


def asks_for_jain(text: str) -> bool:
    """True when "Jain" is in the message, and not only as "not Jain"."""
    words = " ".join(text.replace("’", "'").casefold().split())
    return bool(JAIN.search(NOT_JAIN.sub("", words)))
