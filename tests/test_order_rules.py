"""Who must say yes to an order, and the status an order has. No database here."""

import pytest

from app.policy.approval import approval_reasons, needs_a_person
from app.policy.order_status import can_cancel, status_after


@pytest.mark.parametrize(
    ("total", "budget", "expected"),
    [
        (686, None, []),
        (2000, None, []),  # exactly 2,000 is not above 2,000
        (2001, None, ["ABOVE_2000"]),
        (500, 500, []),
        (501, 500, ["OVER_BUDGET"]),
        (2058, 5000, ["ABOVE_2000"]),
        (2058, 500, ["ABOVE_2000", "OVER_BUDGET"]),
    ],
)
def test_why_an_order_needs_extra_care(total, budget, expected):
    assert approval_reasons(total, budget) == expected


@pytest.mark.parametrize(
    ("mode", "reasons", "expected"),
    [
        ("human", [], True),  # a person always says yes, even to a small order
        ("human", ["ABOVE_2000"], True),
        ("contract", [], False),
        ("contract", ["ABOVE_2000"], True),
        ("contract", ["OVER_BUDGET"], True),
    ],
)
def test_who_needs_a_person(mode, reasons, expected):
    assert needs_a_person(mode, reasons) is expected


def test_an_unknown_mode_is_an_error():
    with pytest.raises(ValueError):
        needs_a_person("robot", [])


@pytest.mark.parametrize(
    ("minutes", "status"),
    [
        (0, "PLACED"),
        (0.9, "PLACED"),
        (1, "ACCEPTED"),
        (2.9, "ACCEPTED"),
        (3, "PREPARING"),
        (11.9, "PREPARING"),
        (12, "OUT_FOR_DELIVERY"),  # the cooking time ends
        (29.9, "OUT_FOR_DELIVERY"),
        (30, "DELIVERED"),
        (100_000, "DELIVERED"),
    ],
)
def test_the_status_follows_the_time_since_placing(minutes, status):
    assert status_after(minutes, prep_minutes=12, eta_minutes=30) == status


def test_every_order_goes_through_all_five_statuses():
    """For every cooking time in the dataset, 10 to 30 minutes, and a trip of 1 to 60 minutes."""
    order = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for prep in range(10, 31):
        for trip in range(1, 61):
            steps = [order.index(status_after(minute, prep, prep + trip)) for minute in range(100)]
            assert steps == sorted(steps)
            assert set(steps) == {0, 1, 2, 3, 4}


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("PLACED", True),
        ("ACCEPTED", True),
        ("PREPARING", False),
        ("OUT_FOR_DELIVERY", False),
        ("DELIVERED", False),
        ("CANCELLED", False),
    ],
)
def test_cancelling_is_only_possible_before_the_cooking_starts(status, expected):
    assert can_cancel(status) is expected
