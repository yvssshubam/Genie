"""What previews and orders give back, to the website and to the MCP tools.

PreviewAnswer and OrderAnswer may go to an AI, so they hold only a label for the place.
The full address is only in PreviewPage and OrderPage, for the person's own web page.
"""

from datetime import datetime

from pydantic import BaseModel, Field

from app.policy.approval import REASON_IN_WORDS
from app.services.answers import ReasonInfo

ASK_ADDRESS = "Where should we deliver?"


class OrderLine(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    line_total: int


class PreviewLine(OrderLine):
    """A line on our own pages. The tools give back an OrderLine, without the spice."""

    spice_level: int | None = None  # None: the preview is older than this field


class ApprovalInfo(BaseModel):
    required: bool
    reasons: list[ReasonInfo]  # empty for a normal order
    url: str | None  # the page where the person says yes. None for a test token


class PreviewAnswer(BaseModel):
    # Only for a person's assistant, such as Claude: see assistant_words.py. An AI reads from the
    # top, so it comes first.
    tell_the_customer: list[str] = Field(default=[], exclude_if=lambda words: not words)
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    city: str
    items: list[OrderLine]
    total: int  # whole rupees
    eta_minutes: int
    deliver_to: str  # a label such as "Home, Pune". The approval page shows it too
    notes: list[str]  # tell the person all of these
    question: str | None  # the person must answer this on the approval page first
    approval: ApprovalInfo
    expires_at: datetime


class PreviewPage(PreviewAnswer):
    """Only for the approval page and the card in the chat, of the logged-in person."""

    items: list[PreviewLine]
    address_text: str | None
    order_id: str | None  # set when this preview was ordered
    replaced_by: str | None  # the new preview, made when the address was given
    problem: ReasonInfo | None  # why it can't be ordered any more


class OrderAnswer(BaseModel):
    order_id: str
    status: str
    can_cancel: bool
    restaurant_id: str
    restaurant_name: str
    city: str
    items: list[OrderLine]
    total: int
    eta_minutes: int  # counted from placed_at
    deliver_to: str
    placed_at: datetime
    # Only the tools fill it in, for a person who can log in. When empty, it is left out.
    order_url: str | None = Field(default=None, exclude_if=lambda url: url is None)


class OrderList(BaseModel):
    """Only for the page "Your orders" of the logged-in person."""

    orders: list[OrderAnswer]  # the newest first


class OrderUpdate(OrderAnswer):
    """Only for our website: what the chat says about an order by itself."""

    line: str | None  # in the language of the chat. None: just placed, which the chat says already
    since: datetime  # when this status began


class OrderUpdates(BaseModel):
    orders: list[OrderUpdate]  # the newest first


class PlacedOrder(OrderAnswer):
    already_placed: bool  # the same confirmation id was sent again


class OrderPage(OrderAnswer):
    """Only for the order page of the logged-in person."""

    address_text: str


def show_approval_reasons(codes: list[str]) -> list[ReasonInfo]:
    return [ReasonInfo(code=code, message=REASON_IN_WORDS[code]) for code in codes]
