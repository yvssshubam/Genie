"""Sentences that Claude or Cursor must pass on to the customer.

They are only for a person's own key. Genie has its own words and a budget for each chat, and
nobody is behind a test token.
Each sentence stands alone. An AI that reads "above the budget" beside "approve it" says that one
is the reason for the other. But every order from an assistant is approved, whatever it costs.
"""

from app.policy.approval import HIGH_VALUE_ABOVE, REASON_IN_WORDS, above_saved_budget
from app.services.answers import SearchAnswer
from app.services.order_answers import ASK_ADDRESS, PreviewAnswer

EVERY_ORDER = (
    "Every order from an assistant is approved on the Twiggy website. Approving places the order."
)
NO_ADDRESS = "There is no delivery address yet. The Twiggy website asks for it."


def search_budget_note(answer: SearchAnswer, budget: int | None) -> str | None:
    """Which of the shown dishes cost more than the saved budget. Nothing is hidden."""
    if budget is None:
        return None
    offered = answer.picks or (answer.no_match.alternatives if answer.no_match else [])
    count, above = len(offered), sum(dish.price > budget for dish in offered)
    limit = f"above the saved budget of ₹{budget:,}. Tell the customer"
    if above and count == 1:
        return f"This dish is {limit}."
    if above and above == count:
        return f"{'Both' if count == 2 else f'All {count}'} dishes are {limit}."
    if above:
        return f"{above} of the {count} dishes {'is' if above == 1 else 'are'} {limit}."
    if any(dish.price > budget for match in answer.restaurants for dish in match.dishes):
        return f"Some dishes listed under restaurants are {limit} if you show one."
    return None


def order_sentences(preview: PreviewAnswer, budget: int | None) -> list[str]:
    """In the order in which the customer should hear them."""
    asks = None
    if preview.question == ASK_ADDRESS:
        asks = NO_ADDRESS
    elif preview.question:
        asks = f"{preview.question} The Twiggy website asks this, and for the delivery address."
    sentences = [
        above_saved_budget(preview.total, budget),
        REASON_IN_WORDS["ABOVE_2000"] if preview.total > HIGH_VALUE_ABOVE else None,
        asks,
        EVERY_ORDER,
        preview.approval.url,
    ]
    return [sentence for sentence in sentences if sentence]


def for_an_assistant(preview: PreviewAnswer, budget: int | None) -> PreviewAnswer:
    preview.tell_the_customer = order_sentences(preview, budget)
    # The sentences say it already. Beside "required: true" it would look like the reason.
    preview.approval.reasons = []
    return preview
