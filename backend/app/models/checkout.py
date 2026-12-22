from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from .accounts import User
from .catalog import Dish, Restaurant


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (UniqueConstraint("id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    version: Mapped[int] = mapped_column(default=1)
    restrictions: Mapped[dict | None] = mapped_column(JSON)

    user: Mapped[User] = relationship(back_populates="cart")
    items: Mapped[list[CartItem]] = relationship(
        back_populates="cart", cascade="all, delete-orphan"
    )
    confirmations: Mapped[list[OrderConfirmation]] = relationship(back_populates="cart")


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="positive_quantity"),)

    cart_id: Mapped[int] = mapped_column(ForeignKey("carts.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]

    cart: Mapped[Cart] = relationship(back_populates="items")
    dish: Mapped[Dish] = relationship()


class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"
    __table_args__ = (
        # The pair must identify the same cart, even if both IDs exist separately.
        ForeignKeyConstraint(["cart_id", "user_id"], ["carts.id", "carts.user_id"]),
        UniqueConstraint("id", "user_id"),
        CheckConstraint("total > 0", name="positive_total"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cart_id: Mapped[int]
    user_id: Mapped[int]
    cart_version: Mapped[int]
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    snapshot_digest: Mapped[str | None] = mapped_column(String(64))
    total: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    cart: Mapped[Cart] = relationship(back_populates="confirmations")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        ForeignKeyConstraint(
            ["confirmation_id", "user_id"],
            ["order_confirmations.id", "order_confirmations.user_id"],
        ),
        CheckConstraint("total > 0", name="positive_total"),
        CheckConstraint(
            "status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY',"
            "'DELIVERED','CANCELLED')", name="status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    confirmation_id: Mapped[int] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(String(24), default="PLACED")
    delivery_address: Mapped[str]
    total: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    stage_seconds: Mapped[int | None]
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_estimate: Mapped[dict | None] = mapped_column(JSON)

    user: Mapped[User] = relationship(back_populates="orders")
    restaurant: Mapped[Restaurant] = relationship()
    confirmation: Mapped[OrderConfirmation] = relationship(viewonly=True)
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("unit_price > 0", name="positive_price"),
    )

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    dish_name: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]

    order: Mapped[Order] = relationship(back_populates="items")
    dish: Mapped[Dish] = relationship()
