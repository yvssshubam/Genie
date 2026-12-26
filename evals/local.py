"""Keeps the evals on this computer: only the local test database, never the live site."""

import os
import subprocess

from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import Session

from app.config import AiChoice, database_url
from app.db.guard import check_test_database
from app.db.models import RateLimit
from app.db.session import get_engine
from app.genie.ai_state import calls_today, day_key

LEFT_FOR_THE_LIVE_SITE = 200  # calls of each model a day. It uses the same free quota


def use_test_database() -> None:
    """The same server and login as DATABASE_URL, but always twiggy_test."""
    url = make_url(database_url()).set(database="twiggy_test")
    check_test_database(url)
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    get_engine.cache_clear()


def calls_in_dev_database(choice: AiChoice) -> int:
    """The website on this laptop counts its AI calls in twiggy_dev. It is only read here."""
    url = make_url(database_url()).set(database="twiggy_dev")
    engine = create_engine(url, connect_args={"connect_timeout": 10})
    try:
        with Session(engine) as db:
            row = db.get(RateLimit, day_key(choice))
            return row.count if row else 0
    finally:
        engine.dispose()


def used_today(choice: AiChoice) -> int:
    """On this laptop, in both databases. The calls of the live site can't be seen from here."""
    return calls_today(choice) + calls_in_dev_database(choice)


def calls_left(choice: AiChoice) -> int:
    return max(0, choice.daily_limit - LEFT_FOR_THE_LIVE_SITE - used_today(choice))


def code_version() -> str:
    """The commit, and "+changes" when some code is not committed yet."""

    def git(*words: str) -> str:
        return subprocess.run(["git", *words], capture_output=True, text=True).stdout.strip()

    changes = git("status", "--porcelain", "--", "app", "evals/run.py", "evals/run_mcp.py")
    return git("rev-parse", "--short", "HEAD") + ("+changes" if changes else "")
