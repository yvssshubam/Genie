from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.db.models import Dish, Restaurant
from app.policy.dish_types import DISH_TYPES, dish_types_in
from app.policy.safety import base_name
from app.seed import read_json, seed


def count(engine, model, *where):
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model).where(*where))


def test_tests_really_use_the_test_database(seeded):
    with seeded.connect() as connection:
        assert connection.scalar(text("SELECT current_database()")) == "twiggy_test"


def test_counts(seeded):
    assert count(seeded, Restaurant) == 120
    assert count(seeded, Dish) == 3000
    assert count(seeded, Restaurant, Restaurant.is_open.is_(False)) == 9


def test_every_restaurant_has_25_dishes(seeded):
    per_restaurant = select(func.count(Dish.id)).group_by(Dish.restaurant_id)
    with Session(seeded) as session:
        assert session.scalars(per_restaurant).all() == [25] * 120


def test_first_ids_exist(seeded):
    with Session(seeded) as session:
        assert session.get(Restaurant, "R001") is not None
        assert session.get(Dish, "D0001") is not None


def test_there_are_40_intents():
    assert len(read_json("intents.json")) == 40


def test_values_are_saved_exactly_as_in_the_files(seeded):
    with Session(seeded) as session:
        for model, file_name in ((Restaurant, "restaurants.json"), (Dish, "dishes.json")):
            saved = {row.id: row for row in session.scalars(select(model))}
            for item in read_json(file_name):
                for field, value in item.items():
                    assert getattr(saved[item["id"]], field) == value, (item["id"], field)


def test_desserts_restaurants_sell_exactly_the_five_desserts(seeded):
    """ "Sweet" means the cuisine "Desserts". That is only right while this holds."""
    desserts = {"Chocolate Brownie", "Fruit Custard", "Gulab Jamun", "Peanut Chikki", "Rasmalai"}
    query = select(Dish.name, Restaurant.cuisine).join(
        Restaurant, Dish.restaurant_id == Restaurant.id
    )
    with Session(seeded) as session:
        rows = session.execute(query).all()
    assert len(rows) == 3000
    assert {base_name(name) for name, cuisine in rows if cuisine == "Desserts"} == desserts
    assert not {base_name(name) for name, cuisine in rows if cuisine != "Desserts"} & desserts


def test_a_dish_type_is_always_a_word_in_the_dish_name(seeded):
    """No dish is put into a type by our own choice."""
    with Session(seeded) as session:
        names = set(session.scalars(select(Dish.name)))
    for name in names:
        words = set(name.lower().replace("(", " ").replace(")", " ").split())
        assert dish_types_in(name) == DISH_TYPES & words


def test_every_dish_starts_available(seeded):
    assert count(seeded, Dish, Dish.available.is_(True)) == 3000


def test_seeding_again_repairs_values_without_duplicates(seeded):
    original = next(dish for dish in read_json("dishes.json") if dish["id"] == "D0001")
    with Session(seeded) as session, session.begin():
        session.execute(update(Dish).where(Dish.id == "D0001").values(price=1, available=False))

    seed(seeded)

    with Session(seeded) as session, session.begin():
        dish = session.get(Dish, "D0001")
        price, available = dish.price, dish.available
        dish.available = True  # put it back before checking, so other tests are not affected
    assert price == original["price"]
    assert available is False  # "available" is ours, not the dataset's: seeding leaves it alone
    assert count(seeded, Restaurant) == 120
    assert count(seeded, Dish) == 3000
