"""The status of an order, worked out from the time since it was placed.

No restaurant answers here, so time stands in for one. Nothing has to run in the background.
"""

ACCEPTED_AFTER = 1  # minutes
PREPARING_AFTER = 3  # minutes. Until then the order can be cancelled


def status_after(minutes: float, prep_minutes: int, eta_minutes: int) -> str:
    """The food leaves when the slowest dish is cooked, and arrives at the delivery time."""
    if minutes < ACCEPTED_AFTER:
        return "PLACED"
    if minutes < PREPARING_AFTER:
        return "ACCEPTED"
    if minutes >= eta_minutes:
        return "DELIVERED"
    return "PREPARING" if minutes < prep_minutes else "OUT_FOR_DELIVERY"


def reached_after(status: str, prep_minutes: int, eta_minutes: int) -> int:
    """The minute in which such an order got this status: status_after(), read backwards."""
    starts = {
        "PLACED": 0,
        "ACCEPTED": ACCEPTED_AFTER,
        "PREPARING": PREPARING_AFTER,
        "OUT_FOR_DELIVERY": max(PREPARING_AFTER, prep_minutes),
        "DELIVERED": max(PREPARING_AFTER, eta_minutes),
    }
    return starts[status]


def is_active(status: str) -> bool:
    """On its way: something can still change by itself."""
    return status not in ("DELIVERED", "CANCELLED")


def can_cancel(status: str) -> bool:
    return status in ("PLACED", "ACCEPTED")
