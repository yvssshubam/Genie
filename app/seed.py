"""Loads the dataset into the database. Safe to run twice.

Run it with: uv run python -m app.seed
"""

import json
from pathlib import Path

from sqlalchemy import Connection, Engine
from sqlalchemy.dialects.postgresql import insert

from app.db.guard import confirm_live_change
from app.db.models import Base, Dish, Restaurant
from app.db.session import get_engine

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ROWS_PER_INSERT = 500


def read_json(file_name: str) -> list[dict]:
    path = DATA_DIR / file_name
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing. The README says how to get the dataset.")
    return json.loads(path.read_text(encoding="utf-8"))


def save_rows(connection: Connection, model: type[Base], rows: list[dict]) -> None:
    """Adds new rows. If an id already exists, updates that row instead of adding another."""
    for start in range(0, len(rows), ROWS_PER_INSERT):
        statement = insert(model).values(rows[start : start + ROWS_PER_INSERT])
        new_values = {field: statement.excluded[field] for field in rows[0] if field != "id"}
        connection.execute(statement.on_conflict_do_update(index_elements=["id"], set_=new_values))


def seed(engine: Engine) -> None:
    restaurants = read_json("restaurants.json")
    dishes = read_json("dishes.json")
    with engine.begin() as connection:  # one transaction: everything is saved, or nothing
        save_rows(connection, Restaurant, restaurants)
        save_rows(connection, Dish, dishes)
    print(f"Saved {len(restaurants)} restaurants and {len(dishes)} dishes.")


if __name__ == "__main__":
    confirm_live_change(get_engine().url)
    seed(get_engine())
