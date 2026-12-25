"""Reads and writes the chat's rows. What a message means is in chat.py."""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import ChatMessage, Conversation, Order, Preview
from app.policy.hinglish import Language
from app.policy.in_hinglish import say_in
from app.services.chat_state import after_order, lock_state, read_state, save_state


def newest_conversation(db: Session, user_id: UUID) -> Conversation | None:
    query = select(Conversation).filter_by(user_id=user_id)
    return db.scalar(query.order_by(Conversation.created_at.desc()).limit(1))


def note_genie_only(
    db: Session, user_id: UUID, add: Iterable[str] = (), remove: Iterable[str] = ()
) -> None:
    """Keeps the list of allergies that are on the cart because of Genie's chat alone. It is in
    the newest chat. Call it while the cart is locked, so the two always fit together."""
    if conversation := newest_conversation(db, user_id):
        state = lock_state(db, conversation)
        names = dict.fromkeys([*state.genie_only, *add])
        state.genie_only = [name for name in names if name not in remove]
        conversation.state = state.model_dump()
        db.flush()


def last_messages(db: Session, conversation_id: UUID, count: int) -> list[ChatMessage]:
    """The newest `count` messages, the oldest of them first."""
    query = select(ChatMessage).filter_by(conversation_id=conversation_id)
    return list(db.scalars(query.order_by(ChatMessage.id.desc()).limit(count)))[::-1]


def add_message(db: Session, conversation_id: UUID, role: str, text: str, **more) -> ChatMessage:
    message = ChatMessage(conversation_id=conversation_id, role=role, text=text, **more)
    db.add(message)
    db.flush()
    return message


def add_our_words(
    db: Session, conversation_id: UUID, language: Language, words: str, steps=(), **more
) -> ChatMessage:
    """Genie's message with the sentences of our own code. They are written in English, and saved
    in the language of the chat."""
    lines = [say_in(language, step) for step in steps]
    return add_message(db, conversation_id, "genie", say_in(language, words), steps=lines, **more)


def add_order_message(db: Session, preview: Preview, order: Order) -> None:
    """Writes "Order placed" in the chat that showed this preview, if it came from a chat. The
    wishes of that chat end here, or those of the newest chat for an order from another page.

    It is part of the same transaction as the order: both are saved, or nothing. So it also
    appears after a yes on the approval page, and never for an order that failed.
    """
    conversation_id = db.scalar(
        select(ChatMessage.conversation_id).filter_by(preview_id=preview.id).limit(1)
    )
    if conversation_id:
        conversation = db.get_one(Conversation, conversation_id)
    else:
        conversation = newest_conversation(db, preview.user_id)
    language: Language = "english"
    if conversation:
        state = read_state(conversation)
        language = state.language
        save_state(db, conversation, after_order(state))
    if conversation_id is None:
        return  # this preview was made by the cart page, or by Claude or Cursor
    dishes = ", ".join(f"{item['quantity']} {item['name']}" for item in preview.items)
    db.execute(
        insert(ChatMessage)
        .values(
            conversation_id=conversation_id,
            role="order",
            text=say_in(language, f"Order placed: {dishes}, ₹{order.total}"),
            order_id=order.id,
        )
        .on_conflict_do_nothing(index_elements=["order_id"])
    )


def move_preview(db: Session, old_id: UUID, new_id: UUID) -> None:
    """The address was added, so the chat now shows the new preview in the same place."""
    db.execute(
        update(ChatMessage).where(ChatMessage.preview_id == old_id).values(preview_id=new_id)
    )
