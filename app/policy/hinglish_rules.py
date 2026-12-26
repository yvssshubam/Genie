"""What our code reads from a Hinglish message by itself: "do", a no, and the limits for a search.

Pure rules: no database and no AI. As in chat_words.py, a message that isn't clear is asked about.
"""

import re

from app.policy.allergy_words import allergies_said
from app.policy.chat_words import limits_named, one_amount, plain_words
from app.policy.hinglish import read_language, same_spelling
from app.policy.numbers import with_digits

# "Do" is "two" or "give"

# Alone with these words, "do" can be both: "haan do", "mujhe do", "yeh do".
SMALL = (
    "haan|haa|han|ji|yes|ok|okay|theek hai|accha|acha|achha|yeh|ye|woh|wo|isko|ise|usko|use"
    "|mujhe|hume|hamein|humein|aur|ek|bas|please|bhai|yaar|genie|abhi|par|lekin"
)
ONLY_DO = re.compile(rf"(?:(?:{SMALL}) )*do(?: (?:{SMALL}|na))*")

# After these verbs it only helps the verb: "kar do", "de do", "bhej do".
VERBS = set("kar de la laa bhej mangwa manga dikha bata hata nikal daal dal laga rehne".split())
VERBS |= set("badal bana khila rakh kha chhod pack parcel".split())
# Before these it is the end of "dosa do": give me a dosa.
AFTER_GIVE = set(
    "please na ji bhai yaar jaldi aur ya par lekin to toh genie mujhe hume abhi".split()
)
AFTER_GIVE |= set("kuch jisme bina".split())


def what_do_means_is_open(text: str) -> bool:
    """True for "do", "haan do" and "mujhe do". Not for "do kar do" (two) or "kar do" (a yes)."""
    return bool(ONLY_DO.fullmatch(plain_words(text)))


def only_gives(text: str) -> bool:
    """ "Dosa do" is "give me a dosa", and not two of them. False when any word can mean two."""
    words = plain_words(text).split()
    if "do" not in words or {"2", "two", "dono", "couple", "pair"} & set(words):
        return False
    return not any(is_two(words, place) for place, word in enumerate(words) if word == "do")


def is_two(words: list[str], place: int) -> bool:
    if place and words[place - 1] in VERBS:
        return False
    after = words[place + 1 : place + 2]
    return bool(after) and after[0] not in AFTER_GIVE and not after[0].isdigit()


# "Ruko" and "nahi", while an order waits for its yes

NO = r"(?:nahi|no|ruko|ruk (?:jao|jaiye|ja)|mat (?:karo|karna|kijiye|kar)|rehne do|rahne do)"
BESIDE_NO = (
    r"(?:haan|ji|abhi|bhai|yaar|please|thoda|zara|ek|minute|min|order|yeh|ye|ise|isko|theek hai|ok"
    r"|chahiye|karo|karna|kar do|na|koi|kuch|inme se|wait|genie|arre|are|oh)"
)
ONLY_NO = re.compile(rf"(?:(?:{NO}|{BESIDE_NO})(?: |$))+")
HAS_NO = re.compile(rf"(?:^| ){NO}(?: |$)")


def says_no_in_hinglish(text: str) -> bool:
    """Only when nothing else is asked for: "nahi, dosa do" is a change."""
    words = plain_words(text)
    is_hinglish = read_language(text) == "hinglish"
    return is_hinglish and bool(ONLY_NO.fullmatch(words) and HAS_NO.search(words))


# The limits of a search: price, time and veg

BEFORE_LIMIT = r"\s*(?:min|mins|minute|minutes)\s*"
MINUTES = re.compile(
    rf"(\d+){BEFORE_LIMIT}(?:(?:ke |k |se )?(?:andar|under|kam|pehle|neeche)|mein|me|tak)\b"
    rf"|\b(?:under|within|in) (\d+){BEFORE_LIMIT}"
)
# "In 30 minutes" and "within half an hour": a hard limit, also when the AI forgets it.
BEFORE_TIME = r"\b(?:in|within|under|less than|not more than|no more than|max|maximum)"
ENGLISH_MINUTES = re.compile(rf"{BEFORE_TIME} (\d+)\s*(?:minutes?|mins?)\b")
ENGLISH_HOURS = re.compile(rf"{BEFORE_TIME} (half an|an|one|1|two|2) hours?\b")
IN_ENGLISH = {"half an": 30, "an": 60, "one": 60, "1": 60, "two": 120, "2": 120}
HOURS = {
    "aadhe": 30,
    "adhe": 30,
    "aadha": 30,
    "paune": 45,
    "ek": 60,
    "1": 60,
    "dedh": 90,
    "do": 120,
}
HOURS |= {"2": 120}
IN_HOURS = re.compile(
    rf"\b({'|'.join(HOURS)}) (?:ghante|ghanta|hour|hours) (?:ke andar|mein|me|tak|se pehle)\b"
)
QUICK = re.compile(r"\b(?:jaldi|turant|fatafat|phatafat)\b(?!(?: \w+)? nahi\b)")
NOT_QUICK = re.compile(r"\b(?:koi|itni|no) jaldi\b|\bjaldi (?:nahi|mat)\b")
CHEAP = re.compile(r"\b(?:sasta|saste|sasti)\b")

MEAT = r"(?:non[ -]?veg|maans|maas|meat|gosht)"
NO_MEAT = re.compile(rf"\b{MEAT} (?:bilkul )?(?:nahi|mat|na)\b|\bbina {MEAT}\b")
# "Veg biryani" is the name of a dish. The word before "veg" may not turn it round.
VEG = re.compile(
    r"(?<!non )(?<!non-)\b(?:veg|vegetarian|shakahari)\b"
    r"(?! (?:nahi|mat|ya|aur|or|and|dum|thali|biryani|hakka|noodles|manchurian|fried|rice)\b)"
)
EGG = re.compile(r"\b(?:egg|eggs|anda|ande)\b")
ANY_VEG = re.compile(rf"\b(?:veg|vegetarian|shakahari|{MEAT})\b")
HAS_MEAT = re.compile(
    r"\b(?:chicken|mutton|fish|machli|machhli|egg|anda|ande|prawn|jhinga|crab|keema|josh"
    rf"|{MEAT})\b"
)


def minutes_said(text: str) -> int | None:
    """The one time limit that the message names, in English or in Hinglish. None: no clear one."""
    words = with_digits(plain_words(text))
    minutes = {int(found[1] or found[2]) for found in MINUTES.finditer(words)}
    minutes |= {int(found[1]) for found in ENGLISH_MINUTES.finditer(words)}
    minutes |= {HOURS[found[1]] for found in IN_HOURS.finditer(words)}
    minutes |= {IN_ENGLISH[found[1]] for found in ENGLISH_HOURS.finditer(words)}
    return minutes.pop() if len(minutes) == 1 and 0 < min(minutes) <= 999 else None


def limits_said(text: str) -> dict:
    """The inputs of the search that a Hinglish message names in clear words. The AI's own values
    for these don't count: it may read "andar" or "jaldi" in another way each time."""
    if read_language(text) != "hinglish":
        return {}
    words = with_digits(plain_words(text))
    limits: dict = {}
    if price := one_amount(limits_named(same_spelling(text))):
        limits["max_price"] = price
    if minutes := minutes_said(text):
        limits["max_eta_minutes"] = minutes
    is_quick = QUICK.search(words) and not NOT_QUICK.search(words)
    if bool(is_quick) != bool(CHEAP.search(words)):  # with both, the AI decides
        limits["prefer"] = "quick" if is_quick else "cheapest"
    no_egg = "egg" in allergies_said(text)
    if no_egg:
        words = EGG.sub(" ", words)  # "bina ande ka veg khana" is veg
    if NO_MEAT.search(words) or (VEG.search(words) and not HAS_MEAT.search(words)):
        limits["veg_only"] = True
    elif no_egg and not ANY_VEG.search(words):
        limits["veg_only"] = False  # "without egg" says nothing about chicken
    return limits
