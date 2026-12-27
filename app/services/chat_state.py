"""What one chat with Genie remembers. Our code writes it, never the AI and never the browser."""

from typing import Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.models import Conversation
from app.policy.hinglish import Language
from app.policy.how_many import Count


class ShownDish(BaseModel):
    """A dish that Genie offered, so that "the second one" has a meaning later."""

    dish_id: str
    name: str
    price: int
    restaurant_id: str
    restaurant_name: str
    spice_level: int = 0


Comparison = Literal["less_spicy", "spicier", "cheaper"]


class Swap(BaseModel):
    """They want another dish in the place of this one. The cart changes only when they pick."""

    dish_id: str  # in the cart
    search: dict = {}  # what the new dish must be
    anywhere: bool = False  # the new dish can be from another restaurant: "the normal one"
    than: list[Comparison] = []  # compared with the old dish: only for our words


class ShownList(BaseModel):
    """An earlier list, for "show those three again"."""

    ids: list[str]
    search: dict = {}


class Choice(BaseModel):
    """A button under Genie's last message. A tap, or the same words typed, needs no AI."""

    label: str
    # search: does `search`. anything: the same, with each pick from another cuisine.
    # more: the last search again, without the dishes shown so far. ask: asks what they like.
    # quantity: `quantity` of `dish_id`, which is in the cart. swap: dishes for `swap`.
    # keep: the cart stays as it is. allergy: the answer to "which of these?".
    # remove: takes `dish_id` out of the cart.
    # add: the yes to "Shall I add it to your cart?", for `quantity` of `dish_id`.
    how: Literal[
        "search", "anything", "more", "ask", "quantity", "swap", "keep", "allergy", "add", "remove"
    ] = "search"
    search: dict = {}  # inputs of search_restaurants
    dish_id: str = ""
    quantity: int = 0  # with "search": of the dish they pick after it
    swap: Swap | None = None
    replace_cart: bool = False  # with "add": the other restaurant's food goes, as we asked


class ChatState(BaseModel):
    language: Language = "english"  # of the person's last message that shows one
    results: list[ShownDish] = []  # the last dishes offered, in the order they were shown
    lists: list[ShownList] = []  # the last lists, the newest at the end. An order doesn't end them
    budget: int | None = None  # named in this chat. None: the profile's budget counts
    budget_is_wish: bool = (
        False  # it came with a wish, such as "spicy, under 300", and goes with it
    )
    budget_asked: bool = False  # "keep to your usual budget?" is asked once in a chat
    budget_open: bool = False  # our last message asked it, so "500" alone is an answer
    budget_changes: int = 0  # how often a box on a page changed it: see save_state()
    choices: list[Choice] = []  # the buttons under the last message
    last_search: dict | None = None  # its inputs, for "not these" and "less spicy"
    picks_are: str = "dishes"  # what the last search showed: see app/policy/picks.py
    seen: list[str] = []  # ids of all dishes shown for that search
    refusals: int = 0  # how often they said "not these" to it
    asked: dict | None = None  # we asked what they like: the limits they had given already
    asked_about: str | None = None  # the word we asked about, such as "light"
    low_ratings_said: list[str] = []  # restaurants whose low rating was said in this chat
    last_changed: str | None = None  # the one dish that Genie's last message put in the cart
    counts: list[Count] = []  # "do dosa": the numbers of dishes that are not in the cart yet
    pending_quantity: int | None = None  # "make it two" with an empty cart: for the next dish
    swap: Swap | None = None  # `results` are offered in the place of this dish
    asked_to_clear: bool = False  # our last message asked to clear another restaurant's food
    clear_for: list[str] = []  # ids of the dishes that we asked it for
    order_waits: bool = False  # an order was shown, and nothing has replaced it yet
    # "Should I save it?" The allergies themselves are on the cart, not here. These are only
    # about the question: see app/genie/allergy_question.py.
    allergies_to_ask: list[str] = []  # named in this chat, and the question comes later
    allergies_asked: list[str] = []  # each one is asked once in a chat
    allergy_question: list[str] = []  # asked and not answered yet: the page shows two buttons
    asked_to_save: bool = False  # our last message asked it, so "yes" alone is an answer
    # On the cart because of Genie's chat alone: Claude or Cursor never gave them. Only these end
    # with the chat. Written by note_genie_only() alone.
    genie_only: list[str] = []
    # The message with an allergy that we couldn't read. We asked which of the seven it is, and
    # show no dish before the answer. Then this message is read again.
    unclear_message: str = ""


BUDGET_FIELDS = {"budget", "budget_is_wish", "budget_asked", "budget_open", "budget_changes"}


MOST_LISTS = 5


def keep_list(state: ChatState) -> None:
    """After dishes were shown. Each list is there once."""
    if state.results:
        ids = [dish.dish_id for dish in state.results]
        now = ShownList(ids=ids, search=state.last_search or {})
        others = [one for one in state.lists if one.ids != now.ids]
        state.lists = [*others, now][-MOST_LISTS:]


def after_order(state: ChatState) -> ChatState:
    """What is left when an order is placed. The wishes were for that order. Allergies are not
    in here at all: they are saved on the cart, and stay."""
    return ChatState(
        language=state.language,
        lists=state.lists,
        budget=None if state.budget_is_wish else state.budget,
        budget_asked=state.budget_asked,
        budget_changes=state.budget_changes,
        low_ratings_said=state.low_ratings_said,
        allergies_to_ask=state.allergies_to_ask,
        allergies_asked=state.allergies_asked,
        allergy_question=state.allergy_question,
        unclear_message=state.unclear_message,
    )


def read_state(conversation: Conversation) -> ChatState:
    return ChatState.model_validate(conversation.state)


def save_state(db: Session, conversation: Conversation, state: ChatState) -> None:
    """`state` can be as old as the start of Genie's answer, and Claude can give an allergy
    meanwhile. So `genie_only` stays as it is in the database. So does a budget that the person
    changed on a page since then."""
    now = lock_state(db, conversation)
    keep = {"genie_only"}
    if now.budget_changes > state.budget_changes:
        keep |= BUDGET_FIELDS
    conversation.state = state.model_dump() | now.model_dump(include=keep)
    db.flush()


def lock_state(db: Session, conversation: Conversation) -> ChatState:
    """The newest state. Other writers of it wait until this transaction ends. Lock the cart
    before it, never after it."""
    db.refresh(conversation, with_for_update={"key_share": True})  # new messages needn't wait
    return read_state(conversation)
