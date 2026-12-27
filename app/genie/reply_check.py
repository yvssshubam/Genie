"""Checks the AI's words before anyone sees them, one sentence at a time.

The rules are in app/policy/reply_rules.py. The words of our own code don't come through here.
"""

from app.genie.cart_truth import MARK
from app.genie.earlier_list import LIST_MARK, WHAT_THEN
from app.genie.turn import Turn
from app.policy.in_hinglish import say_in
from app.policy.reply_rules import (
    amounts_in,
    checked_sentence,
    prices_in,
    says_empty_cart,
    speaks_of_the_list,
    split_sentences,
)
from app.policy.scope import ONLY_FOOD


def add_words(turn: Turn, words: str) -> str:
    """Takes the next piece of the AI's answer. Returns what may be shown now: often nothing, until
    the sentence is finished."""
    sentences, turn.waiting = split_sentences(turn.waiting + words)
    return show_checked(turn, sentences)


def end_words(turn: Turn) -> str:
    """The answer, or this part of it, is over: the last sentence often has no space after it."""
    rest, turn.waiting = turn.waiting, ""
    return show_checked(turn, [rest] if rest else [])


def show_checked(turn: Turn, sentences: list[str]) -> str:
    """Also saves them in the answer, so that what is saved is what was shown."""
    if turn.has_code or not sentences:
        return ""
    known = known_prices(turn)
    shown_before = shown = ""  # before the last sentence about an empty cart, and after it
    for sentence in sentences:
        if says_empty_cart(sentence):  # cart_truth.py says what is true, when the AI has finished
            turn.reply[-1] += shown + MARK
            shown_before += shown
            shown = ""
            if sentence.strip().endswith("?"):  # "It's empty, so what would you like?"
                shown = say_in(turn.memory.language, WHAT_THEN) + " "
            continue
        checked, problem = checked_sentence(sentence, known)
        if problem:
            turn.flags.append(problem)
        if problem == "coding":
            turn.has_code = True
            # In the saved chat it takes the place of all the words.
            turn.reply[:] = [say_in(turn.memory.language, ONLY_FOOD)]
            return turn.reply[0]
        if checked != sentence:
            checked = say_in(turn.memory.language, checked)
            if checked in "".join(turn.reply) + shown:
                continue  # once is enough
            checked += " "
        elif speaks_of_the_list(sentence):  # earlier_list.py says if that is true, at the end
            turn.about_the_list.append(sentence)
            turn.reply[-1] += shown + LIST_MARK
            shown_before += shown
            shown = ""
            continue
        shown += checked
    turn.reply[-1] += shown
    return shown_before + shown


def known_prices(turn: Turn) -> set[float]:
    """The amounts that may be said: from the tools, from what Genie said before, and the person's
    own limit. A price that only the person named is not one of them."""
    before = [text for role, text in turn.history if role != "user"]
    known = {price for text in (turn.note, *before) for price in amounts_in(text)}
    known |= turn.prices | prices_in(turn.memory.last_search or {})
    return known | {limit for limit in (turn.budget, turn.named_price) if limit}
