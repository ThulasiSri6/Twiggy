"""Deterministic simulation. Distances are rounded only for display."""

from math import asin, ceil, cos, radians, sin, sqrt

from app import config
from app.commerce_schemas import Estimate
from app.models import Restaurant, UserProfile
from app.schemas import CITY_CENTRES, DeliveryCoordinates


def destination(profile: UserProfile) -> DeliveryCoordinates:
    if profile.lat is not None:
        return DeliveryCoordinates(lat=profile.lat, lng=profile.lng, source="provided")
    lat, lng = CITY_CENTRES[profile.city]
    return DeliveryCoordinates(lat=lat, lng=lng, source="city_centre")


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    a = sin(radians(lat2 - lat1) / 2) ** 2
    a += cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(min(1.0, a)))


def estimate(restaurant: Restaurant, destination: DeliveryCoordinates, prep: int) -> Estimate:
    km = haversine_km(restaurant.lat, restaurant.lng, destination.lat, destination.lng)
    travel = ceil(km * 60 / config.DELIVERY_SPEED_KMPH)
    return Estimate(distance_km=round(km, 2), prep_minutes=prep, travel_minutes=travel,
                    eta_minutes=prep + travel, coordinate_source=destination.source)
