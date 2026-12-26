"""The words that Gnani reads aloud: Genie's newest answer, made here from the saved chat. So nobody
can make our server speak a text of their own.

The browser's own voice, our backup, gets the same words from web/src/voice/answerAloud.js. The
tests make both for every answer and compare them: change both together.
"""

import re
from typing import NamedTuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.policy.in_hinglish import say_in
from app.policy.safety import ALLERGEN_NOTE
from app.services.chat import ChatPage, MessageInfo, require_chat, show_chat
from app.services.errors import AppError
from app.services.order_answers import PreviewPage
from app.services.previews import preview_page
from app.services.profiles import require_profile

# dish_line() in app/genie/words.py
DISH_LINE = re.compile(
    r"\d+\. (?P<name>.+), ₹(?P<price>\d+)\. Spice (?P<spice>\d), about \d+ min\. "
    r"(?P<egg>Contains egg\. )?From .+, a .+ restaurant rated [\d.]+\. Dish rated [\d.]+\."
    r"(?: (?P<reason>.+))?"
)
ALLERGY_LINE = re.compile(r"No listed |Listed nahi hai: ")
DONE_LINE = re.compile(r"(?:Removed|Hata diya): ")
ABOUT_SAVING = re.compile(r"(?:Should I save (?:it|them)|(?:Ise|Inhe) save kar doon)\?$")
DIFFERENCE = re.compile("rated|cheapest|fastest|sabse", re.IGNORECASE)
OTHERS = ("Not these", "Show more")
# The page shows these questions in its own words.
SAID_BY_THE_PAGE = re.compile(
    r"Which ones? would you like\?|Would you like one of these\?|Or choose one of these:"
    r"|Kaunsi chahiye\?|Kaun kaunsi chahiye\?|Inmein se koi chahiye\?|Ya inmein se chuniye:"
)
# Only here the page asks it too: the same words as in pageFromChat.js
HAS_TO_ASK = re.compile(
    r"has more than one version|not sure which one you mean:|the closest:$"
    r"|ek se zyada version hain|kaunsi chahte hain:|Sabse kareeb yeh hain?:$"
    r"|These are your usuals:$|Last time you had these:$"
    r"|Yeh aapke usual hain:$|Pichli baar aapne yeh mangaya tha:$"
)
SAID_BY_THE_CHECKOUT = re.compile(
    r"Here is your order\.|Shall I order .+? for (?:exactly )?₹\d+\?|Your order is .+? for ₹\d+\."
    r"|Please type it in the box below\.|Yeh raha aapka order\."
    r"|Kya main .+? ₹\d+ mein order kar doon\?|Aapka order hai .+? ₹\d+ mein\."
    r"|Neeche wale box mein likhiye\."
    # As chats from before 27 December have it
    r"|Shall I place it for (?:exactly )?₹\d+\?|(?:Poore )?₹\d+ mein order kar doon\?"
)
NO_AI = {
    "Genie has used up": "I’ve used up today’s free AI. I’m back at 1:30 PM.",
    "Genie is very busy": "I’m very busy right now. Try again in a minute.",
    "Genie is not available": "I can’t chat right now. You can still tap a dish.",
    "Genie ka aaj ka free AI": "Aaj ka free AI khatam ho gaya. Main 1:30 PM par wapas aaunga.",
    "Genie abhi bahut busy": "Main abhi bahut busy hoon. Ek minute baad phir se try kijiye.",
    "Genie abhi available nahi": (
        "Abhi chat nahi ho sakti. Dish par tap aap ab bhi kar sakte hain."
    ),
}
TOTAL = {
    "english": "It comes from {}. The total is ₹{}.",
    "hinglish": "Yeh {} se aayega. Total ₹{} hai.",
}
TAP_TO_ORDER = {
    "english": "Tap the button to place the order.",
    "hinglish": "Order karne ke liye button dabaiye.",
}
RUPEES = {"english": "rupees", "hinglish": "rupaye"}
YOUR_ADDRESS = {"english": "your address", "hinglish": "aapka address"}


class Aloud(NamedTuple):
    text: str
    language: str


def newest_answer(
    db: Session, user_id: UUID, conversation_id: UUID, message_id: int, preview_id: UUID | None
) -> Aloud:
    """`message_id` is the answer on the page. It must be the newest one: only that one is read.
    `preview_id` is the order on the page, which can be newer than the one of the message."""
    page = show_chat(db, require_chat(db, user_id, conversation_id))
    last = page.messages[-1] if page.messages else None
    text = ""
    if last and last.id == message_id:
        order = preview_page(db, user_id, str(preview_id)) if preview_id else None
        text = answer_aloud(page, order, require_profile(db, user_id).address_text)
    if not text:
        raise AppError(404, "ANSWER_NOT_FOUND", "This is not Genie's newest answer.")
    return Aloud(text, page.language)


def answer_aloud(page: ChatPage, order: PreviewPage | None, address: str | None) -> str:
    """Never the steps, a link, an address or the long note about the kitchen."""
    lines = "\n".join(line for line in lines_of(page, order) if line)
    return for_the_ear(lines, page.language, [address, order.address_text if order else None])


def lines_of(page: ChatPage, order: PreviewPage | None) -> list[str]:
    last = page.messages[-1] if page.messages else None
    if last is None or last.role == "user":
        return []
    if last.role == "order":  # "Order placed: ..., ₹343"
        return [last.text]
    if last.preview_id:
        return order_lines(page.language, last, order) if order else [last.text]
    for start, words in NO_AI.items():
        if last.text.startswith(start):
            return [words]

    lines = [line for line in last.text.split("\n") if line.strip()]
    saving = [line for line in lines if ABOUT_SAVING.search(line)][-1:]  # at the end
    first_dish = next((at for at, line in enumerate(lines) if DISH_LINE.fullmatch(line)), None)
    before = " ".join(
        line
        for line in lines[:first_dish]
        if not DONE_LINE.match(line) and not ABOUT_SAVING.search(line)
    )
    if first_dish is not None:
        asked = [line for line in lines if SAID_BY_THE_PAGE.fullmatch(line)][-1:]
        heading = before.removesuffix(":")
        if asked and HAS_TO_ASK.search(before):
            heading = f"{heading}. {asked[0]}"
        return [heading, *dish_lines(page), *saving]
    if any(label not in OTHERS for label in page.choices):
        return [*split_question(before), *saving]
    return [before, *saving]


def order_lines(language: str, message: MessageInfo, order: PreviewPage) -> list[str]:
    news = SAID_BY_THE_CHECKOUT.sub("", message.text)
    return [
        " ".join(news.split()),
        *(
            f"{item.quantity} {short_line(item.name, item.line_total, item.spice_level)}"
            for item in order.items
        ),
        *order.notes,
        TOTAL[language].format(order.restaurant_name, order.total),
        order.question or TAP_TO_ORDER[language],
    ]


def dish_lines(page: ChatPage) -> list[str]:
    """The dishes on the page, and what stands below them."""
    offered = [(dish.name, dish.price) for dish in page.offered]
    for message in reversed(page.messages):
        if message.role == "order" or not offered:
            break
        lines = [line for line in message.text.split("\n") if line.strip()]
        found = [DISH_LINE.fullmatch(line) for line in lines]
        dishes = [dish for dish in found if dish and message.role == "genie"]
        if [(dish["name"], int(dish["price"])) for dish in dishes] == offered:
            after = lines[found.index(dishes[0]) + 1 :]
            numbered = (
                f"{number}, {short_line(dish['name'], dish['price'], dish['spice'])}"
                for number, dish in enumerate(dishes, 1)
            )
            return [*numbered, *notes_below(dishes, after)]
    return []


def notes_below(dishes: list[re.Match], after: list[str]) -> list[str]:
    """The allergy line first, then everything else that was said."""
    allergies = [line for line in after if ALLERGY_LINE.match(line)]
    with_egg = [dish["name"] for dish in dishes if dish["egg"]]
    egg = [f"Contains egg: {', '.join(with_egg)}."] if with_egg else []
    reasons = [
        f"{dish['name']}: {dish['reason']}"
        for dish in dishes
        if dish["reason"] and DIFFERENCE.search(dish["reason"])
    ]
    said = [
        line
        for line in after
        if not any(kind.match(line) for kind in (DISH_LINE, ALLERGY_LINE, DONE_LINE))
        and not line.endswith(":")
        and not SAID_BY_THE_PAGE.fullmatch(line)
        and not ABOUT_SAVING.search(line)
    ]
    return [*allergies, *egg, *reasons, *said]


def short_line(full_name: str, price: int | str, spice: int | str) -> str:
    """ "Veg Thali (Coastal) (Combo)" is read as "Veg Thali Coastal"."""
    name = " ".join(part.replace(")", "", 1) for part in full_name.split(" (")[:2])
    return f"{name}, ₹{price}, spice {spice}."


def split_question(text: str) -> list[str]:
    """What comes before the last question, the question, and the words after it."""
    sentences = re.split(r"(?<=[.?!])\s+", text)
    questions = [at for at, one in enumerate(sentences) if one.endswith("?")]
    if not questions:
        return [text]
    at = questions[-1]
    return [" ".join(sentences[:at]), sentences[at], " ".join(sentences[at + 1 :])]


def for_the_ear(text: str, language: str, addresses: list[str | None]) -> str:
    for note in (ALLERGEN_NOTE, say_in("hinglish", ALLERGEN_NOTE)):
        for sentence in re.split(r"(?<=\.) ", note):
            text = text.replace(sentence, "")
    for address in addresses:
        if address and address.strip():  # other people may be listening
            whole = rf"(?<![\w₹,.]){re.escape(address.strip())}(?!\w)"
            text = re.sub(whole, YOUR_ADDRESS[language], text, flags=re.IGNORECASE)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # [words](link)
    text = re.sub(r"(?:https?://|www\.)\S+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[*_`#]", "", text)
    text = re.sub(r" {2,}", " ", text)
    text = re.sub(r"^ | $", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{2,}", "\n", text)
    return re.sub(
        r"₹\s?(\d+(?:,\d{2,3})*)",
        lambda found: f"{found[1].replace(',', '')} {RUPEES[language]}",
        text,
    )
