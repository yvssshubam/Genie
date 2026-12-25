"""Remembers what was not about food, or was wrong in an answer, for the admin page.

Nobody is ever blocked because of it. After several in a short time, only messages about food go
to the AI for a few minutes: see app/genie/guard.py.
"""

from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Date, cast, delete, func, select
from sqlalchemy.orm import Session

from app.db.models import ScopeEvent
from app.services.rate_limits import hash_key, is_in_window, start_window

# declined: the whole message. cut: only a part of it. replaced: a sentence of the AI.
Action = Literal["declined", "cut", "replaced"]

FLAGS_TO_SLOW_DOWN = 3  # declined messages
FLAG_WINDOW = timedelta(minutes=10)
SLOW_FOR = timedelta(minutes=10)
KEEP_FLAGS = timedelta(days=30)
LONGEST_TEXT = 200


class FlagCount(BaseModel):
    day: date  # in India
    category: str
    action: str
    count: int


def slow_key(user_id: UUID) -> str:
    return hash_key("genie-slow", str(user_id))


def is_slowed(user_id: UUID) -> bool:
    return is_in_window(slow_key(user_id), SLOW_FOR)


def save_flag(db: Session, user_id: UUID, category: str, action: Action, text: str) -> None:
    """Also removes the flags that are too old, so nothing has to run in the background."""
    db.execute(delete(ScopeEvent).where(ScopeEvent.created_at < func.now() - KEEP_FLAGS))
    flag = ScopeEvent(user_id=user_id, category=category, action=action, text=text[:LONGEST_TEXT])
    db.add(flag)
    db.flush()
    if action == "declined" and count_declined(db, user_id) >= FLAGS_TO_SLOW_DOWN:
        start_window(slow_key(user_id))


def count_declined(db: Session, user_id: UUID) -> int:
    query = select(func.count()).select_from(ScopeEvent)
    query = query.filter_by(user_id=user_id, action="declined")
    return db.scalar(query.where(ScopeEvent.created_at > func.now() - FLAG_WINDOW))


def count_flags(db: Session) -> list[FlagCount]:
    """For each day and category. Never the texts: they can hold private things."""
    day = cast(func.timezone("Asia/Kolkata", ScopeEvent.created_at), Date)
    columns = (day, ScopeEvent.category, ScopeEvent.action)
    query = select(*columns, func.count()).group_by(*columns).order_by(day.desc(), *columns[1:])
    rows = db.execute(query.where(ScopeEvent.created_at > func.now() - KEEP_FLAGS)).all()
    return [FlagCount(day=one[0], category=one[1], action=one[2], count=one[3]) for one in rows]
