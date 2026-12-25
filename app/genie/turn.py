"""One message to Genie, from the moment it arrives until the answer is saved.

start_turn() runs before any AI. It saves the message, reads a yes or a budget from it, and
collects what the AI may know. finish_turn() saves the answer.
"""

import json
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ChatMessage, Order
from app.db.session import transaction
from app.genie.lines import done_line
from app.genie.waiter import Find, run_choice, write_answer
from app.genie.words import SET_JAIN
from app.policy.chat_words import (
    asks_for_jain,
    chosen_number,
    is_clear_yes,
    lets_us_choose,
    means_anything,
    plain_words,
    read_budget,
)
from app.services import cart
from app.services.answers import CartAnswer
from app.services.chat import (
    ChatState,
    Choice,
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
from app.services.profiles import require_profile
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
    finds: list[Find] = field(default_factory=list)  # the searches, in their order
    tried_to_add: bool = False  # the AI called add_to_cart
    refused: list[Find] = field(default_factory=list)  # dishes against the food rules
    asks_now: bool = False  # the dishes and our question come now, and the AI is not asked again
    last_call: str = ""  # the id of the tool call after which our code answers
    left_out: str = (
        ""  # something they asked for is not in the cart, so no preview: what the AI reads
    )
    failed_calls: set[str] = field(default_factory=set)  # ids of the tool calls that failed
    notes: list[str] = field(default_factory=list)  # our code must say these before the yes
    list_note: str | None = None  # about the allergens, when the AI itself writes the dishes
    used_default_budget: bool = False
    ai_model: str | None = None
    ai_number: int = 0  # the place of that AI in the order. Those before it have failed

    @property
    def is_done(self) -> bool:
        """Our code has all it needs for the answer."""
        return self.preview is not None or self.asks_now


def start_turn(user_id: UUID, conversation_id: UUID, text: str) -> Turn:
    with transaction() as db:
        conversation = require_chat(db, user_id, conversation_id)
        before = last_messages(db, conversation_id, MESSAGES_FOR_THE_AI - 1)
        add_message(db, conversation_id, "user", text)

        state = read_state(conversation)
        if amount := read_budget(text, was_asked=state.budget_open):
            state.budget = amount
        state.budget_open = False
        choice = read_choice(state, text)
        state.choices = []  # the buttons belong to the message before this one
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
        if choice:
            answer_choice(db, turn, choice)
            return turn
        if asks_for_jain(text) and require_profile(db, user_id).diet != "jain":
            answer_jain(db, turn)
            return turn
        turn.history = [(one.role, one.text) for one in before if one.role != "order" and one.text]
        turn.note = write_note(turn, cart.view_cart(db, user_id), latest_order(db, user_id))
        turn.token = create_token(db, user_id, "genie")
    return turn


def read_choice(state: ChatState, text: str) -> Choice | None:
    """A tapped button sends its own words, so typing them does the same."""
    words = plain_words(text)
    for choice in state.choices:
        if plain_words(choice.label) == words:
            return choice
    if state.asked is not None and (means_anything(text) or lets_us_choose(text)):
        return Choice(label=text, how="anything", search=state.asked)
    return None


def answer_choice(db: Session, turn: Turn, choice: Choice) -> None:
    """A button or its words. No AI reads it: the search it stands for was saved with it."""
    turn.answered = True
    profile = require_profile(db, turn.user_id)
    find, turn.used_default_budget = run_choice(db, profile, turn.memory, turn.budget, choice)
    turn.finds.append(find)
    words = closing_words(turn)
    save_state(db, require_chat(db, turn.user_id, turn.conversation_id), turn.memory)
    steps = [done_line("search_restaurants", find.answer)] if find.answer else []
    add_message(db, turn.conversation_id, "genie", words, steps=steps)


def answer_jain(db: Session, turn: Turn) -> None:
    """The search uses the saved diet, so without a Jain profile we can't promise that a dish is
    Jain. No dish is shown, and the earlier ones can't be meant any more by "you choose"."""
    turn.answered = True
    turn.memory.results = []
    save_state(db, require_chat(db, turn.user_id, turn.conversation_id), turn.memory)
    add_message(db, turn.conversation_id, "genie", SET_JAIN)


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
    number = 1 if shown and lets_us_choose(turn.text) else chosen_number(turn.text, len(shown))
    if number:
        lines.append(f"In the newest message the person means dish {number}.")
    if turn.memory.last_search:
        lines.append(f"Their last search: {json.dumps(turn.memory.last_search)}")
    if turn.memory.asked is not None:
        lines.append(f"We asked what they like. They said before: {json.dumps(turn.memory.asked)}")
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
    words = []
    if finds := finds_to_show(turn):
        words.append(write_answer(turn.memory, finds))
    elif turn.list_note and any(turn.reply) and (turn.refused or not turn.tried_to_add):
        words.append(turn.list_note)  # a menu read only to add a dish is no list for the person
    if turn.used_default_budget and not turn.memory.budget_asked:
        turn.memory.budget_asked = turn.memory.budget_open = True
        words.append(
            f"I kept to your usual budget of ₹{turn.budget}. "
            "Keep it, or do you want another limit for this chat?"
        )
    return "\n\n".join(words)


def finds_to_show(turn: Turn) -> list[Find]:
    """The dishes that the person can choose from. Not those that the AI searched for only to
    add them: after that the cart is the answer."""
    if not turn.tried_to_add:
        return turn.finds
    return [find for find in turn.finds if find.for_choosing or find.question]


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
