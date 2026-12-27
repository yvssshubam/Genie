"""The words that Gnani reads aloud: Genie's newest answer, made here from the saved chat. So nobody
can make our server speak a text of their own.

They are short: a dish is its name and its price, and then comes the question. The rest of the
answer stays on the screen. Two dishes with the same name and price also get their size.

The browser's own voice, our backup, gets the same words from web/src/voice/answerAloud.js. The
tests make both for every answer and compare them: change both together.
"""

import re
from collections import Counter
from typing import NamedTuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.services.chat import ChatPage, MessageInfo, require_chat, show_chat
from app.services.errors import AppError
from app.services.order_answers import PreviewPage
from app.services.previews import preview_page
from app.services.profiles import require_profile

# dish_line() in app/genie/words.py
DISH_LINE = re.compile(
    r"\d+\. (?P<name>.+), ₹(?P<price>\d+)\. Spice \d, about \d+ min\. (?:Contains egg\. )?"
    r"From (?P<place>.+), a .+ restaurant rated [\d.]+\. Dish rated [\d.]+\.(?: .+)?"
)
DONE_LINE = re.compile(r"(?:Removed|Hata diya): ")
SENTENCE_END = re.compile(r"(?<=[.?!])\s+")
OR_CHOOSE = ("Or choose one of these:", "Ya inmein se chuniye:")
# Sentences of our own code around the dishes and beside an order. They are only on the screen.
# test_voice.py has each of them in both languages.
NOT_SAID = re.compile(
    "|".join(
        (
            r"Your usual is .+ from .+, ₹\d+\.|Aapka usual hai .+ se, ₹\d+\.",
            # With a number it stays: a yes adds as many
            r"Last time you had (?!\d).+ from .+\.|Pichli baar aapne (?!\d).+, .+ se mangaya tha\.",
            r"Today (?:it|one) costs ₹\d+\.|Aaj (?:iska|ek ka) price ₹\d+ hai\.",
            r"You might like (?:these|this one)\.|Yeh aapko pasand aa sakt[ae] hain?\.",
            r".+, based on your .+\.|.+, the best rated that fit your food rules\.",
            r".+, aapke .+ ke hisaab se\.|.+, sabse achhi rating wali dishes jo .+ se hain\.",
            r"\d+ more restaurants? ha(?:s|ve) it\.|Yeh \d+ aur restaurants? mein hai\.",
            r"\d+ more versions? (?:is|are) on the menu\.|Menu mein \d+ aur version hain?\.",
            r"You have seen every restaurant that has it\.|These are other sizes\.",
            r"Jin restaurants mein yeh hai, .+ dekh chuke hain\.|Yeh doosre size hain\.",
            r"Only desserts match\.|Sirf desserts milte hain\.",
            r"(?:This one takes|These take) longer: .+|(?:Ismein|Inmein) zyada time lagega: .+",
            r"Only one place has this right now\.|Abhi yeh sirf ek jagah hai\.",
            r".+ rated [\d.]+ out of 5, which is on the lower side\.",
            r".+ rating 5 mein se [\d.]+ hai, jo thodi kam hai\.",
            r"These have lower ratings: .+|Inki rating thodi kam hai: .+",
            r"(?:This restaurant is|These restaurants are) in .+, far from you in .+\.",
            r"Yeh restaurants? .+ mein hain?, aapke .+ se door\.",
            r"Also avoiding: .+|You haven't told us about any allergies\.",
        )
    )
)
SAID_BY_THE_CHECKOUT = re.compile(
    r"Here is your order\.|Shall I order .+? for (?:exactly )?₹\d+\?|Your order is .+? for ₹\d+\."
    r"|Please type it in the box below\.|Yeh raha aapka order\."
    r"|Kya main .+? ₹\d+ mein order kar doon\?|Aapka order hai .+? ₹\d+ mein\."
    r"|Neeche wale box mein likhiye\."
    # As chats from before 27 December have it
    r"|Shall I place it for (?:exactly )?₹\d+\?|(?:Poore )?₹\d+ mein order kar doon\?"
    # Above the budget. The dishes come right after
    r"|Here is your order: .+?\.(?= The total is ₹)|Yeh raha aapka order: .+?\.(?= Total ₹)"
    # The total comes right after
    r"|The total went up from ₹\d+ to ₹\d+\.|Total ₹\d+ se badhkar ₹\d+ ho gaya\."
)
# With the difference. It is said in the place of the total, and only when its total is still true.
OVER_BUDGET = re.compile(
    r"The total is ₹(?P<total>\d+), ₹\d+ over (?:your ₹\d+ budget|the ₹\d+ you named)\."
    r"(?: Is that okay\?)?"
    r"|Total ₹(?P<total_hinglish>\d+) hai, aapke (?:₹\d+ ke budget|bataye ₹\d+) se ₹\d+ upar\."
    r"(?: Chalega\?)?"
)
# A dish picked from the list: see picked_question() in chat.py. It is read as it is, while its
# total is still true.
PICKED = re.compile(
    r"^(?:.+ from .+, total ₹(?P<total>\d+)\. Shall I order (?:it|them)\?"
    r"|.+ se .+, total ₹(?P<total_hinglish>\d+)\. Order kar doon\?)$",
    re.MULTILINE,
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
TOTAL = {"english": "The total is ₹{}.", "hinglish": "Total ₹{} hai."}
TAP_TO_ORDER = {
    "english": "Tap the button to place the order.",
    "hinglish": "Order karne ke liye button dabaiye.",
}
FROM = {"english": "{name} from {place}", "hinglish": "{place} ka {name}"}
YOUR_ADDRESS = {"english": "your address", "hinglish": "aapka address"}

# In every answer: what is left out, and shorter words
SHORTER = (
    # The standing note about allergens. "No listed peanut in Rasmalai." is an answer, and it stays.
    (r"(?:No listed [^.\n]+\. )?This comes from the restaurant's allergen list\.", ""),
    (r"We don't know if the food touches other food in the kitchen\.", ""),
    (r"(?:Listed nahi hai: [^.\n]+\. )?Yeh restaurant ki allergen list se hai\.", ""),
    (r"Hamein nahi pata ki kitchen mein yeh khana doosre khane ko chhoota hai ya nahi\.", ""),
    (r", which (?:isn't|aren't) in your food rules(?=\.)", ""),
    (r", jo aapke food rules mein nahi hain?(?=\.)", ""),
    (r"\bKaunsi chahiye\?", "Kaunsa chahiye?"),
)
SIZES = ("Combo", "Large", "Regular", "Special", "Coastal")  # what the dataset has in brackets
SIZE = rf" \((?:{'|'.join(SIZES)})\)"
CAPITALS = r"(?:[A-Z][A-Za-z'-]* )*[A-Z][A-Za-z'-]*"  # "Masala Dosa"
OUT_OF = {"english": r"\1 out of \2", "hinglish": r"\2 mein se \1"}
AND = {"english": " and ", "hinglish": " aur "}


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
    addresses = [address, order.address_text if order else None]
    spoken = [for_the_ear(line, page.language, addresses) for line in lines_of(page, order)]
    return " ".join(line for line in spoken if line)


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

    lines = [one for one in last.text.split("\n") if one.strip() and not DONE_LINE.match(one)]
    dishes = [dish for line in lines if (dish := DISH_LINE.fullmatch(line))]
    if not dishes:
        return lines
    names = iter(dish_lines(page.language, dishes))
    return [next(names) if DISH_LINE.fullmatch(line) else around_dishes(line) for line in lines]


def order_lines(language: str, message: MessageInfo, order: PreviewPage) -> list[str]:
    over = OVER_BUDGET.search(message.text)
    is_true = over and str(order.total) in over.groups()
    picked = PICKED.search(message.text)
    news = OVER_BUDGET.sub("", SAID_BY_THE_CHECKOUT.sub("", PICKED.sub("", message.text)))
    if picked and str(order.total) in picked.groups() and not order.question:
        notes = [around_dishes(note) for note in order.notes]
        return [*news.split("\n"), *notes, picked[0], TAP_TO_ORDER[language]]
    return [
        *news.split("\n"),
        ", ".join(f"{item.quantity} {item.name}" for item in order.items),
        *(around_dishes(note) for note in order.notes),
        over[0] if is_true else TOTAL[language].format(order.total),
        order.question or TAP_TO_ORDER[language],
    ]


def around_dishes(line: str) -> str:
    """The sentences that are said. A heading, such as "These are the closest:", is not."""
    if line in OR_CHOOSE:
        return line
    sentences = SENTENCE_END.split(line)
    return " ".join(
        one for one in sentences if not one.endswith(":") and not NOT_SAID.fullmatch(one)
    )


def dish_lines(language: str, dishes: list[re.Match]) -> list[str]:
    """ "Masala Dosa, ₹272." With the same name and price twice, the size is said too: "Large
    Masala Dosa". With the same size too, the restaurant."""
    names = [dish["name"].split(" (")[0] for dish in dishes]
    prices, places = [dish["price"] for dish in dishes], [dish["place"] for dish in dishes]

    same = Counter(zip(names, prices, strict=True))
    names = [
        size_first(dish["name"]) if same[name, dish["price"]] > 1 else name
        for name, dish in zip(names, dishes, strict=True)
    ]
    same = Counter(zip(names, prices, strict=True))
    same_place = Counter(zip(names, prices, places, strict=True))
    lines = []
    for name, price, place in zip(names, prices, places, strict=True):
        if same[name, price] > same_place[name, price, place]:
            name = FROM[language].format(name=name, place=place)
        lines.append(f"{name}, ₹{price}.")
    return lines


def size_first(full_name: str) -> str:
    """ "Masala Dosa (Large)" becomes "Large Masala Dosa"."""
    name, *sizes = full_name.replace(")", "").split(" (")
    return " ".join([*sizes, name])


def for_the_ear(text: str, language: str, addresses: list[str | None]) -> str:
    """One line of an answer as plain words, without brackets, colons or symbols."""
    for words, shorter in SHORTER:
        text = re.sub(words, shorter, text)
    for address in addresses:
        if address and address.strip():  # other people may be listening
            whole = rf"(?<![\w₹,.]){re.escape(address.strip())}(?!\w)"
            text = re.sub(whole, YOUR_ADDRESS[language], text, flags=re.IGNORECASE)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # [words](link)
    text = re.sub(r"(?:https?://|www\.)\S+", "", text, flags=re.IGNORECASE)
    return without_symbols(without_brackets(text), language)


def without_brackets(text: str) -> str:
    names = re.findall(CAPITALS, text)

    def one_name(found: re.Match) -> str:
        return size_first(found[0]) if names.count(found[1]) > 1 else found[1]

    text = re.sub(rf"({CAPITALS})(?:{SIZE})+", one_name, text)
    text = re.sub(SIZE, "", text, flags=re.IGNORECASE)
    if re.search(r"Did you mean|Kya aapka matlab", text):  # "(Chaat, rated 4.2, closed right now)"
        text = re.sub(r" \([^()]*, rated [0-9.]+(, closed right now)?\)", r"\1", text)
    text = re.sub(r"\s*\(([^()]*)\)(?=\s+[A-Za-z0-9])", r", \1,", text)
    return re.sub(r"\s*\(([^()]*)\)", r", \1", text)


def without_symbols(text: str, language: str) -> str:
    text = re.sub(r"^\s*[-•*–—]\s+", "", text)  # a list
    text = re.sub(
        r"₹\s?([0-9]+(?:,[0-9]{2,3})*)", lambda found: found[1].replace(",", "") + " rupees", text
    )
    text = text.replace(" rupees budget", " rupee budget")
    text = re.sub(r"([0-9.]*[0-9]) ?/ ?(5|10)\b", OUT_OF[language], text)  # a rating or a spice
    text = re.sub(r"([0-9]) ?%", r"\1 percent", text)
    text = re.sub(r"\s*&\s*", AND[language], text)
    text = re.sub(r"([0-9]) ?[–—] ?([0-9])", r"\1-\2", text)
    text = re.sub(r"\s*[–—]\s*|\s+-\s+", ", ", text)
    text = re.sub(r"([0-9]):([0-9])", r"\1 \2", text)  # 1:30 PM
    text = re.sub(r"\s*[:;]", ",", text)
    text = re.sub(r"[^\w\s.,?!'’\u0900-\u097F-]|_", " ", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r" (?=[.,?!])", "", text)
    text = re.sub(r",+(?=[.,?!])", "", text)
    text = re.sub(r"^[\s.,]+|[\s,]+$", "", text)
    return text if not text or text[-1] in ".?!।" else f"{text}."
