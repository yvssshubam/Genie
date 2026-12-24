"""One message to Genie, from the moment it arrives until the answer is saved.

start_turn() runs before any AI. It saves the message, reads a yes or a budget from it, and
collects what the AI may know. finish_turn() saves the answer.
"""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ChatMessage, Order
from app.db.session import transaction
from app.policy.chat_words import chosen_number, is_clear_yes, read_budget
from app.services import cart
from app.services.answers import CartAnswer
from app.services.chat import (
    ChatState,
    above_budget,
    current_budget,
    read_state,
    require_chat,
    save_state,
    say_yes,
)
from app.services.chat_rows import add_message, last_messages
from app.services.errors import AppError
from app.services.orders import status_of
from app.services.previews import ASK_ADDRESS
from app.services.tokens import create_token, end_token

MESSAGES_FOR_THE_AI = 10


@dataclass
class Turn:
    """What is known about the message that is being answered."""

    user_id: UUID
    conversation_id: UUID
    text: str
    # Never name this "state": Pydantic AI's adapter fills a field with that name from the browser.
    memory: ChatState
    budget: int | None = None  # the limit of this chat, or the profile's
    answered: bool = False  # our own code answered: no AI is needed
    history: list[tuple[str, str]] = field(default_factory=list)  # (role, text), oldest first
    note: str = ""  # the saved state in words, for the AI
    token: str = ""  # for /mcp, for this message only

    # Filled in while the AI works
    reply: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    lines: dict[str, str] = field(default_factory=dict)  # tool call id to its readable line
    tool_calls: int = 0
    preview: dict | None = None
    preview_call: str = ""  # the id of the tool call that brought the preview
    left_out: str = (
        ""  # something they asked for is not in the cart, so no preview: what the AI reads
    )
    failed_calls: set[str] = field(default_factory=set)  # ids of the tool calls that failed
    notes: list[str] = field(default_factory=list)  # our code must say these before the yes
    used_default_budget: bool = False
    ai_model: str | None = None
    ai_number: int = 0  # the place of that AI in the order. Those before it have failed


def start_turn(user_id: UUID, conversation_id: UUID, text: str) -> Turn:
    with transaction() as db:
        conversation = require_chat(db, user_id, conversation_id)
        before = last_messages(db, conversation_id, MESSAGES_FOR_THE_AI - 1)
        add_message(db, conversation_id, "user", text)

        state = read_state(conversation)
        if amount := read_budget(text, was_asked=state.budget_open):
            state.budget = amount
        state.budget_open = False
        save_state(db, conversation, state)
        turn = Turn(user_id, conversation_id, text, state)

    # The preview on the screen is the one in the last message. Anything said after it closes it.
    on_screen = before[-1] if before and before[-1].preview_id else None
    if on_screen and is_clear_yes(text):
        answer_yes(turn, on_screen)
        return turn

    with transaction() as db:
        conversation = require_chat(db, user_id, conversation_id)
        turn.budget = current_budget(db, conversation, state)
        turn.history = [(one.role, one.text) for one in before if one.role != "order" and one.text]
        turn.note = write_note(turn, cart.view_cart(db, user_id), latest_order(db, user_id))
        turn.token = create_token(db, user_id, "genie")
    return turn


def answer_yes(turn: Turn, on_screen: ChatMessage) -> None:
    """The typed yes. No AI reads it, so it also works when the AI quota is used up."""
    turn.answered = True
    try:
        with transaction() as db:
            say_yes(db, turn.user_id, on_screen, "typed")
    except AppError as error:
        needs_address = error.code == "ADDRESS_REQUIRED"
        words = f"I didn't place the order. {error.message} Shall I check your order again?"
        if needs_address:  # the question was asked already
            words = "I didn't place the order yet. Please type the address on the card."
        with transaction() as db:
            add_message(
                db,
                turn.conversation_id,
                "genie",
                words,
                preview_id=on_screen.preview_id if needs_address else None,
            )


def latest_order(db: Session, user_id: UUID) -> tuple[Order, str] | None:
    query = select(Order).filter_by(user_id=user_id).order_by(Order.placed_at.desc()).limit(1)
    order = db.scalar(query)
    return (order, status_of(db, order)) if order else None


def write_note(turn: Turn, cart_now: CartAnswer, order: tuple[Order, str] | None) -> str:
    """The saved state, for the AI. It never holds the person's name or address."""
    lines = []
    shown = turn.memory.results
    for number, dish in enumerate(shown, start=1):
        lines.append(
            f"Dish {number} that you offered: {dish.name}, ₹{dish.price}, {dish.restaurant_name} "
            f"(dish_id {dish.dish_id}, restaurant_id {dish.restaurant_id})"
        )
    if number := chosen_number(turn.text, len(shown)):
        lines.append(f"In the newest message the person means dish {number}.")
    for item in cart_now.items:
        lines.append(f"In the cart: {item.quantity} {item.name} (dish_id {item.dish_id})")
    if not cart_now.items:
        lines.append("The cart is empty.")
    if cart_now.avoid_allergens:
        lines.append(f"Allergies said in chat: {', '.join(cart_now.avoid_allergens)}")
    if turn.budget:
        lines.append(f"Budget for one order: ₹{turn.budget}")
    if order:
        row, status = order
        lines.append(f"Latest order: order_id {row.id}, {row.restaurant_name}, {status}")
    return "\n".join(lines)


def closing_words(turn: Turn) -> str:
    """The question at the end, when there is one. Our code writes it, never the AI, so that a
    "yes" can only be an answer to exactly this question."""
    if turn.preview:
        total, question = turn.preview["total"], turn.preview["question"]
        words = [] if question else ["Here is your order."]
        if turn.budget and total > turn.budget:
            words.append(above_budget(turn.budget))
        # A missing address is asked here only. The card has just the box for it. An address typed
        # in the chat would go to the AI, so we say where to type it.
        if question == ASK_ADDRESS:
            question += " Please type it in the box below."
        words.append(question or f"Shall I place it for ₹{total}?")
        return "\n".join([*turn.notes, " ".join(words)])
    if turn.used_default_budget and not turn.memory.budget_asked:
        turn.memory.budget_asked = turn.memory.budget_open = True
        return (
            f"I kept to your usual budget of ₹{turn.budget}. "
            "Keep it, or do you want another limit for this chat?"
        )
    return ""


def finish_turn(turn: Turn) -> None:
    """Saves the answer and ends the token. Also called when the browser went away."""
    with transaction() as db:
        end_token(db, turn.token)
        conversation = require_chat(db, turn.user_id, turn.conversation_id)
        save_state(db, conversation, turn.memory)
        add_message(
            db,
            turn.conversation_id,
            "genie",
            "\n\n".join(part.strip() for part in turn.reply if part.strip()),
            steps=turn.steps,
            preview_id=UUID(turn.preview["confirmation_id"]) if turn.preview else None,
            ai_model=turn.ai_model,
        )
