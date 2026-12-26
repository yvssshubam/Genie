"""The chat page: read the chat, send a message, tap the confirm button, name a budget."""

import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.visitor import CurrentUserId, check_origin
from app.config import LONGEST_READ
from app.db.models import Conversation
from app.db.session import transaction
from app.genie.ai_state import state_now
from app.genie.waiter import opening_labels
from app.policy.chat_words import MAX_BUDGET, MIN_BUDGET
from app.policy.food_rules import ALLERGENS
from app.policy.wish_tags import WishName
from app.services import chat
from app.services.answers import CartAnswer
from app.services.chat import ChatPage
from app.services.errors import AppError
from app.services.profiles import require_profile

router = APIRouter(prefix="/api/chat", dependencies=[Depends(check_origin)])

# These signs turn the text around them, so that it reads as something else.
TURNS_TEXT = {*"\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"}


class NewMessage(BaseModel):
    """Only the newest message. The server has the rest, so a browser can't invent a history."""

    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    text: str = Field(min_length=1, max_length=LONGEST_READ)
    how: Literal["typed", "tapped", "spoken"] = "typed"


class SpokenWords(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    text: str = Field(min_length=1, max_length=LONGEST_READ)


class YesToOrder(BaseModel):
    is_yes: bool


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: int = Field(ge=1, le=2**31 - 1)  # the message with the preview card


class ChatBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    amount: Annotated[int, Field(ge=MIN_BUDGET, le=MAX_BUDGET)] | None


class DishFromChat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    dish_id: str = Field(max_length=64)
    replace_cart: bool = False  # the person's yes to clearing another restaurant's food


class OneWish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    name: WishName


class AllergyAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    allergens: list[Literal[tuple(ALLERGENS)]] = Field(min_length=1, max_length=len(ALLERGENS))
    answer: Literal["save", "this_chat"]


def clean(text: str) -> str:
    """Without control characters and broken letters, which Postgres can't save."""
    kept = (
        one
        for one in text
        if one == "\n" or (unicodedata.category(one) not in ("Cc", "Cs") and one not in TURNS_TEXT)
    )
    return "".join(kept).strip()


def show(db: Session, conversation: Conversation) -> ChatPage:
    page = chat.show_chat(db, conversation)
    page.ai_state = state_now()
    page.ai_available = page.ai_state == "ready"
    if not page.messages:
        profile = require_profile(db, conversation.user_id)
        page.choices = opening_labels(db, profile, page.budget)
    return page


@router.get("")
def open_chat(user_id: CurrentUserId) -> ChatPage:
    with transaction() as db:
        return show(db, chat.open_chat(db, user_id))


@router.post("/new", status_code=201)
def new_chat(user_id: CurrentUserId) -> ChatPage:
    with transaction() as db:
        return show(db, chat.new_chat(db, user_id))


@router.post("")
def send_message(body: NewMessage, user_id: CurrentUserId) -> StreamingResponse:
    # The AI libraries are slow to load, so only a message to Genie loads them. Not /mcp, and not
    # the chat of the first page.
    from app.genie.stream import HEADERS, stream_reply
    from app.genie.turn import start_turn

    text = clean(body.text)
    if not text:
        raise AppError(422, "INVALID_INPUT", "Please type a message.")
    turn = start_turn(user_id, body.conversation_id, text, body.how)
    return StreamingResponse(stream_reply(turn), media_type="text/event-stream", headers=HEADERS)


@router.post("/is-yes")
def is_yes(body: SpokenWords, user_id: CurrentUserId) -> YesToOrder:
    """Asked before spoken words are sent by themselves. It saves nothing and orders nothing."""
    with transaction() as db:
        conversation = chat.require_chat(db, user_id, body.conversation_id)
        return YesToOrder(is_yes=chat.is_yes_to_order(db, conversation, clean(body.text)))


@router.post("/confirm")
def confirm(body: Confirm, user_id: CurrentUserId) -> ChatPage:
    """The button on the preview card. It is a website route on purpose: no AI can call it."""
    with transaction() as db:
        return show(db, chat.tap_confirm(db, user_id, body.message_id))


@router.post("/budget")
def set_budget(body: ChatBudget, user_id: CurrentUserId) -> ChatPage:
    """The box on the page. No AI and no tool can set this."""
    with transaction() as db:
        conversation = chat.require_chat(db, user_id, body.conversation_id)
        chat.set_chat_budget(db, conversation, body.amount)
        return show(db, conversation)


@router.post("/allergy")
def answer_allergy(body: AllergyAnswer, user_id: CurrentUserId) -> ChatPage:
    """The two buttons of "Should I save it?". It is a website route on purpose: no AI and no typed
    message can change the food rules."""
    from app.genie.allergy_question import answer_by_tap

    with transaction() as db:
        answer_by_tap(db, user_id, body.conversation_id, body.allergens, body.answer)
        return show(db, chat.require_chat(db, user_id, body.conversation_id))


@router.post("/add")
def add_dish(body: DishFromChat, user_id: CurrentUserId) -> CartAnswer:
    """The Add button on a dish that the chat offered. The same checks as in the tool."""
    with transaction() as db:
        conversation = chat.require_chat(db, user_id, body.conversation_id)
        return chat.add_offered_dish(db, conversation, body.dish_id, body.replace_cart)


@router.post("/remove-wish")
def remove_wish(body: OneWish, user_id: CurrentUserId) -> ChatPage:
    """The ✕ on a tag, such as "Under ₹300". No AI is involved."""
    from app.genie import turn

    turn.remove_wish(user_id, body.conversation_id, body.name)
    with transaction() as db:
        return show(db, chat.require_chat(db, user_id, body.conversation_id))
