"""The chat page: read the chat, send a message, tap the confirm button, name a budget."""

import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.visitor import CurrentUserId, check_origin
from app.db.models import Conversation
from app.db.session import transaction
from app.policy.chat_words import MAX_BUDGET, MIN_BUDGET
from app.policy.food_rules import ALLERGENS
from app.policy.wish_tags import WishName
from app.services import chat
from app.services.chat import ChatPage
from app.services.errors import AppError

router = APIRouter(prefix="/api/chat", dependencies=[Depends(check_origin)])

LONGEST_MESSAGE = 1000


class NewMessage(BaseModel):
    """Only the newest message. The server has the rest, so a browser can't invent a history."""

    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    text: str = Field(min_length=1, max_length=LONGEST_MESSAGE)


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: int = Field(ge=1, le=2**31 - 1)  # the message with the preview card


class ChatBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    amount: Annotated[int, Field(ge=MIN_BUDGET, le=MAX_BUDGET)] | None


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
    kept = (one for one in text if one == "\n" or unicodedata.category(one) not in ("Cc", "Cs"))
    return "".join(kept).strip()


def show(db: Session, conversation: Conversation) -> ChatPage:
    # The AI libraries are slow to load, and /mcp never needs them. So only the chat loads them.
    from app.genie.stream import state_now

    page = chat.show_chat(db, conversation)
    page.ai_available = state_now() == "ready"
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
    from app.genie.stream import HEADERS, stream_reply
    from app.genie.turn import start_turn

    text = clean(body.text)
    if not text:
        raise AppError(422, "INVALID_INPUT", "Please type a message.")
    turn = start_turn(user_id, body.conversation_id, text)
    return StreamingResponse(stream_reply(turn), media_type="text/event-stream", headers=HEADERS)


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


@router.post("/remove-wish")
def remove_wish(body: OneWish, user_id: CurrentUserId) -> ChatPage:
    """The ✕ on a tag, such as "Under ₹300". No AI is involved."""
    from app.genie import turn

    turn.remove_wish(user_id, body.conversation_id, body.name)
    with transaction() as db:
        return show(db, chat.require_chat(db, user_id, body.conversation_id))
