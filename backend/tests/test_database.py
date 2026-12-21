from datetime import datetime, timedelta, timezone
from io import StringIO

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.models import Cart, CartItem, Dish, Order, OrderConfirmation, OrderItem, User, UserProfile


def test_migration_round_trip(session, migration_config):
    command.check(migration_config)
    command.downgrade(migration_config, "base")
    assert set(inspect(session.bind).get_table_names()) <= {"alembic_version"}
    command.upgrade(migration_config, "head")
    command.check(migration_config)


def test_postgres_migration_compiles_offline(migration_config, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/twiggy")
    migration_config.output_buffer = StringIO()
    command.upgrade(migration_config, "head", sql=True)
    sql = migration_config.output_buffer.getvalue()
    assert "CREATE TABLE order_confirmations" in sql
    assert "TIMESTAMP WITH TIME ZONE" in sql
    assert "CREATE TABLE order_items" in sql


def make_user(name):
    return User(
        email=f"{name}@example.test", password_hash="test-only", cart=Cart(),
        profile=UserProfile(city="Pune", diet="eggetarian", allergens=["soy"], budget=400),
    )


def preview(cart_id, user_id):
    return OrderConfirmation(
        cart_id=cart_id, user_id=user_id, cart_version=1, total=343, token_digest="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )


def make_order(user_id, confirmation_id):
    return Order(
        user_id=user_id, restaurant_id="R001", delivery_address="Test address",
        confirmation_id=confirmation_id, total=343,
        items=[OrderItem(dish_id="D0001", dish_name="Mysore Masala Dosa",
                         unit_price=343, quantity=1)],
    )


def test_relationships_and_order_snapshot(catalog):
    user = make_user("one")
    dish = catalog.get(Dish, "D0001")
    user.cart.items.append(CartItem(dish=dish, quantity=1))
    catalog.add(user)
    catalog.flush()
    confirmation = preview(user.cart.id, user.id)
    catalog.add(confirmation)
    catalog.flush()
    order = make_order(user.id, confirmation.id)
    catalog.add(order)
    catalog.commit()

    assert user.profile.user == user.cart.user == order.user
    assert user.cart.items[0].dish.restaurant == order.restaurant
    assert user.orders[0].confirmation.cart == user.cart
    assert order.status == "PLACED"
    user.cart.items.clear()
    dish.price += 100
    catalog.commit()
    assert not user.cart.items
    assert order.items[0].unit_price == 343
    assert order.items[0].dish.price == 443


def test_foreign_keys_enabled(session):
    session.add(Cart(user_id=12345))
    with pytest.raises(IntegrityError):
        session.commit()


def test_confirmation_owner_must_match_cart(session):
    first, other = make_user("first"), make_user("other")
    session.add_all([first, other])
    session.flush()
    session.add(preview(first.cart.id, other.id))
    with pytest.raises(IntegrityError):
        session.commit()


def test_order_rejects_cross_user_confirmation_and_reuse(catalog):
    first, other = make_user("first"), make_user("other")
    catalog.add_all([first, other])
    catalog.flush()
    confirmation = preview(first.cart.id, first.id)
    catalog.add(confirmation)
    catalog.commit()

    catalog.add(make_order(other.id, confirmation.id))
    with pytest.raises(IntegrityError):
        catalog.commit()
    catalog.rollback()
    catalog.add(make_order(first.id, confirmation.id))
    catalog.commit()
    catalog.add(make_order(first.id, confirmation.id))
    with pytest.raises(IntegrityError):
        catalog.commit()


@pytest.mark.parametrize("quantity", [0, -1])
def test_invalid_cart_quantities(catalog, quantity):
    user = make_user("quantity")
    user.cart.items.append(CartItem(dish_id="D0001", quantity=quantity))
    catalog.add(user)
    with pytest.raises(IntegrityError):
        catalog.commit()
