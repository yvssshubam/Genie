"""The database connection."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine

from app.config import database_url


@lru_cache
def get_engine() -> Engine:
    """One shared engine, made on first use, so importing the app never needs a database."""
    return create_engine(database_url(), pool_pre_ping=True)
