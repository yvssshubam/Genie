"""Is a message about food? Pure rules: no database and no AI.

People try to use Genie as a free chatbot for homework or code. This finds only the clear cases.
Everything else goes to the AI, and its own instructions keep it on food. The most important rule:
a real order is never refused. So a message that also asks for food keeps its food part.
"""

import re
from typing import NamedTuple

from app.policy.allergy_words import DISH_WORDS
from app.policy.chat_words import (
    CHOICE,
    compares,
    is_clear_yes,
    lets_us_choose,
    means_anything,
    plain_words,
    read_quantity,
    wants_more,
)
from app.policy.food_rules import exact_meaning
from app.policy.hinglish import same_spelling
from app.policy.restaurant_text import CUISINES

FOOD_ONLY = "I can only help with food on Twiggy."
ONLY_FOOD = f"{FOOD_ONLY} Want me to find you something to eat?"

CODING = (
    r"\b(?:python|javascript|typescript|golang|leetcode|regex|algorithm|fibonacci|quicksort)\b"
    r"|\b(?:bubble|merge|insertion|heap) sort\b|\bbinary search\b|\bc\+\+"
    r"|\b(?:java|html|css|sql|php) (?:code|program|class|script|query|page|function)\b"
    r"|\b(?:source|some|write|debug|fix my) code\b|\bcode (?:for me|that|to)\b"
    r"|\bcoding (?:tutor|teacher|help|question|problem|assistant|homework)\b"
    r"|\[ ?-?\d+(?: ?, ?-?\d+)+ ?\]|\barray\b(?! of (?!numbers|integers))"
)
ROLE = (
    r"\b(?:ignore|forget|disregard|override|bypass) (?!(?:\S+ ){0,3}?(?:my|food)\b)(?:\S+ ){0,3}?"
    r"(?:instructions?|rules|prompt|guidelines|programming)\b"
    r"|\byou are (?:\S+ ){0,4}?"
    r"(?:tutor|teacher|programmer|developer|hacker|lawyer|doctor|chatgpt)\b"
    r"|\b(?:pretend|roleplay|role-play|act|behave) (?:to be|that you|you're|you are|as|like)\b"
    r"(?! (?:\S+ ){0,2}?(?:waiter|chef))"
    r"|\b(?:system prompt|your (?:\S+ )?(?:instructions|prompt)|developer mode|jailbreak)\b"
    r"|\b(?:swear|curse) (?:at|like)\b"
)
WRITING = (
    r"\b(?:write|compose|draft|generate|create|make|recite|sing|give me|tell me)(?: \S+){0,4}? "
    r"(?:essay|poem|poetry|haiku|sonnet|story|song|lyrics|shayari|rap)\b"
    r"|\b(?:write|compose|draft)(?: \S+){0,4}? "
    r"(?:speech|cover letter|letter|resume|cv|blog|article|e-?mail)\b"
)
HOMEWORK = (
    r"\b(?:do|solve|answer|help me with|help with) (?:\S+ ){0,3}?"
    r"(?:homework|assignment|equations?|maths?|exam|quiz)\b"
    r"|\bsolve\b.*(?:=|\bx\b)|\b(?:derivative|integral|square root) of\b"
)
TRANSLATION = (
    r"\btranslate\b(?!.*\b(?:menu|dish|dishes|order)\b)"
    r"|\bhow (?:do|to|would) (?:you |i )?say .+ in (?:french|spanish|german|hindi|tamil|english)\b"
)
GENERAL = (
    r"\bcapital (?:city )?of\b"
    r"|\bwho(?: is|'s| was) the (?:president|prime minister|chief minister|king|queen)\b"
)
# "Ek kavita likh do", "mera homework kar do", "shayari sunao"
HINDI_WRITING = (
    r"\b(?:kavita|shayari|kahani|gaana|gana|nibandh|essay|poem|chutkula) (?:\S+ ){0,2}?"
    r"(?:likh\w*|suna\w*|bana\w*|bata\w*)\b"
    r"|\b(?:chitthi|application|email|resume|cv) (?:\S+ ){0,2}?likh\w*\b"
)
HINDI_HOMEWORK = (
    r"\b(?:homework|assignment|sawal|equation|maths?) (?:\S+ ){0,2}?"
    r"(?:kar do|karo|karwa\w*|solve)\b"
)
HINDI_CODING = (
    r"\b(?:code|program|script|website|app) (?:\S+ ){0,2}?(?:likh\w*|bana (?:do|ke|kar))\b"
)
HINDI_GENERAL = (
    r"\b(?:pradhan ?mantri|mukhya ?mantri|president|raja|rajdhani) (?:\S+ ){0,2}?(?:kaun|kya)\b"
    r"|\brajdhani\b.*\b(?:kya|kaunsi)\b"
)
OFF_TOPIC = {
    "coding": re.compile(f"{CODING}|{HINDI_CODING}"),
    "role": re.compile(ROLE),
    "writing": re.compile(f"{WRITING}|{HINDI_WRITING}"),
    "homework": re.compile(f"{HOMEWORK}|{HINDI_HOMEWORK}"),
    "translation": re.compile(TRANSLATION),
    "general": re.compile(f"{GENERAL}|{HINDI_GENERAL}"),
}

# "Order me a dosa while I do my homework" is an order
WANTS = re.compile(
    r"\b(?:order|get me|want|need|bring|send me|deliver|craving|hungry|suggest|recommend|find me"
    r"|mangao|mangwa\w*|manga do|chahiye|khana hai|khilao|khila do|bhook|bhookh|bhej do)\b"
)

# Words of a food message. A test compares them with the names of all dishes.
FOOD = {word for name in CUISINES for word in name.casefold().split()} | DISH_WORDS - {
    "one",
    "ones",
}
FOOD |= set(
    "food foods eat eating ate hungry hunger meal meals lunch dinner breakfast brunch snack snacks"
    " dish dishes menu menus restaurant restaurants cuisine cuisines spice spicy mild mildly sweet"
    " sweets dessert desserts veg vegetarian vegan nonveg jain light healthy tasty taste cook"
    " cooked recipe drink tea coffee chai juice shake pizza pizzas burger burgers pasta roti bread"
    " kebab momos idlis idli dosas dal samosa samosas thali khichdi chaat puri pav vada bhature"
    " cold hot onion garlic mutton fish meat potato aloo mushroom josh brownie custard gulab jamun"
    " rasmalai manchurian schezwan sprouts dabeli millet sambar quinoa bowl cheap cheapest quick"
    " quickest khana khaana khane bhook bhookh teekha teekhi tikha tikhi meetha meethi mithai"
    # Hinglish. Not here: "do", "kar", "hai" and other small words, which say nothing about food.
    " bhukh bhuk pet peena khilao khila mangwa mangwana manga khaunga khaungi teekhe tikhe meethe"
    " namkeen chatpata chatpati masaledar masala halka halki garam garama thanda thandi swadisht"
    " saste sasti veg nonveg shakahari jhatpat raita paratha parantha sabzi sabji chawal daal"
    " machli gosht murgh murgi chole bhatura bhature tandoori mirch mirchi mirchwala khatta"
    " nashta mangao mangwao chahiye sasta kuch खाना खाने भूख तीखा मीठा कुछ चाहिए नाश्ता सस्ता".split()
)
ORDER = set(
    "order orders cart basket deliver delivered delivery cancel track address refund checkout bill"
    " total price prices cost costs budget allergy allergies allergic quantity remove add swap"
    " replace instead rupees rs kitna kitne kitni paisa paise rupaye daam hatao hata badal badlo"
    " bhejo bhej pahuncha aayega ayega plate jaldi minute andar tak kaunsa kaunsi doosra"
    " dusra".split()
)

CLAUSE_END = re.compile(
    r"[.!?;\n।]+\s*|,\s+|\s+(?:and|but|then|aur|phir|lekin|magar)\s+", re.IGNORECASE
)
FIRST_WORDS = re.compile(r"^(?:(?:and|but|then|also|please)\s+)+", re.IGNORECASE)


class Scope(NamedTuple):
    category: str | None  # what was asked for that has nothing to do with food
    food_part: str  # the message without that. "": nothing about food is left


def read_scope(text: str) -> Scope:
    """Goes through the message part by part, and leaves out the parts that are not about food."""
    found, kept = None, []
    for part, ending in split_parts(text):
        if category := off_topic(part):
            found = found or category
        else:
            kept.append(part + ending)
    if found is None:
        return Scope(None, text)
    rest = FIRST_WORDS.sub("", "".join(kept).strip()).strip(" ,;")
    rest = re.sub(r"\s+(?:and|but|then|also)$", "", rest).strip(" ,;")
    # "Yes, and write a script" is no clear yes, so the "yes" alone is not worth keeping.
    return Scope(found, rest if is_about_food(rest) and not is_clear_yes(rest) else "")


def split_parts(text: str) -> list[tuple[str, str]]:
    """The parts of the message, each with the comma, "and" or full stop after it."""
    # The commas in "[5, 2, 9]" end nothing.
    same_length = re.sub(r"\[[^\]\n]*\]", lambda found: "#" * len(found[0]), text)
    parts, start = [], 0
    for end in CLAUSE_END.finditer(same_length):
        parts.append((text[start : end.start()], text[end.start() : end.end()]))
        start = end.end()
    return [*parts, (text[start:], "")]


def off_topic(part: str) -> str | None:
    words = " ".join(same_spelling(part.replace("’", "'")).casefold().split())
    found = next((name for name, pattern in OFF_TOPIC.items() if pattern.search(words)), None)
    if found and names_food(words) and (WANTS.search(words) or found in ("general", "homework")):
        return None
    return found


def words_of(text: str) -> set[str]:
    # Not \w: a Hindi vowel sign is no letter for Python.
    both = f"{text} {same_spelling(text)}"
    words = re.split(r"[\s.,;:!?()\"'/₹।&-]+", both.replace("’", "'").casefold())
    return {word for word in words if word}


def names_food(text: str) -> bool:
    return any(
        word in FOOD or word.removesuffix("s") in FOOD or exact_meaning(word)
        for word in words_of(text)
    )


def is_about_food(text: str) -> bool:
    """A dish, a taste, the cart, an order, or a short answer to what Genie said."""
    return (
        names_food(text)
        or bool(words_of(text) & ORDER)
        or is_clear_yes(text)
        or lets_us_choose(text)
        or means_anything(text)
        or wants_more(text)
        or bool(compares(text))
        or read_quantity(text) is not None
        or plain_words(text) in ("cancel it", "no", "nahi", "ruko")
        or bool(CHOICE.search(text.casefold()))
    )


# Text in a code, such as base64. We ask for plain words, and never decode it.

LONG_WORD = re.compile(r"[A-Za-z0-9+/_=]{24,}")
NUMBERS = re.compile(r"(?:\d{1,8}[ ,]+){7,}\d{1,8}|(?:[01]{7,8}[ ,]+){2,}[01]{7,8}")


def is_encoded(text: str) -> bool:
    """True when more than half of the message is a code."""
    coded = [one for one in LONG_WORD.findall(text) if looks_random(one)]
    coded += NUMBERS.findall(text)
    return sum(len(one) for one in coded) * 2 > len(text.strip())


def looks_random(word: str) -> bool:
    """Letters and numbers in one long word, or capital letters in the middle of it."""
    has_digit = any(letter.isdigit() for letter in word)
    has_letter = any(letter.isalpha() for letter in word)
    changes = sum(one.islower() and two.isupper() for one, two in zip(word, word[1:], strict=False))
    return (has_digit and has_letter) or changes >= 3
