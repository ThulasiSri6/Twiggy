from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from .checkout import Cart, Order


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), deferred=True)

    profile: Mapped[UserProfile | None] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    cart: Mapped[Cart | None] = relationship(back_populates="user")
    orders: Mapped[list[Order]] = relationship(back_populates="user")


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class UserProfile(Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("diet IN ('veg','nonveg','jain','eggetarian')", name="diet"),
        CheckConstraint("budget > 0", name="positive_budget"),
        CheckConstraint(
            "(lat IS NULL AND lng IS NULL) OR (lat IS NOT NULL AND lng IS NOT NULL "
            "AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180)",
            name="coordinates",
        ),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    address: Mapped[str | None]
    city: Mapped[str] = mapped_column(String(80))
    lat: Mapped[float | None]
    lng: Mapped[float | None]
    diet: Mapped[str] = mapped_column(String(16))
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    budget: Mapped[int | None]

    user: Mapped[User] = relationship(back_populates="profile")
