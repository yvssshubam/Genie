""" "My usual", "the same as last time" and "what should I eat?". Pure rules: no database, no AI.

Our own code answers these, so an AI can't invent a past order. Only a message that says nothing
else is read here. "My usual and a coke" goes to the AI, which is told that it can't know the usual.
"""

import re
from typing import Literal

from app.policy.chat_words import is_clear_yes, plain_words
from app.policy.food_rules import exact_meaning
from app.policy.hinglish import same_spelling

PastOrder = Literal["usual", "last"]

HELLO_WORD = (
    r"(?:hey|hi|hello|genie|please|pls|ok|okay|yes|yeah|haan|ji|so|and|well|just|actually|now"
    r"|today|aaj|abhi|bhai|yaar|toh|to)"
)
HELLO = rf"(?:{HELLO_WORD} )*"
I_WANT = (
    r"(?:(?:(?:can|could|may) (?:i|you|we)(?: please)?|i would like|i'd like|i'll|i will|i want"
    r"|i need|mujhe|let me|have|give me|get me|bring me|show me|send me|order|get|repeat|take) )*"
)
# After it. The Hindi verbs say "do it", "give me" or "bring".
THEN = (
    r"(?: (?:please|pls|now|today|tonight|again|for me|thanks|genie|for (?:breakfast|lunch|dinner)"
    r"|order|kar do|karo|kar dijiye|kar dena|de do|do|dijiye|chahiye|khana hai|mangwa do|manga do"
    r"|mangao|mangwao|bhej do|la do|dikhao|batao|phir se|dobara|hi|na|hai|kya|ji|bhai|yaar))*"
)
THING = r"(?:order|dish|food|meal|thing|one|stuff)"
WHO = r"(?:i|we|main|hum)"
EAT = r"(?:eat|have|order|get)"
# "khata hoon", "mangwati hoon", "khate hain"
HABIT = r"(?:(?:khat|mangwat|mangat|mangaat|kart|let)[aie]|hoon|hu|hun|hain|order|kya)"

USUAL = (
    rf"(?:(?:my|the|our|mera|meri|apna|wahi|wohi) )*usual(?: {THING})?(?: wal[aei])?"
    rf"|(?:what is|what's|what was|do you know) (?:my|our|the) usual(?: {THING})?"
    rf"|what do {WHO} usually {EAT}|what {WHO} usually {EAT}"
    rf"|(?:(?:wahi|wohi|jo|main|hum|mera) )*(?:hamesha|humesha|aksar)"
    rf"(?: (?:wal[aei]|jais[aei]|{HABIT}))+"
)
WAS_LAST = r"(?:last|previous|pichli|pichle)"
LAST = (
    rf"(?:the )?same(?: {THING})?(?: as| like)? (?:my |the )?{WAS_LAST} (?:time|order|baar|bar)"
    r"|(?:the )?same as before"
    rf"|(?:what|the {THING}) {WHO} (?:had|ate|got|ordered) {WAS_LAST} time"
    rf"|what did {WHO} {EAT} {WAS_LAST} time"
    rf"|(?:(?:wahi|wohi|jo|main ne|maine|same) )*{WAS_LAST} (?:time|baar|bar)"
    r"(?: (?:jo|maine|main ne|wal[aei]|jais[aei]|khay[aie]|mangay[aie]|mangway[aie]|liy[aie]|kiya"
    r"|order|kya|th[aie]))+"
)
# "My last order" alone can also mean "where is it?", so one of these words has to be there.
AGAIN = (
    rf"(?:repeat|reorder|order again) (?:my |the )?{WAS_LAST} order"
    rf"|order (?:my |the )?{WAS_LAST} order again"
    r"|(?:mera |meri )?pichl[aei] order (?:phir se|dobara|repeat)(?: order)?"
)

MEALS = {
    "breakfast": "For breakfast",
    "nashta": "For breakfast",
    "nashte": "For breakfast",
    "lunch": "For lunch",
    "dinner": "For dinner",
    "tonight": "For dinner",
}
MEAL = rf"(?:{'|'.join(MEALS)})"
SUGGEST = r"(?:suggest|recommend|choose|pick)"
SOMETHING = r"(?:something|anything|some food|a dish)"
WHEN = rf"(?: (?:today|now|right now|please|genie|tonight|for {MEAL}|for me))*"
WHAT_TO_EAT = (
    rf"what (?:should|shall) {WHO} (?:eat|have|order|get|try){WHEN}"
    rf"|{WHO} (?:don't|do not|dont) know what to (?:eat|order|have){WHEN}"
    rf"|(?:can you )?{SUGGEST} {SOMETHING}(?: to eat)? for me{WHEN}"
    rf"|(?:can you )?{SUGGEST} me {SOMETHING}(?: to eat)?{WHEN}"
    rf"|what do you (?:suggest|recommend) for me{WHEN}"
    rf"|(?:(?:main|hum|mujhe|hume|{MEAL}|mein|ke liye|ko) )*kya "
    r"(?:khaun|khau|khaye|khayen|khana chahiye|order karun|order karu|mangaun|mangwaun)"
    rf"(?: (?:aaj|abhi|main|please|genie|yaar|bhai|{MEAL}|mein|ke liye))*"
    r"|mere liye kuch (?:suggest|recommend|choose) (?:karo|kar do|kijiye|kar dijiye)"
    r"|kuch (?:suggest|recommend|choose) (?:karo|kar do|kijiye|kar dijiye) mere liye"
)

ASKS_USUAL = re.compile(rf"{HELLO}{I_WANT}(?:{USUAL}){THEN}")
ASKS_LAST = re.compile(rf"{HELLO}{I_WANT}(?:{AGAIN}|(?:{LAST})){THEN}")
ASKS_WHAT = re.compile(rf"{HELLO}(?:{WHAT_TO_EAT})")
SMALL_TALK = re.compile(
    rf"(?:{HELLO_WORD}|no|nahi|thanks|thank you)(?: {HELLO_WORD})*"
    r"|(?:i'm|i am|we're|we are) (?:so |very |really )?hungry|(?:mujhe |bahut )*bhookh? lagi hai"
)

# "My usual, no peanuts". The allergy is saved before this is read.
PART_ENDS = re.compile(r"[.?!,;\n]+\s*|\s+(?:and|but|aur|par|lekin)\s+|\s+(?=(?:without|no)\s)")
ABOUT_ALLERGY = set(
    "no not without any or and i am i'm we allergic to have a an allergy se hai nahi mujhe bina ke"
    " tree please free contain".split()
)

SPEAKS_OF_IT = re.compile(
    r"\busual\b(?! budget)|\b(?:last|previous) time\b|\bpichl[aei] (?:baar|bar|order)\b"
    r"|\b(?:past|previous|earlier|old) orders?\b|\border history\b|\bordered before\b"
)
ADD_IT = re.compile(
    r"(?:(?:yes|yeah|ok|okay|sure|please|haan|ji) )*"
    r"(?:add (?:it|that|this)(?: to (?:my |the )?cart)?"
    r"|(?:cart (?:mein|me) )?(?:daal|dal) (?:do|dijiye))(?: (?:please|thanks|ji))*"
)


def asks_for_past_order(text: str) -> PastOrder | None:
    """ "usual": what they order most. "last": their newest order. None: something else, or more."""
    match said(text):
        case [one] if ASKS_LAST.fullmatch(one):
            return "last"
        case [one] if ASKS_USUAL.fullmatch(one):
            return "usual"
    return None


def asks_what_to_eat(text: str) -> bool:
    """They want our suggestion, for them. "Something nice" and "suggest something" are wishes that
    go to the AI, as before."""
    match said(text):
        case [one]:
            return bool(ASKS_WHAT.fullmatch(one))
    return False


def meal_said(text: str) -> str | None:
    """The part of the day that they name, in the words of day_parts.py. None: the clock counts."""
    words = plain_words(text.replace("?", " ")).split()
    return next((MEALS[word] for word in words if word in MEALS), None)


def said(text: str) -> list[str]:
    """The parts of the message, without a greeting and without an allergy."""
    words = same_spelling(text.replace("’", "'")).casefold()
    parts = [" ".join(part.split()) for part in PART_ENDS.split(words)]
    return [
        part
        for part in parts
        if part and not SMALL_TALK.fullmatch(part) and not is_only_an_allergy(part)
    ]


def is_only_an_allergy(part: str) -> bool:
    """ "No peanuts", "I'm allergic to nuts". Not "something with peanuts"."""
    others = [word for word in part.split() if not exact_meaning(word)]
    return len(others) < len(part.split()) and set(others) <= ABOUT_ALLERGY


def speaks_of_past_orders(text: str) -> bool:
    """The AI reads this message, and is told that it can't see any earlier order."""
    return bool(SPEAKS_OF_IT.search(plain_words(text)))


TAKE_OUT = re.compile(
    r"(?:(?:yes|yeah|ok|okay|sure|please|haan|ji) )*"
    r"(?:(?:take|get) (?:it|that|this) out|(?:remove|delete) (?:it|that|this)|(?:ise |isko |use )?"
    r"(?:hata|nikaal|nikal) (?:do|dijiye|dena))(?: (?:please|thanks|ji))*"
)


def takes_it_out(text: str) -> bool:
    """The yes to "Shall I take it out?"."""
    return is_clear_yes(text) or bool(TAKE_OUT.fullmatch(plain_words(text)))


def agrees_to_add(text: str) -> bool:
    """The yes to "Shall I add it to your cart?"."""
    return is_clear_yes(text) or bool(ADD_IT.fullmatch(plain_words(text)))
