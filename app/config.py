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


def allowed_hosts() -> list[str]:
    """The hostnames that may call /mcp: this computer, and our own address on Vercel.

    Vercel sets both variables by itself. The first is the main address of the site, the
    second is the address of one deployment. ":*" means any port.
    """
    hosts = ["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*"]
    for name in ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_URL"):
        host = os.environ.get(name)
        if host:
            hosts.append(host)
    return hosts
