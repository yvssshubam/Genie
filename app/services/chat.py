"""The chat with Genie: what is saved, what the page shows, and the person's yes.

There is no AI in this file. Everything that can place an order or move a limit is decided here.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.models import ChatMessage, Conversation, Preview
from app.policy.approval import REASON_IN_WORDS, approval_reasons
from app.services.chat_rows import add_message, last_messages, newest_conversation
from app.services.errors import AppError
from app.services.orders import approve_and_place, order_of
from app.services.previews import ApprovalMethod, require_open_preview
from app.services.profiles import require_profile

SHOWN_MESSAGES = 100


class ShownDish(BaseModel):
    """A dish that Genie offered, so that "the second one" has a meaning later."""

    dish_id: str
    name: str
    price: int
    restaurant_id: str
    restaurant_name: str
    spice_level: int = 0


class Choice(BaseModel):
    """A button under Genie's last message. A tap, or the same words typed, needs no AI."""

    label: str
    # search: does `search`. anything: the same, with each pick from another cuisine.
    # more: the last search again, without the dishes shown so far. ask: asks what they like.
    how: Literal["search", "anything", "more", "ask"] = "search"
    search: dict = {}  # inputs of search_restaurants


class ChatState(BaseModel):
    """What this chat remembers. Our code writes it, never the AI."""

    results: list[ShownDish] = []  # the last dishes offered, in the order they were shown
    budget: int | None = None  # named in this chat. None: the profile's budget counts
    budget_asked: bool = False  # "keep to your usual budget?" is asked once in a chat
    budget_open: bool = False  # our last message asked it, so "500" alone is an answer
    choices: list[Choice] = []  # the buttons under the last message
    last_search: dict | None = None  # its inputs, for "not these" and "less spicy"
    picks_are: str = "dishes"  # what the last search showed: see app/policy/picks.py
    seen: list[str] = []  # ids of all dishes shown for that search
    refusals: int = 0  # how often they said "not these" to it
    asked: dict | None = None  # we asked what they like: the limits they had given already
    asked_about: str | None = None  # the word we asked about, such as "light"
    low_ratings_said: list[str] = []  # restaurants whose low rating was said in this chat
    allergy_note_said: str | None = None


class MessageInfo(BaseModel):
    id: int
    role: str
    text: str
    steps: list[str]
    preview_id: str | None
    asks_again: bool
    order_id: str | None
    created_at: datetime


class ChatPage(BaseModel):
    conversation_id: str
    messages: list[MessageInfo]
    budget: int | None  # the limit that counts now
    is_chat_budget: bool  # named in this chat, and not the profile's
    choices: list[str]  # the buttons under the last message
    ai_available: bool = True


# The chat itself


def open_chat(db: Session, user_id: UUID) -> Conversation:
    """The person's newest chat, or their first one."""
    require_profile(db, user_id)
    return newest_conversation(db, user_id) or new_chat(db, user_id)


def new_chat(db: Session, user_id: UUID) -> Conversation:
    """An empty chat. The cart and its allergies stay; a budget named in the old chat doesn't."""
    require_profile(db, user_id)
    conversation = Conversation(user_id=user_id, state={})
    db.add(conversation)
    db.flush()
    return conversation


def require_chat(db: Session, user_id: UUID, conversation_id: UUID) -> Conversation:
    """Someone else's chat gives the same answer as one that doesn't exist."""
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise AppError(404, "CHAT_NOT_FOUND", "We can't find this chat. Please reload the page.")
    return conversation


def read_state(conversation: Conversation) -> ChatState:
    return ChatState.model_validate(conversation.state)


def save_state(db: Session, conversation: Conversation, state: ChatState) -> None:
    conversation.state = state.model_dump()
    db.flush()


def show_chat(db: Session, conversation: Conversation) -> ChatPage:
    state = read_state(conversation)
    messages = last_messages(db, conversation.id, SHOWN_MESSAGES)
    # A preview can be in two messages, such as the second question. Only the last one shows it.
    newest = {message.preview_id: message.id for message in messages if message.preview_id}
    return ChatPage(
        conversation_id=str(conversation.id),
        messages=[
            MessageInfo(
                id=message.id,
                role=message.role,
                text=message.text,
                steps=message.steps,
                preview_id=(
                    str(message.preview_id)
                    if newest.get(message.preview_id) == message.id
                    else None
                ),
                asks_again=message.asks_again,
                order_id=str(message.order_id) if message.order_id else None,
                created_at=message.created_at,
            )
            for message in messages
        ],
        budget=current_budget(db, conversation, state),
        is_chat_budget=state.budget is not None,
        choices=[choice.label for choice in state.choices],
    )


# The budget of this chat


def current_budget(db: Session, conversation: Conversation, state: ChatState) -> int | None:
    return state.budget or require_profile(db, conversation.user_id).budget


def set_chat_budget(db: Session, conversation: Conversation, amount: int | None) -> None:
    """From the box on the page. None goes back to the profile's budget, which never changes."""
    state = read_state(conversation)
    state.budget = amount
    state.budget_asked = True
    save_state(db, conversation, state)


def above_budget(budget: int | None) -> str:
    """Said in the first preview, and again in the second question."""
    return f"This order is above your budget of ₹{budget}."


# The yes


def say_yes(db: Session, user_id: UUID, message: ChatMessage, method: ApprovalMethod) -> None:
    """A person's yes to the preview that `message` shows, typed or by the button.

    A normal order is placed. One that is over 2,000 or over the budget is not: the first yes
    leads to a second question with the exact amount, and only the yes to that one places it.
    The answer is a new message in the chat.
    """
    confirmation_id = str(message.preview_id)
    preview = require_open_preview(db, user_id, confirmation_id)
    if order_of(db, preview):
        return  # a second tap: the chat already says that the order is placed
    conversation = db.get_one(Conversation, message.conversation_id)
    budget = current_budget(db, conversation, read_state(conversation))
    reasons = approval_reasons(preview.total, budget)
    if reasons and not message.asks_again:
        ask_again(db, message, preview, reasons, budget)
        return
    approve_and_place(db, user_id, confirmation_id, method, reasons)


def ask_again(
    db: Session, message: ChatMessage, preview: Preview, reasons: list[str], budget: int | None
) -> None:
    last = last_messages(db, message.conversation_id, 1)[0]
    if last.asks_again and last.preview_id == preview.id:
        return  # a double tap on the first button must not count as the second yes
    words = [
        above_budget(budget) if reason == "OVER_BUDGET" else REASON_IN_WORDS[reason]
        for reason in reasons
    ]
    add_message(
        db,
        message.conversation_id,
        "genie",
        f"{' '.join(words)} Shall I place it for exactly ₹{preview.total}?",
        preview_id=preview.id,
        asks_again=True,
    )


def tap_confirm(db: Session, user_id: UUID, message_id: int) -> Conversation:
    """The button on the preview card. It belongs to one message, so each tap is one yes."""
    message = db.get(ChatMessage, message_id)
    if message is None or message.preview_id is None:
        raise AppError(404, "CHAT_NOT_FOUND", "We can't find this order. Please reload the page.")
    conversation = require_chat(db, user_id, message.conversation_id)
    say_yes(db, user_id, message, "button")
    return conversation
