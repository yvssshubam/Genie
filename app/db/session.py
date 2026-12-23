"""The database connection."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import database_url


@lru_cache
def get_engine() -> Engine:
    """One shared engine, made on first use, so importing the app never needs a database.

    hide_parameters keeps values such as addresses and allergies out of error logs.
    """
    return create_engine(database_url(), pool_pre_ping=True, hide_parameters=True)


@contextmanager
def transaction() -> Iterator[Session]:
    """Saves everything at the end of the "with" block, or nothing if there was an error."""
    # expire_on_commit=False: rows that were read can still be used after the block.
    with Session(get_engine(), expire_on_commit=False) as db, db.begin():
        yield db
