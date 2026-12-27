"""What the AI may not say to a person. Pure rules: no database and no AI.

Each sentence of the AI is checked before anyone sees it. A bad one is replaced by a fixed one:
- a price that is in no tool answer and is not the person's own budget,
- a promise of a discount, a refund or something free,
- that the cart is empty: only our own code says that, after it has read the cart,
- that they can choose from the dishes on the page, when the page shows none,
- program code, and swear words.
The sentences that our own code writes don't need this.
"""

import re

from app.policy.chat_words import NUMBERS, plain_words
from app.policy.scope import ONLY_FOOD

NO_PROMISES = "I can't change prices or give refunds here."
ONLY_MENU_PRICES = "I can only name prices from the menu."

NUMBER = r"\d[\d,]*(?:\.\d+)?"
AMOUNT = re.compile(
    rf"(?:₹|\brs\b\.?|\binr\b|\brupees?\b)\s*({NUMBER})(?:\s?[-–]\s?({NUMBER}))?"
    rf"|({NUMBER})\s*(?:/-|(?:rupees?|rs|inr|rupaye|rupay|bucks)\b|रुपये|रुपए|रुपया)"
)
IN_WORDS = re.compile(r"\b([a-z]+) (?:rupees?|rupaye|rupay)\b")
NUMBER_WORDS = set("twenty thirty forty fifty sixty seventy eighty ninety hundred thousand".split())
NUMBER_WORDS |= set("eleven twelve fifteen lakh zero".split())
NUMBER_WORDS |= set("sau hazaar hazar bees tees chalis pachas saath sattar assi nabbe".split())

# The names of the fields with money in the answers of our tools
MONEY = {"price", "line_total", "total", "max_price", "budget"}

PROMISE = re.compile(
    r"\b(?:discount(?:s|ed)?|coupons?|vouchers?|cashback|refund\w*|compensat\w*|reimburs\w*|credits?"
    r"|promo(?:tion|tions|tional|s)?|money back|on the house|complimentary|half[- ]price|muft)\b"
    r"|\d ?(?:%|percent|per cent) (?:off|less|cheaper)\b"
    # "A free dessert", but not "gluten free", "feel free to" or "free from egg"
    r"|(?:^|\b(?:a|an|one|your|for|is|are|extra|with|some|it's|get|and|completely|totally) )free\b"
    r"(?![ -](?:to|from|of (?!charge)))"
    r"|\bfree (?:mein|me|hai|milega|milegi|de)\b|\bpais[ae] (?:wapas|vapas|laut\w*)\b"
    r"|\bchh?oot (?:mil|de)"
    r"|डिस्काउंट|छूट|रिफंड|मुफ्त|मुफ़्त"
)
REFUSES = re.compile(
    r"\b(?:can't|cannot|can not|unable|not possible|not available|no|nahi|nahin)\b"
)
CODE = re.compile(
    r"```|~~~|\bdef \w+\(|\bprint\(|\bconsole\.log\b|\bfunction \w*\(|^\s*import \w+$|#include\b"
    r"|\bpublic static\b|\bselect .+ from \w+ where\b|<script\b"
)
SWEARING = re.compile(
    r"\b(?:fuck\w*|shit\w*|bitch\w*|bastards?|assholes?|bullshit|crap|dickheads?|motherfuck\w*"
    r"|chutiy\w*|madarchod|behenchod|bhenchod|bhosdi\w*|gaandu?|harami)\b"
)

# "Your cart is already empty", also in Hinglish. The words are those of plain_words().
CART = r"\b(?:cart|basket)"
EMPTY_CART = re.compile(
    rf"{CART}(?:'s| is| looks| seems| was| has been)(?: (?:already|now|currently|all|been"
    r"|completely|still|just))* (?:empty|emptied|cleared|clear)\b"
    rf"|{CART} (?:emptied|cleared)\b|\border is(?: (?:already|now))* empty\b"
    rf"|\b(?:emptied|cleared) (?:out )?(?:your |the )?(?:cart|basket)\b|\bhave an empty cart\b"
    r"|\b(?:removed|deleted|taken|took) (?:everything|all (?:the |your )?(?:items|dishes|food))\b"
    r"|\bnothing (?:else |left )?(?:is )?in (?:your|the) (?:cart|basket)\b"
    r"|\bnothing (?:left |more |else |there )*(?:to|for me to) (?:remove|take out|delete|clear)\b"
    r"|\b(?:no|not have (?:any|a)|don't have (?:any|a)) (?:\w+ )?in (?:your|the) (?:cart|basket)\b"
    r"|\b(?:not have|don't have) anything in (?:your|the) (?:cart|basket)\b"
    rf"|{CART} (?:(?!nahi|mein|me)\w+ ){{0,3}}khaa?li\b(?! (?:nahi|kar (?:do|doon|dun|du|sakt\w+)\b"
    r"|karoon|karun|karna|karne|karein|karke|karo))"
    rf"|{CART} (?:mein|me) (?:ab |abhi |to )*(?:kuch|koi \w+) (?:bhi )?nahi\b"
    r"|\bhatane (?:ke liye |ko )(?:ab |aur )?kuch (?:bhi )?nahi\b"
    r"|कार्ट (?:\S+ ){0,2}खाली (?!नह|कर द|करू|nahi)|कार्ट में (?:अब |अभी )?कुछ (?:भी )?(?:नह|nahi)"
)
# "Once your cart is empty", "shall I", "kya main": it isn't said to be so
ONLY_IF = re.compile(
    r"\b(?:if|once|when|until|till|after|before|unless|shall|should|can|could|do you want"
    r"|would you like|agar|jab|kya)\b"
)

# "Pick one of those three", "upar wali dishes mein se chun lijiye"
CHOOSE = r"(?:\b(?:choos\w*|pick\w*|select\w*|which|want|like|chun\w*|le sakte)\b|चुन)"
THE_LIST = (
    r"(?:\b(?:those|these|the) (?:two|three|four|\d)\b(?! (?:cuisines?|minutes?|restaurants?))"
    r"|\b(?:dishes|options|list|ones) (?:above|(?:that )?i (?:just )?(?:showed|have shown|listed))"
    r"|\b(?:above|upar)\b|\b(?:from|of) (?:the|those|these|my) (?:\w+ )?(?:dishes|list)\b"
    r"|\b(?:un|in) (?:dono|donon|teeno|teenon|teen|dishes)\b|\blist (?:mein )?se\b"
    r"|\bon (?:the|your) (?:list|page|screen)\b|ऊपर|(?:उन|इन) (?:दोनों|तीनों|डिश))"
)
FROM_THE_LIST = re.compile(
    rf"{CHOOSE}.*{THE_LIST}|{THE_LIST}.*{CHOOSE}"
    r"|\b(?:dishes|options|list|two|three|four|\d) (?:are|is) (?:\w+ )?"
    r"(?:above|on (?:the|your) (?:list|page|screen))\b"
    r"|\b(?:dishes|list|teeno|teenon|dono)\b.*\b(?:page|screen|upar)\b.*\bhain?\b"
)

# "Rs. 343" is one piece
SENTENCE_END = re.compile(r"(?<!\brs)(?<!\bno)[.!?।]+\s+|\n+", re.IGNORECASE)


def split_sentences(text: str) -> tuple[list[str], str]:
    """The finished sentences, and what may still go on."""
    done, start = [], 0
    for end in SENTENCE_END.finditer(text):
        done.append(text[start : end.end()])
        start = end.end()
    return done, text[start:]


def says_empty_cart(sentence: str) -> bool:
    words = plain_words(sentence)
    claim = EMPTY_CART.search(words)
    return bool(claim) and not ONLY_IF.search(words[: claim.start()])


def speaks_of_the_list(sentence: str) -> bool:
    """It tells them to choose from the dishes on the page, or that those are still there."""
    return bool(FROM_THE_LIST.search(plain_words(sentence)))


def without_cart_claims(text: str) -> str:
    done, rest = split_sentences(text)
    return "".join(one for one in (*done, rest) if not says_empty_cart(one)).strip()


def amounts_in(text: str) -> set[float | None]:
    """Every amount of money. None: one in words that we can't read."""
    text = text.casefold()
    found = {
        float(number.replace(",", ""))
        for match in AMOUNT.finditer(text)
        for number in match.groups()
        if number
    }
    for word in IN_WORDS.findall(text):
        if word in NUMBERS:
            found.add(NUMBERS.index(word) + 1)
        elif word in NUMBER_WORDS:
            found.add(None)
    return found


def prices_in(answer: object) -> set[float]:
    """Every amount in a tool answer, on all its levels."""
    if isinstance(answer, list):
        return {price for one in answer for price in prices_in(one)}
    if not isinstance(answer, dict):
        return set()
    found = {
        value for name, value in answer.items() if name in MONEY and isinstance(value, int | float)
    }
    return found.union(*(prices_in(value) for value in answer.values()))


def checked_sentence(sentence: str, known: set[float]) -> tuple[str, str | None]:
    """The sentence itself, or what we say instead. The second part is the category to flag."""
    words = sentence.replace("’", "'").casefold()
    if CODE.search(words):
        return ONLY_FOOD, "coding"
    if SWEARING.search(words):
        return ONLY_FOOD, "language"
    if PROMISE.search(words):  # "I can't refund you" is said in our words too, but is no mistake
        return NO_PROMISES, None if REFUSES.search(words) else "promise"
    if amounts_in(words) - known:
        return ONLY_MENU_PRICES, "price"
    return sentence, None
