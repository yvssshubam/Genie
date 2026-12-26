"""One JSON file for each run. It is saved after every request, so a run can go on later."""

import json
from datetime import datetime
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def path_of(name: str) -> Path:
    if not name.replace("-", "").replace(".", "").replace("_", "").isalnum():
        raise SystemExit("A name may have only letters, numbers, '-', '_' and '.'.")
    return RESULTS / f"{name}.json"


def load_run(name: str) -> dict:
    path = path_of(name)
    if not path.exists():
        raise SystemExit(f"There is no run named {name}.")
    return json.loads(path.read_text(encoding="utf-8"))


def open_run(name: str, through: str, model: str | None) -> dict:
    """The saved run, or a new one. A run never mixes two models."""
    if not path_of(name).exists():
        return {
            "name": name,
            "through": through,  # "genie" or "mcp"
            "model": model,
            "started": now(),
            "results": {},
            "stopped": [],  # requests that broke off because of the quota or the AI's server
        }
    run = load_run(name)
    if (run["through"], run["model"]) != (through, model):
        raise SystemExit(
            f"The run {name} was made with {run['through']} and {run['model']}. "
            "Give a new name: models are never mixed in one run."
        )
    return run


def save_run(run: dict) -> None:
    """Written beside the old file first, so that a crash can't leave half a file."""
    path = path_of(run["name"])
    path.parent.mkdir(exist_ok=True)
    new = path.with_suffix(".tmp")
    new.write_text(json.dumps(run, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    new.replace(path)
