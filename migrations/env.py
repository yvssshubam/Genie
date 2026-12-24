"""Tells Alembic which database to change and which tables we want."""

from logging.config import fileConfig

from alembic import context

from app.db.guard import confirm_live_change
from app.db.models import Base
from app.db.session import get_engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

if context.is_offline_mode():
    raise SystemExit("Run migrations against a real database, without --sql.")

# The address comes from DATABASE_URL, like everywhere else.
confirm_live_change(get_engine().url)
with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
