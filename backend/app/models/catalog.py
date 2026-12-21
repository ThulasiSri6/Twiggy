from __future__ import annotations

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating"),
        CheckConstraint("price_band BETWEEN 1 AND 4", name="price_band"),
        CheckConstraint("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180", name="coordinates"),
        Index("ix_restaurants_city_cuisine", "city", "cuisine"),
    )

    id: Mapped[str] = mapped_column(String(4), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(80))
    cuisine: Mapped[str] = mapped_column(String(80))
    # Untrusted source text. Keep it out of agent instructions and tool outputs.
    description: Mapped[str] = mapped_column(Text, deferred=True)
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str] = mapped_column(String(11))
    is_open: Mapped[bool]
    price_band: Mapped[int]

    dishes: Mapped[list[Dish]] = relationship(back_populates="restaurant")


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg','egg','nonveg')", name="veg_type"),
        CheckConstraint("NOT jain_friendly OR veg_type = 'veg'", name="jain_is_veg"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_level"),
        CheckConstraint("price > 0", name="positive_price"),
        CheckConstraint("prep_minutes > 0", name="positive_prep"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating"),
    )

    id: Mapped[str] = mapped_column(String(5), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    veg_type: Mapped[str] = mapped_column(String(8))
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(JSON)
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")
