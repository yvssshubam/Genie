"""Counts tries in the database, so the limit holds across all copies of the app."""

import hashlib
import math
from datetime import timedelta

from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.db.models import RateLimit
from app.db.session import transaction
from app.services.errors import TooManyTries


def hash_key(*parts: str) -> str:
    """What is being limited, as a hash, so no email or IP address is stored."""
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def count_try(key: str, limit: int, window: timedelta) -> None:
    """Counts one try. Raises TooManyTries when there are more than `limit` in the window.

    It is one SQL statement with its own transaction, so tries sent at the same moment are
    all counted, and the count stays even when the request fails afterwards.
    """
    is_over = RateLimit.window_start <= func.now() - window
    statement = (
        insert(RateLimit)
        .values(key=key, window_start=func.now(), count=1)
        .on_conflict_do_update(
            index_elements=["key"],
            set_={
                "window_start": case((is_over, func.now()), else_=RateLimit.window_start),
                "count": case((is_over, 1), else_=RateLimit.count + 1),
            },
        )
        .returning(RateLimit.count, RateLimit.window_start + window - func.now())
    )
    with transaction() as db:
        count, time_left = db.execute(statement).one()
    if count > limit:
        raise TooManyTries(retry_after=max(1, math.ceil(time_left.total_seconds())))


def reset_count(key: str) -> None:
    with transaction() as db:
        db.execute(update(RateLimit).where(RateLimit.key == key).values(count=0))


def read_count(key: str) -> int:
    with transaction() as db:
        return db.scalar(select(RateLimit.count).filter_by(key=key)) or 0


def start_window(key: str) -> None:
    """Remembers that something happened now."""
    now = {"window_start": func.now(), "count": 1}
    statement = insert(RateLimit).values(key=key, **now)
    with transaction() as db:
        db.execute(statement.on_conflict_do_update(index_elements=["key"], set_=now))


def is_in_window(key: str, window: timedelta) -> bool:
    """True when start_window() was called less than `window` ago."""
    query = select(RateLimit.key).where(
        RateLimit.key == key, RateLimit.window_start > func.now() - window
    )
    with transaction() as db:
        return db.scalar(query) is not None


def raise_count(key: str, count: int) -> None:
    """Makes a count that exists at least this high."""
    with transaction() as db:
        db.execute(
            update(RateLimit)
            .where(RateLimit.key == key)
            .values(count=func.greatest(RateLimit.count, count))
        )
