"""Tells an open page about its orders the moment a status changes (server-sent events).

Vercel's free plan ends a connection after 5 minutes, so we end it after 4 and the page comes
again. The first event always has the status of now, so nothing is lost between two streams.

The events: a message with the orders, "ping" (still here) and "again" (please reconnect).
"""

import logging
import time
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import NamedTuple
from uuid import UUID

import anyio
from anyio import to_thread
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import transaction
from app.policy.order_status import is_active
from app.services.order_updates import recent_orders, show_updates
from app.services.rate_limits import count_try, hash_key
from app.services.sessions import find_user_id

logger = logging.getLogger("twiggy.orders")

LONGEST = 240  # seconds
CHECK_EVERY = 3  # seconds
PING_EVERY = 15  # seconds. The page gives up a stream that is silent for 25: see followOrders.js
STREAMS_PER_MINUTE = 30  # of one person. Each one asks the database for minutes
STREAM_HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}

pause = anyio.sleep  # the tests put their own clock here
seconds_now = time.monotonic


class Look(NamedTuple):
    statuses: dict[UUID, str]
    news: str | None  # the answer of /api/orders/updates. None: nothing changed
    is_over: bool  # no order is on its way


def count_stream(user_id: UUID) -> None:
    key = hash_key("order-stream", str(user_id))
    count_try(key, STREAMS_PER_MINUTE, timedelta(minutes=1))


def look(token: str, before: dict[UUID, str] | None) -> Look | None:
    """One check, in its own short transaction. None: the person has logged out.

    The person comes from the login each time, so a stream never outlives it.
    """
    with transaction() as db:
        user_id = find_user_id(db, token)
        if user_id is None:
            return None
        recent = recent_orders(db, user_id)
        statuses = {order.id: status for order, status in recent}
        is_over = not any(is_active(status) for status in statuses.values())
        if statuses == before:
            return Look(statuses, None, is_over)
        return Look(statuses, show_updates(db, user_id, recent).model_dump_json(), is_over)


async def stream_updates(token: str) -> AsyncIterator[str]:
    """No database connection is held while it waits."""
    started = last_sent = seconds_now()
    before = None
    while True:
        try:
            now = await to_thread.run_sync(look, token, before)
        except SQLAlchemyError as error:
            # The page notices that the stream has ended, and asks in the old way.
            logger.warning("order stream stopped: %s", type(error).__name__)
            return
        if now is None:
            return
        before = now.statuses
        if now.news:
            yield event(now.news)
            last_sent = seconds_now()
        if now.is_over:
            return
        if seconds_now() - started >= LONGEST:
            yield event("{}", "again")
            return
        if seconds_now() - last_sent >= PING_EVERY:
            yield event("{}", "ping")
            last_sent = seconds_now()
        await pause(CHECK_EVERY)


def event(data: str, name: str | None = None) -> str:
    return f"event: {name}\ndata: {data}\n\n" if name else f"data: {data}\n\n"
