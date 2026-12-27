"""The list that Genie showed before, on the page once more.

The page shows the order as soon as there is one, and the dishes are gone from it. So the person can
ask for them, and the AI can't say "choose one of those three" while nobody sees them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.db.models import ChatMessage
from app.db.session import transaction
from app.genie.find import Find
from app.genie.waiter import list_again
from app.policy.in_hinglish import DISH_LINE, say_in
from app.services.chat_state import ChatState, ShownDish, ShownList
from app.services.profiles import require_profile

if TYPE_CHECKING:  # turn.py uses this file
    from app.genie.turn import Turn

HERE_AGAIN = "Here they are again:"
SOME_LEFT = "These can still be ordered:"
ONE_LEFT = "Only this one can still be ordered:"
WHAT_THEN = "What would you like?"
NONE_LEFT = f"None of those dishes can be ordered any more. {WHAT_THEN}"
NONE_SHOWN = f"I haven't shown you any dishes yet. {WHAT_THEN}"
LIST_MARK = "\ue001"  # where the AI spoke of dishes on the page. No message can hold this sign


def is_on_the_page(shown: list[ShownDish], before: list[ChatMessage]) -> bool:
    """False when an order came after the dishes: then the page has the order."""
    if not shown:
        return False
    for message in reversed(before):
        if message.preview_id or message.role == "order":
            return False
        if any(DISH_LINE.match(line) for line in message.text.split("\n")):
            return True
    return True


def which_list(memory: ChatState, is_on_page: bool, number: int) -> ShownList | None:
    """The newest one that the page doesn't show now. With "those three", one with three dishes."""
    now = [dish.dish_id for dish in memory.results]
    lists = list(memory.lists)
    if now and now not in [one.ids for one in lists]:
        lists.append(ShownList(ids=now, search=memory.last_search or {}))
    newest_first = lists[::-1]
    if is_on_page:  # it comes last: they see it already
        newest_first.sort(key=lambda one: one.ids == now)
    same_size = [one for one in newest_first if len(one.ids) == number]
    return next(iter(same_size or newest_first), None)


def find_list(db: Session, turn: Turn, number: int = 0) -> Find | None:
    """The dishes, each one checked again. None: there is no list, or nothing is left of it."""
    chosen = which_list(turn.memory, turn.list_on_page, number)
    if chosen is None:
        return None
    profile = require_profile(db, turn.user_id)
    find = list_again(db, profile, turn.memory, turn.cart, chosen.ids)
    if find is None:
        return None
    left = len(find.answer["picks"])
    is_whole = left == len(chosen.ids)
    find.words = HERE_AGAIN if is_whole and left > 1 else SOME_LEFT if left > 1 else ONE_LEFT
    find.search = chosen.search
    find.from_orders = True  # our heading says why they are here, and not each dish
    return find


def settle_the_list(turn: Turn) -> str:
    """Runs once, when the AI has finished. Its sentences about the dishes on the page stay only
    when the page shows some. If not, the last list is shown again. Returns what is new to show."""
    if not turn.about_the_list:
        return ""
    sentences, turn.about_the_list = turn.about_the_list, []
    is_found = any(find.answer and find.answer["picks"] for find in turn.finds)
    is_true = not turn.preview and (turn.list_on_page or is_found or turn.list_note is not None)
    shown = ""
    for number, part in enumerate(turn.reply):
        while LIST_MARK in part:
            words = sentences.pop(0) if is_true else ""
            part = part.replace(LIST_MARK, words, 1)
            shown += words
        turn.reply[number] = part if part.strip() else ""
    if is_true or turn.preview or turn.finds:
        return shown

    with transaction() as db:
        find = find_list(db, turn)
    if find:
        turn.finds.append(find)
    elif not any(turn.reply):
        shown = say_in(turn.memory.language, WHAT_THEN)
        turn.reply.append(shown)
    return shown
