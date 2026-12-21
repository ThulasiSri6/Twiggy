import json

import pytest
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import undefer

from app.config import DATASET_DIR
from app.models import Cart, CartItem, Dish, Restaurant, User
from scripts.seed import load_catalog, seed


def test_seed_exact_round_trip_and_repeat(session):
    assert seed(session) == {"restaurants": (120, 0), "dishes": (3000, 0)}
    assert seed(session) == {"restaurants": (0, 0), "dishes": (0, 0)}
    for model, rows in zip((Restaurant, Dish), load_catalog(DATASET_DIR), strict=True):
        stored = session.scalars(select(model).options(undefer("*")).order_by(model.id))
        assert [{key: getattr(obj, key) for key in rows[0]} for obj in stored] == rows


def test_reseed_repairs_source_values_without_deleting_cart(catalog):
    dish = catalog.get(Dish, "D0001")
    original = dish.price
    dish.price += 1
    user = User(email="seed@example.test", password_hash="test-only",
                cart=Cart(items=[CartItem(dish=dish, quantity=2)]))
    catalog.add(user)
    catalog.commit()
    assert seed(catalog) == {"restaurants": (0, 0), "dishes": (0, 1)}
    assert user.cart.items[0].dish.price == original
    assert user.cart.items[0].quantity == 2


def test_invalid_dish_rolls_back_restaurants(session, tmp_path):
    restaurants, dishes = load_catalog(DATASET_DIR)
    dishes[-1]["price"] = -1
    for name, rows in (("restaurants", restaurants), ("dishes", dishes)):
        (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(IntegrityError):
        seed(session, tmp_path)
    for model in (Restaurant, Dish):
        assert session.scalar(select(func.count()).select_from(model)) == 0


def test_duplicate_source_id_is_rejected_before_import(session, tmp_path):
    restaurants, dishes = load_catalog(DATASET_DIR)
    dishes[1]["id"] = dishes[0]["id"]
    for name, rows in (("restaurants", restaurants), ("dishes", dishes)):
        (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate Dish IDs"):
        seed(session, tmp_path)
    assert session.scalar(select(func.count()).select_from(Restaurant)) == 0


def test_untrusted_description_is_deferred(catalog):
    restaurant = catalog.get(Restaurant, "R007")
    assert "description" in inspect(restaurant).unloaded
    assert len(restaurant.dishes) == 25
    assert sum(not r.is_open for r in catalog.scalars(select(Restaurant))) == 9
