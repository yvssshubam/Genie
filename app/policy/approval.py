"""Which orders need a person's yes. Pure rules: no database and no AI."""

from typing import Literal

# "human": a person is there and can say yes. "contract": a test token, with nobody behind it.
# The server decides this from the login or the token. It is never read from a request.
ApprovalMode = Literal["human", "contract"]

HIGH_VALUE_ABOVE = 2000  # rupees. Exactly 2,000 is still a normal order

REASON_IN_WORDS = {
    "ABOVE_2000": "This order is above ₹2,000.",
    "OVER_BUDGET": "This order is above your budget.",
}

IS_THAT_OKAY = "Is that okay?"


def approval_reasons(total: int, budget: int | None) -> list[str]:
    """Why this order needs extra care. Empty for a normal order."""
    reasons = []
    if total > HIGH_VALUE_ABOVE:
        reasons.append("ABOVE_2000")
    if budget is not None and total > budget:
        reasons.append("OVER_BUDGET")
    return reasons


def over_budget(total: int, budget: int | None) -> str | None:
    """The one sentence about a total above the budget, for the chat, the pages and the voice. Only
    the numbers: it never judges."""
    if budget is None or total <= budget:
        return None
    return f"The total is ₹{total}, ₹{total - budget} over your ₹{budget} budget."


def above_saved_budget(total: int, budget: int | None) -> str | None:
    if budget is None or total <= budget:
        return None
    return f"₹{total:,} is ₹{total - budget:,} above the saved budget of ₹{budget:,}."


def needs_a_person(mode: ApprovalMode, reasons: list[str]) -> bool:
    """The only place that treats test tokens differently.

    A person must say yes to every order. A test token may finish a normal order with the
    confirmation id alone, and never one that needs extra care.
    """
    if mode == "human":
        return True
    if mode == "contract":
        return bool(reasons)
    raise ValueError(f"unknown approval mode: {mode}")
