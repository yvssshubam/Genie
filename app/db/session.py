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

    pool_pre_ping replaces a connection that was closed while the live database slept.
    hide_parameters keeps values such as addresses and allergies out of error logs.
    prepare_threshold=None: the live database is behind a pooler, where two queries may use
    different server connections, so nothing is kept on the server for later.
    """
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        hide_parameters=True,
        connect_args={"prepare_threshold": None, "connect_timeout": 10},
    )


@contextmanager
def transaction() -> Iterator[Session]:
    """Saves everything at the end of the "with" block, or nothing if there was an error."""
    # expire_on_commit=False: rows that were read can still be used after the block.
    with Session(get_engine(), expire_on_commit=False) as db, db.begin():
        yield db
