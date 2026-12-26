"""The question "Should I save it?" after someone names an allergy in the chat.

The allergy counts at once, whatever they answer. The question is only about later:
- "Save to my food rules": it goes into the profile.
- "Only this chat": it ends when they start a new chat. But if they gave it to Claude or Cursor
  too, it stays until they remove it on the cart page.
- No answer: the same, and the page keeps the two buttons until a tap. Genie says the question once.

Only a tap on one of the two buttons can answer. No AI and no typed word can.
"""

from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import ChatMessage, Preview
from app.genie.words import list_words
from app.policy.food_rules import ALLERGENS
from app.services.cart_rows import lock_cart, save_chat_allergies
from app.services.chat import open_question, order_question, require_chat
from app.services.chat_rows import add_our_words, last_messages, note_genie_only
from app.services.chat_state import ChatState, lock_state, read_state, save_state
from app.services.errors import AppError
from app.services.previews import show_preview, why_closed
from app.services.profiles import add_allergens

TAP_A_BUTTON = (
    "To answer that, please tap one of the two buttons: a typed message can't change your food "
    "rules. If you meant something else, tell me in a few more words."
)


def note_new_ones(memory: ChatState, said: list[str], rules: list[str], on_cart: list[str]) -> None:
    """Keeps what to ask about: named in this chat, not asked yet, and not in the food rules.
    `on_cart`: they may have removed one there since."""
    memory.allergies_to_ask = [
        name
        for name in dict.fromkeys([*memory.allergies_to_ask, *said])
        if name in on_cart and name not in rules and name not in memory.allergies_asked
    ]


def ask_to_save(memory: ChatState) -> str:
    """The question for the end of Genie's message, or "" when there is none now.

    Never while an order waits for its yes, or while we ask if the cart may be cleared: a "yes"
    must have one meaning. Then it comes with a later message.
    """
    names = memory.allergies_to_ask
    if not names or memory.order_waits or memory.asked_to_clear:
        return ""
    memory.allergies_to_ask = []
    memory.allergies_asked += names
    memory.allergy_question = list(dict.fromkeys([*memory.allergy_question, *names]))
    memory.asked_to_save = True
    words, are_many = in_words(names)
    if are_many:
        return f"You mentioned {words}, which aren't in your food rules. Should I save them?"
    return f"You mentioned {words}, which isn't in your food rules. Should I save it?"


def in_words(names: list[str]) -> tuple[str, bool]:
    """ "peanut and tree nuts", and if that is more than one thing."""
    words = [ALLERGENS[name].lower() for name in names]
    return list_words(words, "and"), len(words) > 1 or words[0].endswith("s")


def answer_by_tap(
    db: Session,
    user_id: UUID,
    conversation_id: UUID,
    allergens: list[str],
    answer: Literal["save", "this_chat"],
) -> None:
    """One of the two buttons. `allergens` are those that the person read in the question, so an
    old browser tab can't save something else."""
    conversation = require_chat(db, user_id, conversation_id)
    cart = lock_cart(db, user_id)  # a second tap waits here, and then reads what the first one did
    db.refresh(conversation)
    memory = read_state(conversation)
    if not allergens or allergens != open_question(db, user_id, memory):
        raise AppError(
            409,
            "QUESTION_CLOSED",
            "This question is not open any more. You can save allergies in My food rules.",
        )
    words, are_many = in_words(allergens)
    order = None
    if answer == "save":
        # Into the profile and off the cart, together. So it is in one place, and never in none.
        add_allergens(db, user_id, allergens)
        left = [name for name in cart.avoid_allergens if name not in allergens]
        save_chat_allergies(db, cart, left)
        note_genie_only(db, user_id, remove=allergens)
        text = f"Saved: {words} {'are' if are_many else 'is'} in My food rules now."
        memory.order_waits = False  # with new food rules, an order must be checked again
    else:
        text = words_for_this_chat(allergens, lock_state(db, conversation).genie_only)
        order = order_on_screen(db, conversation_id)  # nothing about it has changed
    memory.allergy_question, memory.asked_to_save = [], False
    save_state(db, conversation, memory)
    if order is None:
        add_our_words(db, conversation_id, memory.language, text)
        return
    if why_closed(db, user_id, order.preview_id):  # the cart was changed in another tab
        add_our_words(db, conversation_id, memory.language, text)
        return
    preview = db.get_one(Preview, order.preview_id)
    text = f"{text}\n{order_question(show_preview(preview, 'human'))}"
    more = {"preview_id": preview.id, "asks_again": order.asks_again}
    add_our_words(db, conversation_id, memory.language, text, **more)


def order_on_screen(db: Session, conversation_id: UUID) -> ChatMessage | None:
    """The last message, when it shows an order that waits for its yes."""
    last = last_messages(db, conversation_id, 1)
    return last[0] if last and last[0].preview_id else None


def words_for_this_chat(allergens: list[str], genie_only: list[str]) -> str:
    """Says "only in this chat" only about those that really end with it."""
    parts = []
    if ending := [name for name in allergens if name in genie_only]:
        parts.append(f"OK, I leave out every dish with {in_words(ending)[0]}, only in this chat.")
    if staying := [name for name in allergens if name not in genie_only]:
        words, are_many = in_words(staying)
        was, it, stays = ("were", "they", "stay") if are_many else ("was", "it", "stays")
        them = "them" if are_many else "it"
        start = "" if ending else f"OK, I won't save {them}. "
        parts.append(
            f"{start}{words.capitalize()} {was} also given outside this chat, so {it} {stays} "
            f"until you remove {them} on the cart page."
        )
    return " ".join(parts)
