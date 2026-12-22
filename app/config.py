"""Settings. This is the only file that reads .env or environment variables."""

import os
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_env_file(path: Path) -> None:
    """Loads .env if it exists. A variable that is already set keeps its value."""
    load_dotenv(path, override=False)


load_env_file(ENV_FILE)


def database_url() -> str:
    """The database address. Checked when it is needed, so the app can start without it."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    return url
