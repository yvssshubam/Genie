"""What the AI may not say to a person. Pure rules: no database and no AI.

Each sentence of the AI is checked before anyone sees it. A bad one is replaced by a fixed one:
- a price that is in no tool answer and is not the person's own budget,
- a promise of a discount, a refund or something free,
- program code, and swear words.
The sentences that our own code writes don't need this.
"""

import re

from app.policy.chat_words import NUMBERS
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

# "Rs. 343" is one piece
SENTENCE_END = re.compile(r"(?<!\brs)(?<!\bno)[.!?।]+\s+|\n+", re.IGNORECASE)


def split_sentences(text: str) -> tuple[list[str], str]:
    """The finished sentences, and what may still go on."""
    done, start = [], 0
    for end in SENTENCE_END.finditer(text):
        done.append(text[start : end.end()])
        start = end.end()
    return done, text[start:]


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
