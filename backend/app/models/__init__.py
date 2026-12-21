"""Import all mapped classes so Alembic and SQLAlchemy see the entire schema."""

from .accounts import AuthSession, User, UserProfile
from .catalog import Dish, Restaurant
from .checkout import Cart, CartItem, Order, OrderConfirmation, OrderItem

__all__ = [
    "AuthSession", "User", "UserProfile", "Restaurant", "Dish", "Cart", "CartItem",
    "Order", "OrderItem", "OrderConfirmation",
]
