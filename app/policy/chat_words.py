"""What our code reads from a chat message by itself. Pure rules: no database and no AI.

These answers can place an order or move a limit, so an AI never decides them. When a message is
not clear, the answer is "no" or None, and the person is asked again.
"""

import re

from app.policy.food_rules import allergens_in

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


# "Make it two"

NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
MOST_OF_ONE_DISH = 50
MAKE_IT = re.compile(
    r"(?:(?:yes|yeah|ok|okay|no|but|and|actually|please|then|genie) )*"
    rf"make (?:it|that|them) (?P<number>\d{{1,2}}|{'|'.join(NUMBERS)})"
    r"(?: (?:please|now|then|instead|thanks|genie))*"
)
ONLY_ONE = re.compile(r"\b(?:just|only) (?:one|1|a single)\b|\b(?:one|1) (?:only|is enough)\b")


def read_quantity(text: str) -> int | None:
    """ "Make it two" is 2. Only when the whole message says this: "make the dosa two" names a
    dish, so it goes to the AI, which knows the cart."""
    match = MAKE_IT.fullmatch(plain_words(text))
    if match is None:
        return None
    word = match["number"]
    number = int(word) if word.isdecimal() else NUMBERS.index(word) + 1
    return number if 1 <= number <= MOST_OF_ONE_DISH else None


def number_in_words(number: int) -> str:
    return NUMBERS[number - 1] if number <= len(NUMBERS) else str(number)


def wants_only_one(text: str) -> bool:
    """ "Just one". An AI also sends 1 when the person named no number at all."""
    return bool(ONLY_ONE.search(plain_words(text)))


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
SWAP = re.compile(
    r"\b(?:swap|replace|exchange|switch|substitute|instead of|in place of|badal"
    r"|ki jagah|ke badle"
    r"|change (?:the|my|that|this|it))\b"
)
COMPARES = {
    "less_spicy": r"\b(?:less spicy|milder|not (?:so|as|that|too) spicy|kam (?:teekh|tikh|mirch))",
    "spicier": r"\b(?:spicier|more spicy|hotter|(?:zyada|jyada) (?:teekh|tikh|mirch))",
    "cheaper": r"\b(?:cheaper|less expensive|sasta|saste|sasti)\b",
}
VAGUE = re.compile(r"\b(?:something|anything|some other|another|kuch|koi)\b")
CLEARS = re.compile(r"\b(?:clear|empty|replace) (?:my |the )?cart\b|\bstart over\b")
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


def means_mild(text: str) -> bool:
    """ "Mild" has no lower end. An AI may send spice 2 to 2 for it."""
    return bool(re.search(r"(?<!not )\bmild\b(?! spicy)", plain_words(text)))


def wants_more(text: str) -> bool:
    """ "Not these" and "show more": the same wish, with other dishes."""
    return bool(MORE.search(plain_words(text)))


def narrows(text: str) -> bool:
    """ "Cheaper", "less spicy", "South Indian ones": a change of the last search."""
    return bool(NARROWS.search(plain_words(text)))


def names_swap(text: str) -> bool:
    return bool(SWAP.search(plain_words(text)))


def compares(text: str) -> list[str]:
    """ "Less spicy", "spicier" and "cheaper": what the new dish must be, next to the old one."""
    words = plain_words(text)
    return [name for name, pattern in COMPARES.items() if re.search(pattern, words)]


def leaves_it_open(text: str) -> bool:
    """ "Something less spicy" names no dish, so the person still has to pick one."""
    return bool(compares(text) or VAGUE.search(plain_words(text)))


def clears_the_cart(text: str) -> bool:
    """They said themselves that the food in the cart can go."""
    return bool(CLEARS.search(plain_words(text)))


def names_sweet(text: str) -> bool:
    return bool(SWEET.search(plain_words(text)))


def names_spice(text: str) -> bool:
    return bool(SPICE.search(plain_words(text)))


def names_diet(text: str) -> bool:
    """ "A light Jain lunch" says enough to search. The saved diet is what really counts."""
    return bool(DIET.search(text.casefold()))


# "I can eat peanuts now"

SAFE_AGAIN = (
    r"^(?:(?:genie|hey|ok|okay|actually|but|yes|no) )*(?:i|we) can (?:now )?(?:eat|have) (.+)",
    r"\b(?:not|no longer|never|n't) (?:really )?allergic to (.+)",
    r"\b(?:don't|dont|do not|no longer) have (?:a |an |any |the |my )*(.+?) allerg",
    r"\b(?:remove|delete|drop|forget|clear|ignore|cancel) (?:about )?(?:the |my |that )*(.+?)"
    r" allerg",
    r"\b(?:remove|delete|drop|take) (.+?) (?:from|off) (?:my |the )*allerg",
    r"(\S+(?: \S+)?) (?:is|are) (?:ok|okay|fine|alright|allowed) (?:now|again)\b",
)


def allergies_taken_back(text: str) -> list[str]:
    """The allergens that the person says are fine again. This removes nothing: it only decides
    that our code answers. Empty when another allergen is named too: that may be a new one."""
    words = plain_words(text)
    matches = [match for pattern in SAFE_AGAIN if (match := re.search(pattern, words))]
    named = {one for match in matches for one in allergens_in(match.group(1))}
    if " but " in words or allergens_in(words) != named:
        return []
    return sorted(named)


# An answer to "Should I save it?", typed and not tapped. Only when nothing else is in the message.
SAVE_WORDS = re.compile(
    r"(?:(?:yes|no|ok|okay|please|pls|save|it|them|this|that|to|in|my|the|food|rules|profile|only|just"
    r"|for|chat)(?: |$))+"
)


def answers_the_save_question(text: str) -> bool:
    words = plain_words(text)
    is_about_it = re.search(r"\b(?:save|chat)\b", words)
    return is_clear_yes(text) or bool(is_about_it and SAVE_WORDS.fullmatch(words))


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


# "Where is my order?" and "cancel my order". Only as the whole message.

WHERE_ORDER = re.compile(
    r"(?:where(?:'s| is) (?:my|the) (?:order|food)|(?:track|check) (?:my |the )?order"
    r"|(?:my )?order status|(?:what(?:'s| is) the )?status of (?:my|the) order"
    r"|when (?:will|does) (?:my|the) (?:order|food) (?:come|arrive|get here)"
    r"|mera (?:order|khana) (?:kahan|kaha|kidhar) hai)"
)
CANCEL_ORDER = re.compile(
    r"(?:(?:i|we) (?:want|need|would like) to |(?:can|could) you )?"
    r"cancel (?:my |the )?(?:last |latest )?order|(?:mera )?order cancel (?:karo|kar do|kardo)"
)
AROUND = re.compile(
    r"^(?:(?:hey|hi|hello|genie|please|pls|ok|okay|and|so) )+|(?: (?:now|please|pls|genie))+$"
)


def asks_about_order(text: str) -> str | None:
    """ "where" or "cancel". None: something else, or something more."""
    words = AROUND.sub("", " ".join(plain_words(text).replace("?", " ").split()))
    if WHERE_ORDER.fullmatch(words):
        return "where"
    return "cancel" if CANCEL_ORDER.fullmatch(words) else None


# "Does rasmalai have nuts?" It names what may be in a dish, and asks for no dish.

WHAT_IS_IN = re.compile(
    r"(?:(?:hey|hi|genie|and|but|ok|okay|also|wait) )*"
    r"(?:(?:does|do|did|will|has) (?!you\b|u\b|we\b)"
    r".*\b(?:have|has|contain|include|got|with|in)\b"
    r"|(?:is|are) there (?:any )?\S+(?: \S+)? in\b|(?:is|are) .*\b(?:made|cooked) (?:with|in)\b).*"
)
A_DISH = re.compile(r"\b(?:something|anything|dish|dishes|food|snack|restaurants?|without|free)\b")


def asks_what_is_in(text: str) -> bool:
    words = plain_words(text.split("?")[0])
    return bool(WHAT_IS_IN.fullmatch(words)) and not A_DISH.search(words)
