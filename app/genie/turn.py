"""One message to Genie, from the moment it arrives until the answer is saved.

start_turn() runs before any AI. It saves the message, reads a yes, a budget or an allergy from it,
and collects what the AI may know. finish_turn() saves the answer.
"""

import json
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ChatMessage, Order, Preview
from app.db.session import transaction
from app.genie.allergy_question import TAP_A_BUTTON, ask_to_save, note_new_ones
from app.genie.cart_changes import (
    TAKE_IT_OUT,
    above_named_price,
    ask_what,
    ask_which,
    dish_to_change,
)
from app.genie.dish_facts import answer_about_allergens
from app.genie.earlier_list import NONE_LEFT, NONE_SHOWN, find_list, is_on_the_page
from app.genie.find import NOT_SWEET, Find
from app.genie.guard import (
    FOOD_PART,
    answer_without_ai,
    beside_an_order,
    for_the_page,
    is_slowed_down,
)
from app.genie.lines import done_line
from app.genie.list_pick import (
    is_in_the_cart,
    normal_instead,
    note_for_the_ai,
    numbers_for,
    read_name,
    wants_more_of_it,
)
from app.genie.my_order import answer_about_order
from app.genie.past_orders import LOOKED, find_for_them, find_past_order
from app.genie.shortcuts import read_button_words, read_shortcut
from app.genie.swap import swap_words
from app.genie.waiter import (
    KEEP_IT,
    add_choices,
    list_again,
    opening_choices,
    plan,
    run_choice,
    search_again,
    words_for_question,
    write_answer,
)
from app.genie.words import (
    NOT_ORDERED,
    ONLY_THESE_SEVEN,
    SET_JAIN,
    WHAT_DOES_DO_MEAN,
    still_left_out,
    which_allergy,
)
from app.policy.allergy_words import allergies_said, unclear_allergy
from app.policy.approval import over_budget
from app.policy.chat_words import (
    allergies_taken_back,
    answers_the_save_question,
    asks_about_order,
    asks_for_jain,
    chosen_number,
    is_clear_yes,
    lets_us_choose,
    means_anything,
    plain_words,
    read_budget,
    read_quantity,
    says_not_okay,
    starts_over,
    wants_only_one,
)
from app.policy.emergency import EMERGENCY
from app.policy.food_rules import ALLERGENS, allergens_in
from app.policy.hinglish import read_language
from app.policy.hinglish_rules import says_no_in_hinglish, what_do_means_is_open
from app.policy.how_many import Count, without_dish
from app.policy.in_hinglish import say_in
from app.policy.list_words import Named
from app.policy.past_words import (
    agrees_to_add,
    asks_for_past_order,
    asks_what_to_eat,
    speaks_of_past_orders,
    takes_it_out,
)
from app.policy.scope import ONLY_FOOD, read_scope
from app.policy.show_again import asks_for_the_list
from app.policy.wish_tags import WishName, wish_tags, without_wish
from app.services import cart
from app.services.answers import CartAnswer, CartLine
from app.services.chat import (
    current_budget,
    first_question,
    is_a_yes,
    new_chat,
    open_question,
    order_question,
    picked_question,
    require_chat,
    say_yes,
)
from app.services.chat_rows import add_message, add_our_words, last_messages
from app.services.chat_state import ChatState, Choice, ShownDish, Swap, read_state, save_state
from app.services.errors import AppError
from app.services.flags import save_flag
from app.services.order_answers import PreviewAnswer
from app.services.orders import status_of
from app.services.previews import preview_order, show_preview, why_closed
from app.services.profiles import require_profile
from app.services.tokens import create_token, end_token

MESSAGES_FOR_THE_AI = 10
NO_FOOD = "(something that is not about food)"  # what the AI reads later in place of such a message

# How a message was made. "tapped": a shortcut on the page. "spoken": with the microphone.
How = Literal["typed", "tapped", "spoken"]
NONE_OF_THESE = "None of these"
CLEAR_AND_ADD = "Clear it and add this"
TAP_TO_ORDER = "To place the order, please tap the button. I don't take a spoken yes for that."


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
    named_price: int | None = None  # "under 300" in this message
    last_changed: str | None = None  # the one dish that our message before this one changed
    quantity: int | None = None  # "make it two" from before: for the dish they pick now
    cart: CartAnswer | None = None  # as it is now: kept up to date after each change
    offered: list[str] = field(default_factory=list)  # ids of the dishes they could pick from
    shown: list[ShownDish] = field(default_factory=list)  # and those dishes themselves
    list_on_page: bool = False  # the page shows those dishes now, and no order in their place
    clear_for: list[str] = field(default_factory=list)  # with may_clear: ids of the new dishes
    may_clear: bool = False  # we asked if another restaurant's food can go, and this answers it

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
    swapped: list[str] = field(default_factory=list)  # and these also when there is no preview
    list_note: str | None = None  # about the allergens, when the AI itself writes the dishes
    changed: list[str] = field(default_factory=list)  # ids of the dishes put in the cart
    used_default_budget: bool = False
    aside: str = ""  # said first: only a part of the message was about food
    said: str = ""  # the whole message, for a flag. `text` is only its food part
    # What they answered to "which of these are you allergic to?". []: none of the seven
    explained: list[str] | None = None
    not_sweet: bool = False  # "not sweet", and they named no dessert
    # The numbers that they said, now or before the list. None: not read yet
    counts: list[Count] | None = None
    named: Named | None = None  # the dishes of the list that this message names
    told_to_add: bool = False  # the AI searched for it all the same, and was told so
    # The AI's words that are not shown yet, because their sentence is not finished: see
    # app/genie/reply_check.py
    waiting: str = ""
    about_the_list: list[str] = field(default_factory=list)  # "pick one of those": is it true?
    prices: set[float] = field(default_factory=set)  # from the tool answers to this message
    flags: list[str] = field(default_factory=list)  # what was wrong in the AI's words
    cart_before: CartAnswer | None = None  # when the AI started
    cart_is_said: bool = False  # say_what_is_true() in cart_truth.py has run
    has_code: bool = False  # it wrote program code: nothing more of it is shown
    ai_model: str | None = None
    ai_number: int = 0  # the place of that AI in the order. Those before it have failed

    @property
    def is_done(self) -> bool:
        """Our code has all it needs for the answer."""
        return self.preview is not None or self.asks_now


def start_turn(user_id: UUID, conversation_id: UUID, text: str, how: How = "typed") -> Turn:
    if starts_over(text):
        return start_over(user_id, conversation_id, text)
    whole, scope = text, read_scope(text)
    text = scope.food_part or text
    words = answer_without_ai(whole, scope)
    with transaction() as db:
        conversation = require_chat(db, user_id, conversation_id)
        before = last_messages(db, conversation_id, MESSAGES_FOR_THE_AI - 1)
        add_message(db, conversation_id, "user", for_the_page(whole))
        # The preview on the screen is the one in the last message.
        on_screen = before[-1] if before and before[-1].preview_id else None

        state = read_state(conversation)
        if how != "tapped" and read_choice(state, text) is None:  # a button's words are English
            state.language = read_language(whole) or state.language
        old = state.model_copy(deep=True)
        if scope.category and words != EMERGENCY:
            action = "declined" if words else "cut"
            save_flag(db, user_id, scope.category, action, whole)
    if words:
        return answer_and_change_nothing(user_id, conversation_id, whole, old, on_screen, words)

    with transaction() as db:
        conversation = require_chat(db, user_id, conversation_id)
        was_asked = state.budget_open
        amount = read_budget(text, was_asked)
        if amount:
            state.budget, state.budget_is_wish = amount, False
        quantity = None if amount else read_quantity(text)
        state.budget_open = False
        if not before:
            state.choices = opening_choices()
        choice = read_choice(state, text) or read_button_words(state, text)
        if choice is None and how == "tapped":
            choice = read_shortcut(db, state, text)
            if choice and amount:  # "Under ₹300" is a wish for this food, and goes with it
                state.budget_is_wish = True
        turn = Turn(user_id, conversation_id, text, state)
        turn.said, turn.aside = whole, FOOD_PART if scope.category else ""
        turn.named_price = None if was_asked else amount
        turn.last_changed, turn.quantity = state.last_changed, state.pending_quantity
        # The buttons and the dish just changed belong to the message before this one.
        state.choices, state.last_changed = [], None
        was_asked_to_save, state.asked_to_save = state.asked_to_save, False
        has_question = bool(open_question(db, user_id, state))
        turn.offered = [dish.dish_id for dish in state.results]
        turn.shown = list(state.results)
        turn.list_on_page = is_on_the_page(turn.shown, before)
        turn.may_clear, state.asked_to_clear = state.asked_to_clear, False
        turn.clear_for, state.clear_for = state.clear_for, []
        save_state(db, conversation, state)

    # Anything said after the preview closes it.
    if on_screen and is_a_yes(text, on_screen):
        if how == "spoken":  # a microphone can mishear, or hear someone else
            ask_for_a_tap(turn, on_screen)
            return turn
        answer_yes(turn, on_screen, is_clear_yes(text))
        return turn
    if on_screen and (says_no_in_hinglish(text) or says_not_okay(text)):
        turn.answered, state.order_waits = True, False
        save_answer(turn, NOT_ORDERED, [])
        return turn
    is_hinglish = state.language == "hinglish" or plain_words(text) == "do"  # not "please do"
    if choice is None and is_hinglish and what_do_means_is_open(text):
        words = WHAT_DOES_DO_MEAN  # the order on the screen stays open
        return answer_and_change_nothing(user_id, conversation_id, whole, old, on_screen, words)
    # Typed: only a tap can answer it. A "yes" is about it only right after we asked.
    is_about_saving = answers_the_save_question(text) and (
        was_asked_to_save or not is_clear_yes(text)
    )
    if has_question and is_about_saving:
        words = TAP_A_BUTTON
        return answer_and_change_nothing(user_id, conversation_id, whole, old, on_screen, words)

    if choice is None:
        with transaction() as db:
            words = answer_about_allergens(db, user_id, old, text)
        if words:  # the order on the screen, or the dishes, stay as they are
            return answer_and_change_nothing(user_id, conversation_id, whole, old, on_screen, words)

    # Before any search, and on its own: nothing that goes wrong later may lose it. It is only
    # added here. The search, the menus and the cart all read it from the database, so an AI that
    # ignores it changes nothing.
    if state.unclear_message and (answer := read_which_allergy(choice, text)) is not None:
        # The message that we didn't understand is read again, now with the answer.
        whole, state.unclear_message = state.unclear_message, ""
        text = turn.text = read_scope(whole).food_part or whole
        turn.said, choice, quantity = whole, None, None
        turn.explained, turn.named_price = answer, read_budget(text)
        turn.aside = "" if answer else ONLY_THESE_SEVEN
    keep_allergies(turn, whole, turn.explained)
    if turn.explained is None and ask_which_allergy(turn, whole, is_spoken=how == "spoken"):
        return turn
    with transaction() as db:
        turn.budget = current_budget(db, require_chat(db, user_id, conversation_id), state)

    # These change the cart, so they must not wait for it while they hold the chat's row.
    if choice and choice.how == "quantity":
        change_quantity(turn, choice.dish_id, choice.quantity)
        return turn
    if choice and choice.how == "remove":
        remove_dish(turn, choice.dish_id)
        return turn
    if choice and choice.how == "add":
        add_dish(turn, choice)
        return turn
    if choice and choice.how == "keep":
        turn.answered = True
        turn.notes.append("OK, your cart stays as it is.")
        show_order(turn, [])
        return turn
    if quantity:
        make_it(turn, turn.cart.items, quantity)
        return turn
    if choice is None and show_list_again(turn):
        return turn
    if choice is None and show_the_normal_one(turn):
        return turn

    if choice is None and not on_screen and (wish := asks_about_order(text)):
        turn.answered = True
        with transaction() as db:
            words = answer_about_order(db, user_id, wish)
        save_answer(turn, " ".join(part for part in (turn.aside, words) if part), [])
        return turn
    if choice is None and take_from_list(turn):
        return turn
    if choice is None and answer_from_orders(turn):
        return turn
    if choice is None and is_slowed_down(user_id, text):
        return answer_and_change_nothing(user_id, conversation_id, whole, old, on_screen, ONLY_FOOD)

    with transaction() as db:
        if choice:
            answer_choice(db, turn, choice)
            return turn
        if asks_for_jain(text) and require_profile(db, user_id).diet != "jain":
            answer_jain(db, turn)
            return turn
        if answer_allergy(db, turn):
            return turn
        turn.history = [
            (one.role, what_was_said(one)) for one in before if one.role != "order" and one.text
        ]
        turn.cart_before = turn.cart
        turn.note = write_note(turn, turn.cart, latest_order(db, user_id))
        turn.token = create_token(db, user_id, "genie")
    return turn


def start_over(user_id: UUID, conversation_id: UUID, text: str) -> Turn:
    """The same as the button. The page finds an empty chat after it, opens the first menu page and
    says the words, so nothing is saved here as an answer."""
    with transaction() as db:
        require_chat(db, user_id, conversation_id)
        new_chat(db, user_id, language=read_language(text))
    return Turn(user_id, conversation_id, text, ChatState(), answered=True)


def read_which_allergy(choice: Choice | None, text: str) -> list[str] | None:
    """The answer to "which of these are you allergic to?": a button, or their names typed.
    []: none of the seven. None: no answer."""
    if choice and choice.how == "allergy":
        return [name for name, label in ALLERGENS.items() if label == choice.label]
    if named := allergens_in(plain_words(text)):
        return sorted(named)
    return [] if says_no_in_hinglish(text) else None


def ask_which_allergy(turn: Turn, text: str, is_spoken: bool) -> bool:
    """ "Mujhe xyz se allergy hai": we never guess which one that is. No AI and no search runs
    before the answer, so no dish can be shown that may hurt the person."""
    unclear = unclear_allergy(text, is_spoken)
    if unclear is None and (not turn.memory.unclear_message or asks_about_order(text)):
        return False
    if unclear is not None:
        turn.memory.unclear_message = for_the_page(text)
    turn.answered = True
    turn.memory.choices = [Choice(label=label, how="allergy") for label in ALLERGENS.values()]
    turn.memory.choices.append(Choice(label=NONE_OF_THESE, how="allergy"))
    save_answer(turn, which_allergy(unclear or ""), [])
    return True


def keep_allergies(turn: Turn, text: str, explained: list[str] | None = None) -> bool:
    """Saves what the message says about allergies, in its own transaction, and notes what to ask
    about. True when one is new: then the cart's version went up, and no old order is open."""
    is_new = False
    if said := sorted({*allergies_said(text), *(explained or [])}):
        with transaction() as db:
            is_new = cart.remember_allergies(db, turn.user_id, said, from_genie=True)
    if is_new:
        turn.memory.order_waits = False
    with transaction() as db:
        turn.cart = cart.view_cart(db, turn.user_id)
        rules = require_profile(db, turn.user_id).allergens or []
        note_new_ones(turn.memory, said, rules, on_cart=turn.cart.avoid_allergens)
    return is_new


def answer_and_change_nothing(
    user_id: UUID,
    conversation_id: UUID,
    text: str,
    old: ChatState,
    on_screen: ChatMessage | None,
    words: str,
) -> Turn:
    """A fixed answer without an AI. The cart, the buttons and an order that waits for its yes stay
    as they were. Only an allergy in the message counts, also when nothing else in it does."""
    turn = Turn(user_id, conversation_id, text, old, answered=True)
    is_changed = keep_allergies(turn, text)
    with transaction() as db:
        shown = None
        is_open = on_screen and why_closed(db, user_id, on_screen.preview_id) is None
        if is_open and not is_changed and words != EMERGENCY:
            shown = db.get_one(Preview, on_screen.preview_id)
            words = f"{beside_an_order(words)}\n{order_question(show_preview(shown, 'human'))}"
        elif words != EMERGENCY:
            words = with_question(turn, words)
        save_state(db, require_chat(db, user_id, conversation_id), old)
        add_our_words(
            db,
            conversation_id,
            old.language,
            words,
            preview_id=shown and shown.id,
            asks_again=bool(shown) and on_screen.asks_again,
        )
    return turn


def what_was_said(message: ChatMessage) -> str:
    """For the AI. What was not about food is not repeated to it later."""
    if message.role != "user":
        return message.text
    scope = read_scope(message.text)
    return scope.food_part or (NO_FOOD if scope.category else message.text)


def read_choice(state: ChatState, text: str) -> Choice | None:
    """A tapped button sends its own words, so typing them does the same."""
    words = plain_words(text)
    for choice in state.choices:
        if plain_words(choice.label) == words or choice.how == "add" and agrees_to_add(text):
            return choice
        if choice.label == TAKE_IT_OUT and takes_it_out(text):
            return choice
    if state.asked is not None and (means_anything(text) or lets_us_choose(text)):
        return Choice(label=text, how="anything", search=state.asked)
    return None


def answer_choice(db: Session, turn: Turn, choice: Choice) -> None:
    """A button or its words. No AI reads it: the search it stands for was saved with it."""
    turn.answered = True
    profile = require_profile(db, turn.user_id)
    find, turn.used_default_budget = run_choice(db, profile, turn.memory, turn.budget, choice)
    steps = [done_line("search_restaurants", find.answer)] if find.answer else []
    save_find(db, turn, find, steps)


def save_find(db: Session, turn: Turn, find: Find, steps: list[str]) -> None:
    turn.finds.append(find)
    words = with_question(turn, closing_words(turn))
    save_state(db, require_chat(db, turn.user_id, turn.conversation_id), turn.memory)
    add_our_words(db, turn.conversation_id, turn.memory.language, words, steps)


def answer_from_orders(turn: Turn) -> bool:
    """ "My usual", "the same as last time" and "what should I eat?". False: something else."""
    wish = asks_for_past_order(turn.text)
    if wish is None and not asks_what_to_eat(turn.text):
        return False
    turn.answered = True
    with transaction() as db:
        who = db, require_profile(db, turn.user_id), turn.memory, turn.budget
        if wish:
            find = find_past_order(*who, wish)
        else:
            find, used_budget = find_for_them(*who, turn.text)
            turn.used_default_budget = used_budget and turn.memory.budget is None
        save_find(db, turn, find, [LOOKED])
    return True


def add_dish(turn: Turn, choice: Choice) -> None:
    """The yes to "Shall I add it to your cart?". It orders nothing: the order is shown, and its
    own question comes. Another restaurant's food goes only after a yes to exactly that."""
    turn.answered = True
    number = turn.quantity or choice.quantity
    try:
        with transaction() as db:
            now = cart.add_to_cart(
                db, turn.user_id, choice.dish_id, number, replace_cart=choice.replace_cart
            )
    except AppError as error:
        if error.code == "CART_RESTAURANT_CONFLICT":
            yes = choice.model_copy(update={"label": CLEAR_AND_ADD, "replace_cart": True})
            turn.memory.choices = [yes, KEEP_IT]
        save_answer(turn, error.message, [])
        return
    turn.memory.last_changed, turn.memory.pending_quantity = choice.dish_id, None
    show_order(turn, [done_line("add_to_cart", now.model_dump())])


def show_list_again(turn: Turn) -> bool:
    """ "Show those three again". The cart stays as it is, and the order on the screen is closed:
    a later "yes" is an answer to the list. False: they want something else."""
    number = asks_for_the_list(turn.text)
    has_list = bool(turn.memory.lists or turn.shown)
    if number is None or not has_list and number == 0:  # "show me the list" of what?
        return False
    turn.answered = True
    with transaction() as db:
        if find := find_list(db, turn, number):
            save_find(db, turn, find, [])
            return True
    turn.memory.order_waits = False
    save_answer(turn, with_question(turn, NONE_LEFT if has_list else NONE_SHOWN), [])
    return True


def show_the_normal_one(turn: Turn) -> bool:
    """ "No, the normal one", after the total of a Mysore Masala Dosa: all restaurants with the
    Masala Dosa. The one they pick takes the place of the other. False: they say something else."""
    with transaction() as db:
        found = normal_instead(db, turn)
        if found is None:
            return False
        old, name = found
        turn.answered = True
        search = plan(turn.memory, "", {"query": name}).search
        profile = require_profile(db, turn.user_id)
        choice = Choice(label=name, search=search)
        find, turn.used_default_budget = run_choice(db, profile, turn.memory, turn.budget, choice)
        find.swap = Swap(dish_id=old.dish_id, search=search, anywhere=True)
        if old.quantity > 1:
            turn.memory.pending_quantity = old.quantity
        save_find(db, turn, find, [done_line("search_restaurants", find.answer)])
    return True


def take_from_list(turn: Turn) -> bool:
    """ "Masala dosa kar do", and a masala dosa is on the list: exactly that one goes into the cart,
    and the order is shown with its total. When two dishes fit, we ask between those two. No AI
    reads it, because an AI may search again. False: the AI answers."""
    with transaction() as db:
        turn.named = named = read_name(db, turn)
        if named is None or not named.is_plain:
            return False
        chosen = [dish for dish in turn.shown if dish.dish_id in named.ids]
        numbers = numbers_for(db, turn, [dish.name for dish in chosen])
    if len(numbers) > 1:
        return False
    number = next(iter(numbers), None)
    if named.is_open:
        return ask_which_of(turn, named, number)
    [dish] = chosen
    if is_in_the_cart(turn, dish.dish_id):
        if wants_more_of_it(turn, numbers):
            return False  # "make it two" or "two more"? The AI knows the cart
        turn.answered, turn.memory.last_changed = True, dish.dish_id
        show_order(turn, [])
        return True
    return put_in_the_cart(turn, dish, number)


def ask_which_of(turn: Turn, named: Named, number: int | None) -> bool:
    with transaction() as db:
        profile = require_profile(db, turn.user_id)
        find = list_again(db, profile, turn.memory, turn.cart, list(named.ids))
        if find is None:
            return False  # none of them can be ordered any more
        turn.answered = True
        if number and number > 1:
            turn.memory.pending_quantity = number  # of the one they pick
        save_find(db, turn, find, [])
    return True


def put_in_the_cart(turn: Turn, dish: ShownDish, number: int | None) -> bool:
    """The same checks as for a tap or the AI: only cart.add_to_cart() decides. When it says no,
    the AI explains why, with other dishes."""
    swap = turn.memory.swap
    old = next((item for item in turn.cart.items if swap and item.dish_id == swap.dish_id), None)
    if old and (number is None or number == 1 and not wants_only_one(turn.text)):
        number = old.quantity  # "swap it for a dosa" keeps the number of the old dish
    try:
        with transaction() as db:
            now = cart.add_to_cart(
                db,
                turn.user_id,
                dish.dish_id,
                number or 1,
                replaces_dish_id=old and old.dish_id,
            )
    except AppError as error:
        if error.code != "CART_RESTAURANT_CONFLICT":
            return False
        clear = Choice(
            label=CLEAR_AND_ADD,
            how="add",
            dish_id=dish.dish_id,
            quantity=number or 1,
            replace_cart=True,
        )
        turn.answered, turn.memory.choices = True, [clear, KEEP_IT]
        save_answer(turn, error.message, [])
        return True
    turn.answered = True
    if old:
        turn.swapped.append(swap_words(old.name, dish.name, turn.cart.total, now.total))
        turn.memory.swap = None
    turn.memory.counts = without_dish(turn.memory.counts, dish.name)
    turn.memory.last_changed, turn.memory.pending_quantity = dish.dish_id, None
    show_order(turn, [done_line("add_to_cart", now.model_dump())])
    return True


def make_it(turn: Turn, items: list[CartLine], quantity: int) -> None:
    """ "Make it two". No AI reads it: the cart decides which dish is meant."""
    turn.answered = True
    if dish := dish_to_change(items, turn.last_changed):
        change_quantity(turn, dish.dish_id, quantity)
        return
    with transaction() as db:
        if items:
            words, turn.memory.choices = ask_which(items, quantity)
        else:
            find = ask_what(turn.memory, quantity)
            add_choices(db, require_profile(db, turn.user_id), turn.memory, turn.budget, find)
            _, words = words_for_question(turn.memory, find)
            turn.memory.choices = find.choices
        save_state(db, require_chat(db, turn.user_id, turn.conversation_id), turn.memory)
        add_our_words(db, turn.conversation_id, turn.memory.language, words)


def change_quantity(turn: Turn, dish_id: str, quantity: int) -> None:
    """Sets the number and shows the new order. It is a change and never a yes: the version of
    the cart goes up, so an older preview stops working."""
    turn.answered = True
    try:
        with transaction() as db:
            now = cart.add_to_cart(db, turn.user_id, dish_id, quantity, "set")
    except AppError as error:  # the dish can't be ordered any more
        save_answer(turn, error.message, [])
        return
    name = next(item.name for item in now.items if item.dish_id == dish_id)
    turn.notes.append(f"That's {quantity} {name} now.")
    if too_much := above_named_price(turn.memory, now, turn.budget):
        turn.notes.append(too_much)
    turn.memory.last_changed, turn.memory.pending_quantity = dish_id, None
    show_order(turn, [done_line("add_to_cart", now.model_dump())])


def remove_dish(turn: Turn, dish_id: str) -> None:
    """The yes to "Shall I take it out?"."""
    turn.answered = True
    name = next((item.name for item in turn.cart.items if item.dish_id == dish_id), "")
    try:
        with transaction() as db:
            now = cart.add_to_cart(db, turn.user_id, dish_id, 0, "set")
    except AppError as error:  # it went out in another tab
        words = "Your cart is empty now." if not turn.cart.items else error.message
        save_answer(turn, words, [])
        return
    steps = [done_line("add_to_cart", now.model_dump())]
    if not now.items:
        save_answer(turn, "Your cart is empty now.", steps)
        return
    turn.notes.append(f"I took out {name}.")
    show_order(turn, steps)


def show_order(turn: Turn, steps: list[str]) -> None:
    """The order as it is now, with a new question. Nothing is placed here."""
    try:
        with transaction() as db:
            turn.preview = preview_order(db, turn.user_id, "human").model_dump(mode="json")
        steps.append(done_line("preview_order", turn.preview))
        words = closing_words(turn)
    except AppError as error:  # another dish in the cart can't be ordered any more
        words = "\n".join([*turn.notes, error.message])
    save_answer(turn, words, steps)


def save_answer(turn: Turn, words: str, steps: list[str]) -> None:
    with transaction() as db:
        save_state(db, require_chat(db, turn.user_id, turn.conversation_id), turn.memory)
        shown = UUID(turn.preview["confirmation_id"]) if turn.preview else None
        add_our_words(
            db, turn.conversation_id, turn.memory.language, words, steps, preview_id=shown
        )


def answer_jain(db: Session, turn: Turn) -> None:
    """The search uses the saved diet, so without a Jain profile we can't promise that a dish is
    Jain. No dish is shown, and the earlier ones can't be meant any more by "you choose"."""
    turn.answered = True
    turn.memory.results, turn.memory.swap = [], None
    words = with_question(turn, SET_JAIN)
    save_state(db, require_chat(db, turn.user_id, turn.conversation_id), turn.memory)
    add_our_words(db, turn.conversation_id, turn.memory.language, words)


def answer_allergy(db: Session, turn: Turn) -> bool:
    """ "I can eat peanuts now". A message never makes the rules looser, so our code says where
    the person can do it. False: none of these allergies is saved."""
    in_profile = require_profile(db, turn.user_id).allergens or []
    in_chat = turn.cart.avoid_allergens
    saved = [name for name in allergies_taken_back(turn.text) if name in {*in_chat, *in_profile}]
    if not saved:
        return False
    turn.answered = True
    words = still_left_out(
        [ALLERGENS[name].lower() for name in saved],
        in_chat=any(name in in_chat for name in saved),
        in_profile=any(name in in_profile for name in saved),
    )
    add_our_words(db, turn.conversation_id, turn.memory.language, words)
    return True


def remove_wish(user_id: UUID, conversation_id: UUID, name: WishName) -> None:
    """The ✕ on a tag. No AI is involved: the same search runs again without this wish."""
    with transaction() as db:
        conversation = require_chat(db, user_id, conversation_id)
        state = read_state(conversation)
        search = state.last_search or {}
        label = next((tag.label for tag in wish_tags(search) if tag.name == name), None)
        if label is None:
            return  # a second tap
        state.last_search, state.choices = without_wish(search, name), []
        state.asked_to_save = False  # its text is not under the last message any more
        if name == "max_price" and state.budget_is_wish:  # the same words had set both
            state.budget, state.budget_is_wish = None, False
        turn = Turn(user_id, conversation_id, "", state)
        turn.budget = current_budget(db, conversation, state)
        profile = require_profile(db, user_id)
        find, turn.used_default_budget = search_again(db, profile, state, turn.budget)
        turn.finds.append(find)
        words = f"Removed: {label}.\n\n{closing_words(turn)}"
        save_state(db, conversation, state)
        steps = [done_line("search_restaurants", find.answer)] if find.answer else []
        add_our_words(db, conversation_id, state.language, words, steps)


def answer_yes(turn: Turn, on_screen: ChatMessage, is_clear: bool) -> None:
    """The typed yes. No AI reads it, so it also works when the AI quota is used up."""
    turn.answered = True
    try:
        with transaction() as db:
            say_yes(db, turn.user_id, on_screen, "typed", is_clear)
    except AppError as error:
        not_placed(turn, on_screen, error)


def not_placed(turn: Turn, on_screen: ChatMessage, error: AppError) -> None:
    needs_address = error.code == "ADDRESS_REQUIRED"
    words = f"I didn't place the order. {error.message} Shall I check your order again?"
    if error.code == "TOO_MANY_ACTIVE_ORDERS":  # checking it again would not help
        words = f"I didn't place the order. {error.message}"
    if needs_address:  # the question was asked already
        words = "I didn't place the order yet. Please type the address on the card."
    with transaction() as db:
        if not cart.view_cart(db, turn.user_id).items:
            words = "I didn't place the order. Your cart is empty now."
        add_our_words(
            db,
            turn.conversation_id,
            turn.memory.language,
            words,
            preview_id=on_screen.preview_id if needs_address else None,
        )


def ask_for_a_tap(turn: Turn, on_screen: ChatMessage) -> None:
    """A spoken yes places nothing. The same order and the same question stay open, if that order
    is still what is in the cart."""
    turn.answered = True
    with transaction() as db:
        closed = why_closed(db, turn.user_id, on_screen.preview_id)
    if closed:
        not_placed(turn, on_screen, closed)
        return
    with transaction() as db:
        order = show_preview(db.get_one(Preview, on_screen.preview_id), "human")
        add_our_words(
            db,
            turn.conversation_id,
            turn.memory.language,
            f"{TAP_TO_ORDER} {order_question(order, exactly=on_screen.asks_again)}",
            preview_id=on_screen.preview_id,
            asks_again=on_screen.asks_again,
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
    if shown and not turn.list_on_page:
        lines.append(
            "These dishes are not on the page now. Never say that the person sees them or can "
            "choose from them. They can write: show those again."
        )
    number = 1 if shown and lets_us_choose(turn.text) else chosen_number(turn.text, len(shown))
    if number:
        lines.append(f"In the newest message the person means dish {number}.")
    elif named := note_for_the_ai(turn):
        lines.append(named)
    if turn.memory.last_search:
        inputs = {name: one for name, one in turn.memory.last_search.items() if name != NOT_SWEET}
        lines.append(f"Their last search: {json.dumps(inputs)}")
    if turn.memory.asked is not None:
        lines.append(f"We asked what they like. They said before: {json.dumps(turn.memory.asked)}")
    for item in cart_now.items:
        lines.append(
            f"In the cart: {item.quantity} {item.name}, ₹{item.price}, Spice {item.spice_level} "
            f"(dish_id {item.dish_id})"
        )
        if turn.memory.swap and turn.memory.swap.dish_id == item.dish_id:
            lines.append(
                f"The dishes you offered are to replace {item.name} (dish_id {item.dish_id})."
            )
    if not cart_now.items:
        lines.append("The cart is empty.")
    if turn.quantity:
        lines.append(f"They want {turn.quantity} of the next dish they choose.")
    if cart_now.avoid_allergens:
        lines.append(f"Allergies said in chat: {', '.join(cart_now.avoid_allergens)}")
    if speaks_of_past_orders(turn.text):
        lines.append(
            "You can't see their earlier orders. Never name one, and never say what they usually "
            'have. For their usual, ask them to write only "my usual".'
        )
    if turn.budget:
        lines.append(f"Budget for one order: ₹{turn.budget}")
    if turn.explained:
        names = " and ".join(ALLERGENS[name].lower() for name in turn.explained)
        lines.append(f"We asked which allergy they mean: {names}. It is saved for this chat.")
    if order:
        row, status = order
        lines.append(f"Latest order: order_id {row.id}, {row.restaurant_name}, {status}")
    return "\n".join(lines)


def with_question(turn: Turn, words: str) -> str:
    """Our words, and "Should I save it?" below them if someone just named an allergy."""
    return "\n\n".join(part for part in (words, ask_to_save(turn.memory)) if part)


def closing_words(turn: Turn) -> str:
    """The question at the end, when there is one. Our code writes it, never the AI, so that a
    "yes" can only be an answer to exactly this question."""
    if turn.preview:
        turn.memory.order_waits = True
        order = PreviewAnswer.model_validate(turn.preview)
        is_over = over_budget(order.total, turn.budget) is not None
        if order.question or is_over:
            words = [first_question(order, turn.budget)]
        elif is_from_the_list(turn, order):
            words = [picked_question(order)]
        else:
            words = ["Here is your order.", first_question(order, turn.budget)]
        lines = [turn.aside, *turn.notes, *turn.swapped, " ".join(words)]
        return "\n".join(line for line in lines if line)
    words = [turn.aside] if turn.aside else []
    words += turn.swapped
    if finds := finds_to_show(turn):
        turn.memory.order_waits = False  # they are choosing again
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


def is_from_the_list(turn: Turn, order: PreviewAnswer) -> bool:
    if turn.named is None or turn.named.is_open:
        return False
    return any(item.dish_id in turn.named.ids for item in order.items)


def finds_to_show(turn: Turn) -> list[Find]:
    """The dishes that the person can choose from. Not those that the AI searched for only to
    add them: after that the cart is the answer."""
    if not turn.tried_to_add:
        return turn.finds
    return [find for find in turn.finds if find.for_choosing or find.question]


def finish_turn(turn: Turn) -> None:
    """Saves the answer and ends the token. Also called when the browser went away."""
    if len(set(turn.changed)) == 1:
        turn.memory.last_changed = turn.changed[0]
    with transaction() as db:
        end_token(db, turn.token)
        conversation = require_chat(db, turn.user_id, turn.conversation_id)
        save_state(db, conversation, turn.memory)
        add_message(
            db,
            turn.conversation_id,
            "genie",
            "\n\n".join(part.strip() for part in turn.reply if part.strip()),
            steps=[say_in(turn.memory.language, step) for step in turn.steps],
            preview_id=UUID(turn.preview["confirmation_id"]) if turn.preview else None,
            ai_model=turn.ai_model,
        )
        for category in dict.fromkeys(turn.flags):
            save_flag(db, turn.user_id, category, "replaced", turn.said)
