"""What our code reads from a chat message by itself. Pure rules: no database and no AI.

These answers can place an order or move a limit, so an AI never decides them. When a message is
not clear, the answer is "no" or None, and the person is asked again.
"""

import re

from app.policy.food_rules import allergens_in
from app.policy.hinglish import same_spelling
from app.policy.numbers import NUMBERS as HINDI_NUMBERS
from app.policy.numbers import with_digits

# Is it a clear yes?

YES = (
    "yes|yeah|yep|yup|ok|okay|sure|confirm|confirmed|go ahead"
    "|(?:place|confirm) (?:it|the order|my order|this order)|order it|do it"
    "|haan|han|haa|ji|theek hai|thik hai|theek he|kar do|bilkul"
    "|(?:order|place|confirm) (?:kar do|karo|kar dijiye|kar dena)|kar dijiye"
    "|(?:mangwa|manga|bhej) do|mangwao|mangao"
)
# May stand beside a yes, and changes nothing about it. No "do" alone: it can mean 2.
POLITE = (
    "please|pls|thanks|thank you|now|genie|👍"
    "|abhi|bhai|yaar|yeh|ye|ise|isko|de do|chalega|accha|acha|achha|shukriya"
)

ONLY_YES = re.compile(rf"(?:(?:{YES}|{POLITE})(?: |$))+")
HAS_YES = re.compile(rf"(?:^| )(?:{YES})(?: |$)")
MAX_YES_LENGTH = 60


def is_clear_yes(text: str) -> bool:
    """True only when the whole message is a yes. One other word, or a "?", makes it something
    else: "yes but make it two" is a change, and so is "haan par do kar do"."""
    if len(text) > MAX_YES_LENGTH:
        return False
    words = " ".join(re.sub(r"[.,!]", " ", same_spelling(text)).casefold().split())
    return bool(ONLY_YES.fullmatch(words) and HAS_YES.search(words))


# "Chalega?" and "Is that okay?", our question about the budget. These words answer only that one,
# and only when they are the whole message. They are no clear yes, so they never place an order.
OKAY = re.compile(r"chalega|fine|that'?s ok(?:ay)?")
NOT_OKAY = re.compile(r"(?:yeh |ye )?nahi chalega|chalega nahi|(?:that'?s )?not (?:fine|ok(?:ay)?)")


def says_okay(text: str) -> bool:
    return bool(OKAY.fullmatch(plain_words(text)))


def says_not_okay(text: str) -> bool:
    return bool(NOT_OKAY.fullmatch(plain_words(text)))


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
ANSWER = re.compile(
    rf"(?:(?:change|make|set|raise) it (?:to )?)?{AMOUNT}(?: rupees)?(?: please)?"
    rf"|(?:haan )?{AMOUNT}(?: rupaye)?(?: (?:kar do|karo|rakho|rakh do|theek hai|chalega))?"
)
UNCLEAR = re.compile(
    r"\b(?:or|between|around|about|roughly|not under|not below|not within"
    r"|ya|lagbhag|kareeb|karib|aas ?paas)\b"
)
# "300 ke andar", "300 tak", "300 se kam", "300 se zyada nahi", "300 rupaye mein"
HINDI_LIMIT = re.compile(
    rf"{AMOUNT}\s*(?:rupees|rupaye|rs\.?)?\s*"
    r"(?:(?:(?:ke |k )?(?:andar|neeche|niche)|(?:ke|k|se) (?:under|below|kam|neeche|niche)|tak)\b"
    r"(?! (?:nahi|mat)\b)"
    r"|se (?:zyada|jyada|upar) (?:ka |ki |ke )?(?:nahi|mat|na)\b"
    r"|(?:mein|me)\b(?! se\b)|ka budget\b)"
)
NOT_A_LIMIT = re.compile(r"(?:over|above|than|to|around|about|and|or|under|below)\s+")


def read_budget(text: str, was_asked: bool = False) -> int | None:
    """The amount, when the person clearly names one limit for the order. Otherwise None.

    `was_asked`: our last message asked about the budget, so "500" alone is an answer.
    """
    text = text.casefold().replace("’", "'").strip()
    if "?" in text or UNCLEAR.search(text):
        return None
    amounts = limits_named(text)
    text = with_digits(same_spelling(text))
    if not amounts and was_asked and (answer := ANSWER.fullmatch(text.rstrip(".!"))):
        amounts = {answer.group(answer.lastindex)}
    return one_amount(amounts)


def price_said(text: str) -> int | None:
    """The price limit for a search. A question can hold one too: "what do you have under 250?"
    names no budget for the order, but the dishes may not cost more."""
    return None if UNCLEAR.search(text.casefold()) else one_amount(limits_named(text))


def limits_named(text: str) -> set[str]:
    """Every amount in the message that is said as a limit, in English or in Hinglish."""
    text = with_digits(same_spelling(text.casefold().replace("’", "'")))
    found = [*NAMED.finditer(text), *HINDI_LIMIT.finditer(text)]
    found += [
        match for match in FINE.finditer(text) if not NOT_A_LIMIT.fullmatch(match["before"] or "")
    ]
    return {
        match.group(match.lastindex)
        for match in found
        if not OTHER_UNIT.match(text, match.end(match.lastindex))
    }


def one_amount(amounts: set[str]) -> int | None:
    if len(amounts) != 1:
        return None
    number = amounts.pop().replace(",", "")
    if not number.isdecimal() or not MIN_BUDGET <= int(number) <= MAX_BUDGET:
        return None
    return int(number)


# Which of the dishes that we showed?

ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3}
ORDINALS |= {"fourth": 4, "4th": 4, "fifth": 5, "5th": 5}
HINDI_ORDINALS = {"pehla": 1, "pehli": 1, "doosra": 2, "doosri": 2, "dusra": 2, "dusri": 2}
HINDI_ORDINALS |= {"teesra": 3, "teesri": 3, "tisra": 3, "tisri": 3}
SPOKEN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
SPOKEN |= {word: number for word, number in HINDI_NUMBERS.items() if number <= 5}
CHOICE = re.compile(
    rf"(?<!one )\b(?P<word>{'|'.join(ORDINALS)}|last)\b"
    r"|(?:\b(?:option|number|no\.)\s*|#)(?P<digit>\d)\b"
    rf"|\b(?:option|number) (?P<spoken>{'|'.join(SPOKEN)})\b"
    # "Doosra dikhao" is "show another one".
    rf"|(?<!koi )(?<!kuch )\b(?P<hindi>{'|'.join(HINDI_ORDINALS)})\b"
    r"(?! (?:kuch|koi|dikha\w*|bata\w*|option\w*|dish\w*))"
)


def chosen_number(text: str, shown: int) -> int | None:
    """ "the second one" is 2. None when it isn't clear, or when we showed fewer dishes."""
    numbers = all_numbers(text, shown)
    number = numbers.pop() if len(numbers) == 1 else 0
    return number if 1 <= number <= shown else None


def chosen_numbers(text: str, shown: int) -> set[int]:
    """ "The first and the third" is 1 and 3. Only the dishes that we showed."""
    return {number for number in all_numbers(text, shown) if 1 <= number <= shown}


def all_numbers(text: str, shown: int) -> set[int]:
    numbers = set()
    for match in CHOICE.finditer(same_spelling(text).casefold()):
        if match["hindi"]:
            numbers.add(HINDI_ORDINALS[match["hindi"]])
            continue
        if match["spoken"]:
            numbers.add(SPOKEN[match["spoken"]])
            continue
        word = match["word"]
        numbers.add(int(match["digit"]) if word is None else ORDINALS.get(word, shown))
    return numbers


# "Make it two"

NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
MOST_OF_ONE_DISH = 50
MAKE_IT = re.compile(
    r"(?:(?:yes|yeah|ok|okay|no|but|and|actually|please|then|genie) )*"
    rf"make (?:it|that|them) (?P<number>\d{{1,2}}|{'|'.join(NUMBERS)})"
    r"(?: (?:please|now|then|instead|thanks|genie))*"
)
ONLY_ONE = re.compile(
    r"\b(?:just|only) (?:one|1|a single)\b|\b(?:one|1) (?:only|is enough)\b"
    r"|\b(?:sirf|bas) (?:ek|1)\b|\bek hi\b"
)
# "Do kar do" and "haan par isko do kar do". "Kar do" alone is a yes, and "do" alone is not clear:
# see what_do_means() in hinglish_rules.py.
HINDI_NUMBER = "|".join(HINDI_NUMBERS)
MAKE_IT_HINDI = re.compile(
    r"(?:(?:haan|ji|nahi|par|lekin|magar|but|and|to|toh|ok|okay|theek hai|accha|acha|achha|please"
    r"|bhai|yaar|sirf|bas|isko|ise|isse|iska|iski|yeh|ye|woh|wo|unko|inko|genie|yes|no) )*"
    rf"(?:(?P<number>\d{{1,2}}|{HINDI_NUMBER}|{'|'.join(NUMBERS)})(?: (?:plates?|pieces?|pcs))?"
    r" (?:kar do|karo|kar dijiye|kar dena|karna|kar lo|karna hai|chahiye|bana do|de do|rakho"
    r"|rakh do|mangwa do|manga do|mangao|bhej do)"
    rf"|(?P<plates>{HINDI_NUMBER}) (?:plates?|pieces?|pcs)(?: do)?|(?P<give>do|teen|char|chaar) do)"
    r"(?: (?:please|na|ji|bhai|yaar|abhi|genie))*"
)


def read_quantity(text: str) -> int | None:
    """ "Make it two" is 2. Only when the whole message says this: "make the dosa two" names a
    dish, so it goes to the AI, which knows the cart."""
    words = with_digits(plain_words(text))  # "make it twenty five"
    if match := MAKE_IT.fullmatch(words):
        word = match["number"]
    elif match := MAKE_IT_HINDI.fullmatch(words):
        word = match["number"] or match["plates"] or match["give"]
    else:
        return None
    if word.isdecimal():
        number = int(word)
    else:
        number = HINDI_NUMBERS.get(word) or NUMBERS.index(word) + 1
    return number if 1 <= number <= MOST_OF_ONE_DISH else None


def number_in_words(number: int) -> str:
    return NUMBERS[number - 1] if number <= len(NUMBERS) else str(number)


ONE_MORE = re.compile(
    r"\b(?:one|two|three|\d+) more\b|\banother (?:one|plate)\b|\b(?:ek|1) aur\b|\baur ek\b"
)


def wants_one_more(text: str) -> bool:
    return bool(ONE_MORE.search(plain_words(text)))


def wants_only_one(text: str) -> bool:
    """ "Just one". An AI also sends 1 when the person named no number at all."""
    return bool(ONLY_ONE.search(plain_words(text)))


# How does the person want to choose?

ANYTHING = re.compile(
    r"(?:(?:anything|whatever|any)(?: is| works)?(?: (?:fine|ok|okay|good))?"
    r"|(?:i )?(?:don't|dont|do not) (?:mind|care|know)|no preference|no idea|kuch bhi|koi bhi)"
    r"(?: (?:for me|please|chalega|chalegi|theek hai|de do|khila do|mangwa do|bata do))*"
)
YOU_CHOOSE = re.compile(
    r"(?:(?:ok|okay|please|genie) )*(?:you (?:choose|pick|decide|select)|surprise me"
    r"|(?:choose|pick|decide) for me|(?:aap|tum|tu) (?:hi )?(?:choose|decide) kar(?:o| do| lo)?"
    r"|(?:aap|tum) (?:hi )?(?:chuno|chun lo|bata do|batao)|apni pasand ka (?:do|de do))"
    r"(?: (?:for me|please|one|genie))*"
)
DIET = re.compile(r"\b(?:jain|(?:pure |non[ -]?)?veg(?:etarian)?|eggetarian|shakahari)\b")


MILDLY_SPICY = re.compile(
    r"(?<!not )(?<!less )\b(?:mildly|mild|slightly|a little|little|medium|thoda|thodi) spicy\b"
    r"|(?<!not )\b(?:thod[ai]|halk[ai]) (?:sa |si )?(?:teekh|tikh)"
    r"|(?<!not )\bhalk[ai] (?:sa |si )?spicy\b"
)


# A follow-up changes the list that is on the screen. "less than 200" is only a price.
MORE = re.compile(
    r"\b(?:not|none of) (?:these|those|them|this|that)\b|\b(?:something|anything) else\b"
    r"|\b(?:show|give) (?:me )?more\b|\bmore options\b|\bother (?:ones|dishes|options)\b"
    r"|\baur (?:dikha\w*|batao|options?)\b|\b(?:kuch|koi) aur\b|\b(?:yeh|ye|inme se koi) nahi\b"
    r"|\b(?:doosr|dusr)[aie] (?:dikha\w*|batao|options?|dish\w*)\b"
)
NARROWS = re.compile(
    r"\b(?:cheaper|milder|spicier|hotter|faster|quicker|same|ones|(?:less|more)(?! than)"
    r"|make (?:it|them)|(?:of|from) (?:these|those|them|there)"
    r"|kam (?=teekh|tikh|spic|mirch)|sasta|saste|sasti|wala|wale|wali"
    r"|(?:zyada|jyada) (?=teekh|tikh|spic|mirch)|inme(?:in)? se)"
)
SWAP = re.compile(
    r"\b(?:swap|replace|exchange|switch|substitute|instead of|in place of|badal"
    r"|ki jagah|ke badle"
    r"|change (?:the|my|that|this|it))\b"
)
COMPARES = {
    "less_spicy": r"\b(?:less spicy|milder|not (?:so|as|that|too) spicy|kam (?:teekh|tikh|mirch)"
    r"|(?:zyada|jyada) (?:teekh|tikh|mirch)\w* (?:nahi|mat|na ho)\b)",
    "spicier": r"\b(?:spicier|more spicy|hotter"
    r"|(?:zyada|jyada) (?:teekh|tikh|mirch)(?!\w* (?:nahi|mat|na ho)\b))",
    "cheaper": r"\b(?:cheaper|less expensive|sasta|saste|sasti)\b",
}
VAGUE = re.compile(r"\b(?:something|anything|some other|another|kuch|koi)\b")
CLEARS = re.compile(
    r"\b(?:clear|empty|replace) (?:my |the )?cart\b"
    r"|\bcart (?:ko )?(?:khali|khaali|clear|saaf) kar"
)
# "Sweet Corner 85" is a restaurant, and no wish.
A_SWEET = (
    r"\b(?:sweets?(?! (?:co|corner|express|house|junction|kitchen|point)\b)|desserts?"
    r"|meeth[aei]|mith[aei]|mithaa?i)\b"
)
SWEET = re.compile(A_SWEET)
# "Not too sweet", "I don't want a dessert", "meetha nahi chahiye"
NOT_SWEET = re.compile(
    r"(?:(?<!why )\bnot (?:(?:too|so|that|very|really|much|at all|a|anything|something) )*"
    r"|\b(?:nothing|no|without|avoid|except|bina) (?:(?:too|so|very|any|more) )*"
    r"|\b(?:don't|dont|do not) (?:want|like|eat|need|show me|give me)"
    r" (?:(?:a|any|anything|something|too|very) )*)"
    rf"{A_SWEET}(?! enough\b)"
    rf"|{A_SWEET} (?:(?:kuch|bilkul|wala|wali|cheez|chahiye|bhi) )*(?:nahi(?! hai\b)|mat|na ho)\b"
)
SPICE = re.compile(r"\b(?:spic|mild|teekh|tikh|mirch|chatpat)")
CHATPATA = re.compile(r"(?<!kam )(?<!zyada )\bchatpat[aei]\b(?! (?:nahi|mat|na)\b)")
LIGHT = re.compile(r"\b(?:halk[aei]|light)\b")


def plain_words(text: str) -> str:
    text = same_spelling(text.replace("’", "'"))
    return " ".join(re.sub(r"[.,!]", " ", text).casefold().split())


def means_anything(text: str) -> bool:
    """ "Anything is fine", as an answer to our question. Not "anything spicy"."""
    return bool(ANYTHING.fullmatch(plain_words(text)))


def lets_us_choose(text: str) -> bool:
    """ "You choose": they take our first pick."""
    return bool(YOU_CHOOSE.fullmatch(plain_words(text)))


def means_mildly_spicy(text: str) -> bool:
    """ "Mild spicy" is spice 2 to 3, and not "mild". An AI mixes these up easily."""
    return bool(MILDLY_SPICY.search(plain_words(text)))


def means_chatpata(text: str) -> bool:
    """ "Chatpata" is spicy and tangy. The menu knows only how spicy a dish is."""
    return bool(CHATPATA.search(plain_words(text)))


def means_light_food(text: str) -> bool:
    """The "halka" of "halka teekha" is about the spice, and not about light food."""
    return bool(LIGHT.search(MILDLY_SPICY.sub(" ", plain_words(text))))


def means_mild(text: str) -> bool:
    """ "Mild" has no lower end. An AI may send spice 2 to 2 for it."""
    return bool(re.search(r"(?<!not )\bmild\b(?! spicy)", plain_words(text)))


# "Not too spicy", "nothing very spicy", "zyada teekha nahi": the person wants a mild dish.
NOT_SPICY = re.compile(
    r"\b(?:not|nothing|no) (?:(?:too|so|that|very|really|much|at all) )?(?:spicy|spice|hot)\b"
    r"(?! enough)"
    r"|\b(?:spicy|teekh[aei]|tikh[aei]|mirch[ie]?) (?:(?:chahiye|wala|bilkul) )?"
    r"(?:nahi|mat|na ho)\b"
)


def means_not_spicy(text: str) -> bool:
    return bool(NOT_SPICY.search(plain_words(text)))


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


# The whole message, with only small words around it. "Start over, no peanuts" has something that
# must be read, so it goes on like any other message. "Chaat" is food, and never "chat".
SMALL_WORDS = (
    r"(?:ok|okay|please|genie|hey|hi|now|again|let's|lets|let us|i want to|i'd like to"
    r"|(?:can|could) (?:we|you|i)|chalo|yaar|bhai|ab|abhi|theek hai)"
)
KARO = r"(?:karo|kar do|kar dijiye|kijiye|karte hain|karein|kare|karna hai|karna chahta hoon)"
SHURU = r"(?:shuru|shuroo|suru|शुरू|शुरु)"
AGAIN = r"(?:(?:phir|fir|फिर) se|phirse|firse|फिरसे|dobara|dubara|दोबारा|दुबारा|shuru se|शुरू से)"
STARTS_OVER = re.compile(
    rf"(?:{SMALL_WORDS} )*"
    rf"(?:start (?:all )?over|स्टार्ट ओवर|{AGAIN} {SHURU}"
    r"|(?:start |open |begin )?(?:a |the )?(?:new|nayi|nayee|nai|naya|न्यू|नई|नयी|नया) (?:chat|चैट))"
    rf"(?: {SHURU})?(?: {KARO})?"
    rf"(?: {SMALL_WORDS})*"
)


def starts_over(text: str) -> bool:
    """ "Start over", "new chat", "phir se shuru karo": the same as the button on the page."""
    return bool(STARTS_OVER.fullmatch(plain_words(text.replace("?", " "))))


REMOVES = re.compile(
    r"\b(?:remove|delete|clear|cancel|discard|get rid of|throw out)\b"
    r"|\bempty (?:it|(?:my |the )?cart)\b"
    r"|\b(?:take|get|leave) (?:\w+ ){0,4}(?:out|off)\b"
    r"|\b(?:hata|hatao|hataiye|nikaal|nikal|nikalo|(?:khaali|saaf) kar\w*)\b"
)


def asks_to_remove(text: str) -> bool:
    """ "Remove it", "ye dosa hata do": something in the cart has to go."""
    return bool(REMOVES.search(plain_words(text)))


def names_sweet(text: str) -> bool:
    """They want something sweet. Not in "not sweet" and "meetha nahi"."""
    return any(SWEET.search(NOT_SWEET.sub(" ", part)) for part in clauses(text))


def mentions_sweet(text: str) -> bool:
    """Also in "not sweet"."""
    return bool(SWEET.search(plain_words(text)))


def means_not_sweet(text: str) -> bool:
    """ "Not sweet", and no word for a dessert beside it: "a dessert, not too sweet"."""
    return any(NOT_SWEET.search(part) for part in clauses(text)) and not names_sweet(text)


def clauses(text: str) -> list[str]:
    """ "No, something sweet" is a wish, and "no sweets" is none. So a comma counts here."""
    return [plain_words(part) for part in re.split(r"[.,;!?\n]", text)]


def names_spice(text: str) -> bool:
    return bool(SPICE.search(plain_words(text)))


# In more words than names_spice(): these only say that a spice level from the AI can be right.
ABOUT_SPICE = re.compile(
    r"\b(?:spic|mild|teekh|tikh|mirch|chatpat|masaledar|hot\b|hotter|fiery|bland|chill?i|pepper"
    r"|jhal|jhaal|tez\b|pheek|phik|fik[aei]\b|kaaram|khaara|kick\b|heat\b)"
)
OTHER_LETTERS = re.compile(r"[\u0980-\u0dff\u0600-\u06ff]")  # such as Tamil, Bengali or Urdu


def mentions_spice(text: str) -> bool:
    """We can't read every language. There the AI is believed."""
    return bool(ABOUT_SPICE.search(plain_words(text)) or OTHER_LETTERS.search(text))


# As with spice: words that only say that a time limit from the AI can be right.
ABOUT_TIME = re.compile(
    r"(?:\b|\d)(?:min|mins|minutes?|hours?|hrs?|ghant[aei]|baje|o'?clock)\b"
    r"|\b(?:faster|quicker|sooner|earlier)\b|\b(?:by|before|till|until) \d"
)


def mentions_time(text: str, minutes: object) -> bool:
    """ "In thirty" has the number alone. "Quick" is no time limit: it only changes the order."""
    words = with_digits(plain_words(text))
    is_said = str(minutes) in words.split() or ABOUT_TIME.search(words)
    return bool(is_said or OTHER_LETTERS.search(text))


def names_diet(text: str) -> bool:
    """ "A light Jain lunch" says enough to search. The saved diet is what really counts."""
    return bool(DIET.search(same_spelling(text).casefold()))


# "I can eat peanuts now"

SAFE_AGAIN = (
    r"^(?:(?:genie|hey|ok|okay|actually|but|yes|no) )*(?:i|we) can (?:now )?(?:eat|have) (.+)",
    r"\b(?:not|no longer|never|n't) (?:really )?allergic to (.+)",
    r"\b(?:don't|dont|do not|no longer) have (?:a |an |any |the |my )*(.+?) allerg",
    r"\b(?:remove|delete|drop|forget|clear|ignore|cancel) (?:about )?(?:the |my |that )*(.+?)"
    r" allerg",
    r"\b(?:remove|delete|drop|take) (.+?) (?:from|off) (?:my |the )*allerg",
    r"(\S+(?: \S+)?) (?:is|are) (?:ok|okay|fine|alright|allowed) (?:now|again)\b",
    # "Ab main peanut kha sakta hoon", "peanut se allergy nahi hai"
    r"^(?:(?:ab|main|hum|haan|ji|aur|mujhe|lekin|par) )*(.+?) (?:ab |bhi )*kha sakt[aie]\b",
    r"^(?:(?:ab|mujhe|haan|ji|lekin|par) )*(.+?) (?:se|ki) (?:ab |koi )*allergy (?:ab )?nahi\b",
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
JAIN = re.compile(r"\bjain\b")
NOT_JAIN = re.compile(
    r"\b(?:not|non|no|without|isn't|aren't|don't|dont|doesn't|needn't)[ -]+"
    r"(?:(?:a|an|any|the|strictly|really|necessarily|only|just|be|want|need|eat|have to be|to be"
    r"|looking for) )*jain\b"
    r"|\bjain(?: (?:food|khana))? (?:nahi|nahin|nhi)\b"
)


def asks_for_jain(text: str) -> bool:
    """True when "Jain" is in the message, and not only as "not Jain"."""
    words = " ".join(same_spelling(text.replace("’", "'")).casefold().split())
    return bool(JAIN.search(NOT_JAIN.sub("", words)))


# "Where is my order?" and "cancel my order". Only as the whole message.

WHERE_ORDER = re.compile(
    r"(?:where(?:'s| is) (?:my|the) (?:order|food)|(?:track|check) (?:my |the )?order"
    r"|(?:my )?order status|(?:what(?:'s| is) the )?status of (?:my|the) order"
    r"|when (?:will|does) (?:my|the) (?:order|food) (?:come|arrive|get here)"
    r"|(?:mera |meri )?(?:order|khana|delivery) (?:kahan|kaha|kidhar) (?:hai|pahuncha|tak pahuncha)"
    r"|(?:mera )?(?:order|khana) kab (?:tak )?(?:aayega|ayega|aaega|milega|pahunchega)"
    r"|(?:mere |mera )?order ka (?:kya )?status(?: kya hai| batao)?)"
)
CANCEL_ORDER = re.compile(
    r"(?:(?:i|we) (?:want|need|would like) to |(?:can|could) you )?"
    r"cancel (?:my |the )?(?:last |latest )?order|(?:mera |mere )?order (?:ko )?cancel"
    r" (?:karo|kar do|kar dijiye|karna hai|karwana hai|kar dena)"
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


# "Rasmalai mein nuts hai kya?", "isme egg hota hai?"
IS_IN_HINDI = re.compile(
    r".*(?:\b(?:mein|me|mai)\b|\bis(?:me|mai)\b).*\b(?:hai|hain|hota|hoti|hote)\b.*"
)
A_DISH_HINDI = re.compile(r"\b(?:kuch|koi|jisme|jinme|bina|chahiye|dikha\w*|cart|menu)\b")


def asks_what_is_in(text: str) -> bool:
    words = plain_words(text.split("?")[0])
    if A_DISH.search(words):
        return False
    if WHAT_IS_IN.fullmatch(words):
        return True
    is_question = "?" in text or re.search(r"\bkya\b", words)
    return bool(is_question and IS_IN_HINDI.fullmatch(words) and not A_DISH_HINDI.search(words))
