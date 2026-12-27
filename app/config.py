"""Settings. This is the only file that reads .env or environment variables."""

import os
from pathlib import Path
from typing import NamedTuple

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


# The AI models of Genie


class AiChoice(NamedTuple):
    provider: str  # "google" or "groq"
    model: str
    daily_limit: int  # requests a day on the free plan


DEFAULT_AI_ORDER = (
    "google:gemini-3.5-flash-lite=500,groq:openai/gpt-oss-120b=100,google:gemini-3.1-flash-lite=500"
)
AI_KEYS = {"google": "GEMINI_API_KEY", "groq": "GROQ_API_KEY"}


def ai_order() -> list[AiChoice]:
    """Which AI is tried first, second and so on: "provider:model=requests a day", with commas."""
    choices = []
    for part in (os.environ.get("AI_PROVIDER_ORDER") or DEFAULT_AI_ORDER).split(","):
        provider, _, rest = part.strip().partition(":")
        model, _, limit = rest.rpartition("=")
        if provider not in AI_KEYS or not model or not limit.isdecimal():
            raise RuntimeError(f"AI_PROVIDER_ORDER has a part that is not right: {part!r}")
        choices.append(AiChoice(provider, model, int(limit)))
    return choices


def ai_key(provider: str) -> str | None:
    return os.environ.get(AI_KEYS[provider]) or None


def ai_stop_percent() -> int:
    """We stop before the provider does, so its limit is never really reached."""
    return int(os.environ.get("AI_STOP_PERCENT") or 90)


# The limits of our own chat. None of them is for /mcp: its limit is in app/services/tokens.py.

LONGEST_MESSAGE = 1000  # letters. A longer message is not answered
LONGEST_READ = 4000  # but up to here we still read an allergy from it
ANSWER_TOKENS = 1000  # for one request to an AI. Its hidden thinking counts too
ACTIVE_ORDERS = 5  # ordered in the chat, while they are still on the way


def messages_per_day() -> int:
    """How many messages of one person an AI reads in a day."""
    return int(os.environ.get("MESSAGES_PER_DAY") or 25)


def demos_per_day() -> int:
    """How often "Try the demo" works from one IP address."""
    return int(os.environ.get("DEMOS_PER_DAY") or 30)


def ai_tool_calls() -> int:
    """How many tools Genie may use for one message."""
    return int(os.environ.get("AI_TOOL_CALLS") or 8)


# Listening: Gnani writes down what a person said to our page


def gnani_key() -> str | None:
    """Without it, the page listens with the browser's own feature."""
    return os.environ.get("GNANI_API_KEY") or None


def voice_clips_per_day() -> int:
    """How many spoken messages of one person we send to Gnani in a day."""
    return int(os.environ.get("VOICE_CLIPS_PER_DAY") or 60)


def gnani_calls_per_day() -> int:
    """And how many of all people together, because every second of sound costs money."""
    return int(os.environ.get("GNANI_CALLS_PER_DAY") or 500)


# Speaking: Gnani reads Genie's answers aloud, with the same key. Without it, the browser does it


def voice_answers_per_day() -> int:
    """How many answers Gnani reads to one person in a day."""
    return int(os.environ.get("VOICE_ANSWERS_PER_DAY") or 60)


def gnani_answers_per_day() -> int:
    """And to all people together. Each letter costs money: about half a rupee for an answer."""
    return int(os.environ.get("GNANI_ANSWERS_PER_DAY") or 300)


# The weather offer on the first menu page


def pretend_weather() -> str | None:
    """ "rain", "hot" or "cold", to see each offer on a local computer. Never on the live site."""
    return None if on_vercel() else os.environ.get("PRETEND_WEATHER", "").strip().lower() or None


# The admin page


def admin_emails() -> set[str]:
    """Who may open /admin. Nobody, when it is not set."""
    parts = (os.environ.get("ADMIN_EMAILS") or "").split(",")
    return {part.strip().lower() for part in parts if part.strip()}
