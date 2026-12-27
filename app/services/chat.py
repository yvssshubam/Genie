"""The chat with Genie: what is saved, what the page shows, and the person's yes.

There is no AI in this file. Everything that can place an order or move a limit is decided here.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ACTIVE_ORDERS
from app.db.models import ChatMessage, Conversation, Preview, Profile
from app.policy.approval import IS_THAT_OKAY, REASON_IN_WORDS, approval_reasons, over_budget
from app.policy.chat_words import is_clear_yes, says_okay
from app.policy.hinglish import Language
from app.policy.in_hinglish import say_in
from app.policy.scope import read_scope
from app.policy.wish_tags import WishTag, wish_tags, without_wish
from app.services import profiles
from app.services.answers import CartAnswer
from app.services.cart import add_to_cart, view_cart
from app.services.cart_rows import (
    chat_allergies,
    close_previews,
    lock_cart,
    save_chat_allergies,
)
from app.services.chat_rows import add_our_words, last_messages, newest_conversation
from app.services.chat_state import ChatState, lock_state, read_state, save_state
from app.services.errors import AppError
from app.services.order_answers import PreviewAnswer
from app.services.orders import approve_and_place, count_active_orders, order_of
from app.services.previews import (
    ASK_ADDRESS,
    ApprovalMethod,
    require_open_preview,
    show_preview,
)
from app.services.profiles import require_profile

SHOWN_MESSAGES = 100


class MessageInfo(BaseModel):
    id: int
    role: str
    text: str
    steps: list[str]
    preview_id: str | None
    asks_again: bool
    order_id: str | None
    created_at: datetime


class OfferedDish(BaseModel):
    dish_id: str
    name: str
    price: int


class ChatPage(BaseModel):
    conversation_id: str
    messages: list[MessageInfo]
    budget: int | None  # the limit that counts now
    is_chat_budget: bool  # named in this chat, and not the profile's
    choices: list[str]  # the buttons under the last message, or the pictures on an empty page
    wishes: list[WishTag]  # what this chat remembers: the tags above the last dishes
    allergy_question: list[str]  # "Should I save it?": shown on every page until a tap
    offered: list[OfferedDish]  # the last dishes in the chat, for their Add buttons
    swaps: str | None  # they are offered in the place of this dish in the cart
    language: Language  # for the sentences that the page itself says
    ai_available: bool = True
    ai_state: str = "ready"  # or "busy", "used_up", "no_key"


# The chat itself


def open_chat(db: Session, user_id: UUID) -> Conversation:
    """The person's newest chat, or their first one."""
    require_profile(db, user_id)
    return newest_conversation(db, user_id) or new_chat(db, user_id)


def new_chat(db: Session, user_id: UUID, language: Language | None = None) -> Conversation:
    """An empty chat: "Start over". The dishes in the cart, the food rules and the orders stay, and
    so does the language, if the person didn't just use another one."""
    require_profile(db, user_id)
    state = ChatState()
    if before := newest_conversation(db, user_id):  # else the cart is from another app
        end_chat(db, user_id)
        state.language = language or read_state(before).language
    conversation = Conversation(user_id=user_id, state=state.model_dump())
    db.add(conversation)
    db.flush()
    return conversation


def end_chat(db: Session, user_id: UUID) -> None:
    """The allergies that were said only in our chat end with it. One in the food rules stays there,
    and one that Claude or Cursor gave stays on the cart. An order that waits for a yes is
    cancelled: the person can't see any more what they would say yes to."""
    cart = lock_cart(db, user_id)
    state = lock_state(db, newest_conversation(db, user_id))  # read again, now nobody can add one
    left = [name for name in cart.avoid_allergens if name not in state.genie_only]
    save_chat_allergies(db, cart, left)
    close_previews(db, cart)


def require_chat(db: Session, user_id: UUID, conversation_id: UUID) -> Conversation:
    """Someone else's chat gives the same answer as one that doesn't exist."""
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise AppError(404, "CHAT_NOT_FOUND", "We can't find this chat. Please reload the page.")
    return conversation


def show_chat(db: Session, conversation: Conversation) -> ChatPage:
    state = read_state(conversation)
    messages = last_messages(db, conversation.id, SHOWN_MESSAGES)
    beside_an_order = not is_plain_answer(messages)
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
        wishes=[] if beside_an_order else wish_tags(state.last_search or {}),
        allergy_question=open_question(db, conversation.user_id, state),
        offered=[OfferedDish(**dish.model_dump()) for dish in state.results],
        swaps=state.swap.dish_id if state.swap else None,
        language=state.language,
    )


def open_question(db: Session, user_id: UUID, state: ChatState) -> list[str]:
    """The allergies that we still ask about: "Should I save it?". One that was removed on the cart
    page, or is in the food rules by now, needs no answer."""
    if not state.allergy_question:
        return []
    on_cart = chat_allergies(db, user_id)
    rules = require_profile(db, user_id).allergens or []
    return [name for name in state.allergy_question if name in on_cart and name not in rules]


def is_plain_answer(messages: list[ChatMessage]) -> bool:
    """False beside an order: a tap on a tag or on another button would close its question."""
    return bool(messages) and messages[-1].role == "genie" and messages[-1].preview_id is None


# The Add button


def add_offered_dish(
    db: Session, conversation: Conversation, dish_id: str, replace_cart: bool = False
) -> CartAnswer:
    """What was said before counts, as when Genie adds a dish: the number of "make it two", and
    the dish that this one is offered for."""
    user_id = conversation.user_id
    lock_cart(db, user_id)
    in_cart = [item.dish_id for item in view_cart(db, user_id).items]
    state = lock_state(db, conversation)
    offered = dish_id in [dish.dish_id for dish in state.results]
    is_swap = state.swap and offered and state.swap.dish_id in in_cart
    if is_swap:
        now = add_to_cart(
            db, user_id, dish_id, replaces_dish_id=state.swap.dish_id, replace_cart=replace_cart
        )
        state.swap = None
    else:
        now = add_to_cart(db, user_id, dish_id, state.pending_quantity, replace_cart=replace_cart)
    state.pending_quantity, state.last_changed, state.order_waits = None, dish_id, False
    state.counts = []
    save_state(db, conversation, state)
    return now


# The budget of this chat


def current_budget(db: Session, conversation: Conversation, state: ChatState) -> int | None:
    return state.budget or require_profile(db, conversation.user_id).budget


def set_chat_budget(db: Session, conversation: Conversation, amount: int | None) -> None:
    """From the box on the page. None goes back to the profile's budget, which never changes."""
    state = lock_state(db, conversation)
    before = current_budget(db, conversation, state)
    change_budget(state, amount)
    save_state(db, conversation, state)
    now = current_budget(db, conversation, state)
    if now != before:
        ask_about_the_order_again(db, conversation, now)


def change_budget(state: ChatState, amount: int | None) -> None:
    state.budget, state.budget_is_wish = amount, False
    state.budget_asked, state.budget_open = True, False
    state.budget_changes += 1


def save_food_rules(db: Session, user_id: UUID, **rules: object) -> Profile:
    """The form on the page. A new budget there is the budget of the open chat too. An order that is
    open needs no word from us: the profile's version goes up, so it must be checked again."""
    before = profiles.lock_profile(db, user_id).budget
    profile = profiles.save_food_rules(db, user_id, **rules)
    conversation = newest_conversation(db, user_id)
    if profile.budget != before and conversation:
        state = lock_state(db, conversation)
        if state.last_search and state.last_search.get("max_price") == state.budget:
            state.last_search = without_wish(state.last_search, "max_price")  # it was the old one
        change_budget(state, None)  # none of its own: the saved one counts
        save_state(db, conversation, state)
    return profile


def ask_about_the_order_again(db: Session, conversation: Conversation, budget: int | None) -> None:
    """The order on the screen was shown with the old budget, so a yes to that doesn't count."""
    last = last_messages(db, conversation.id, 1)
    preview = db.get(Preview, last[0].preview_id) if last and last[0].preview_id else None
    if preview is None:
        return
    words = [
        f"Your budget for this chat is ₹{budget} now."
        if budget
        else "This chat has no budget limit now."
    ]
    words.append(first_question(show_preview(preview, "human"), budget))
    language = read_state(conversation).language
    add_our_words(db, conversation.id, language, " ".join(words), preview_id=preview.id)


def first_question(order: PreviewAnswer, budget: int | None) -> str:
    """The words under a new order. Above the budget: the order, the total with the difference, and
    one short question. A yes to it leads to the second question, see say_yes()."""
    over = over_budget(order.total, budget)
    if over is None:
        return order_question(order)
    if order.question:
        return f"{over} {order_question(order)}"
    return f"Here is your order: {names_in(order)}. {over} {IS_THAT_OKAY}"


def names_in(order: PreviewAnswer) -> str:
    *before, last = [f"{item.quantity} {item.name}" for item in order.items]
    names = f"{', '.join(before)} and {last}" if before else last
    return f"{names} from {order.restaurant_name}"


def order_question(order: PreviewAnswer, exactly: bool = False) -> str:
    """The last words under an order: the yes, or first the address. They always name the dishes,
    the restaurant and the price, so nobody says yes to something they didn't read."""
    what = names_in(order)
    if order.question is None:
        return f"Shall I order {what} for {'exactly ' if exactly else ''}₹{order.total}?"
    # A missing address is asked here only. The card has just the box for it. An address typed
    # in the chat would go to the AI, so we say where to type it.
    where = " Please type it in the box below." if order.question == ASK_ADDRESS else ""
    return f"Your order is {what} for ₹{order.total}. {order.question}{where}"


def picked_question(order: PreviewAnswer) -> str:
    """The same for a dish that they named from the list. The full name comes first, because they
    may have said a short one."""
    [first, *others] = order.items
    is_one = not others and first.quantity == 1
    what = f"{first.name} from {order.restaurant_name}" if is_one else names_in(order)
    return f"{what}, total ₹{order.total}. Shall I order {'it' if is_one else 'them'}?"


# The yes


def is_a_yes(text: str, message: ChatMessage) -> bool:
    """A clear yes, or "chalega", "fine" or "that's okay" when `message` ends with our question
    about the budget. After "Shall I order ...?" those three are not enough."""
    asks_if_okay = message.text.endswith((IS_THAT_OKAY, say_in("hinglish", IS_THAT_OKAY)))
    return is_clear_yes(text) or (asks_if_okay and says_okay(text))


def say_yes(
    db: Session,
    user_id: UUID,
    message: ChatMessage,
    method: ApprovalMethod,
    is_clear: bool = True,
) -> None:
    """A person's yes to the preview that `message` shows, typed or by the button.

    A normal order is placed. One that is over 2,000 or over the budget is not: the first yes
    leads to a second question with the exact amount, and only the yes to that one places it.
    A yes that is not clear ("chalega") only ever leads to the second question.
    The answer is a new message in the chat.
    """
    confirmation_id = str(message.preview_id)
    preview = require_open_preview(db, user_id, confirmation_id)
    if order_of(db, preview):
        return  # a second tap: the chat already says that the order is placed
    if count_active_orders(db, user_id) >= ACTIVE_ORDERS:  # only in our chat, never for /mcp
        raise AppError(
            409,
            "TOO_MANY_ACTIVE_ORDERS",
            f"You have {ACTIVE_ORDERS} orders on the way. Wait until one arrives, or cancel one "
            "under Your orders.",
        )
    conversation = db.get_one(Conversation, message.conversation_id)
    budget = current_budget(db, conversation, read_state(conversation))
    reasons = approval_reasons(preview.total, budget)
    is_second_yes = message.asks_again and is_newest_question(db, message)
    if not is_clear or (reasons and not is_second_yes):
        ask_again(db, message, preview, reasons, budget)
        return
    approve_and_place(db, user_id, confirmation_id, method, reasons)


def is_yes_to_order(db: Session, conversation: Conversation, text: str) -> bool:
    """Would these words, if they were typed, be a yes to the order that waits in this chat? It only
    reads. The page asks this about spoken words, so that it never sends such a yes by itself."""
    last = last_messages(db, conversation.id, 1)
    preview = db.get(Preview, last[0].preview_id) if last and last[0].preview_id else None
    if preview is None or preview.question:  # without an address nothing can be placed
        return False
    return is_a_yes(read_scope(text).food_part or text, last[0])


def is_newest_question(db: Session, message: ChatMessage) -> bool:
    """False when we asked about this order again, for example because the budget changed."""
    later = select(ChatMessage.id).filter_by(preview_id=message.preview_id)
    return db.scalar(later.where(ChatMessage.id > message.id).limit(1)) is None


def ask_again(
    db: Session, message: ChatMessage, preview: Preview, reasons: list[str], budget: int | None
) -> None:
    last = last_messages(db, message.conversation_id, 1)[0]
    if last.asks_again and last.preview_id == preview.id:
        return  # a double tap on the first button must not count as the second yes
    words = [
        over_budget(preview.total, budget) if reason == "OVER_BUDGET" else REASON_IN_WORDS[reason]
        for reason in reasons
    ]
    words.append(order_question(show_preview(preview, "human"), exactly=True))
    language = read_state(db.get_one(Conversation, message.conversation_id)).language
    add_our_words(
        db,
        message.conversation_id,
        language,
        " ".join(words),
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
