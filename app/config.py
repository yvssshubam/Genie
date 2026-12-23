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


def on_vercel() -> bool:
    """Vercel sets VERCEL=1 by itself."""
    return os.environ.get("VERCEL") == "1"


def our_vercel_hosts() -> list[str]:
    """The main address of the site and the address of this deployment. Vercel sets both."""
    names = ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_URL")
    return [host for name in names if (host := os.environ.get(name))]


def site_url() -> str:
    """The address of our website, for links that people open from Claude or Cursor."""
    hosts = our_vercel_hosts()
    return f"https://{hosts[0]}" if on_vercel() and hosts else "http://localhost:8000"


def allowed_hosts() -> list[str]:
    """The hostnames that may call /mcp: this computer, and our own address on Vercel.

    ":*" means any port.
    """
    return ["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*", *our_vercel_hosts()]


def allowed_origins() -> list[str]:
    """The websites whose pages may send changes: only our own."""
    if on_vercel():
        return [f"https://{host}" for host in our_vercel_hosts()]
    # 5173 is the website while developing, 8000 is the built website.
    return [f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 8000)]
