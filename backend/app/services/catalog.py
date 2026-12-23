"""Filter the city-sized candidate set before ranking and pagination."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.commerce_schemas import (
    DishView, Page, RestaurantMatch, RestaurantView, RestaurantWithDishes, Restrictions, Search,
)
from app.models import Restaurant, User
from app.services.delivery import destination, estimate
from app.services.policy import CommerceError, dish_issue, effective


def restaurant(db: Session, owner: User, restaurant_id: str) -> RestaurantView:
    row = db.scalar(select(Restaurant).where(
        Restaurant.id == restaurant_id, Restaurant.city == owner.profile.city,
    ))
    if row is None:
        raise CommerceError("restaurant_not_found", "Restaurant not found in your city.")
    return RestaurantView.model_validate(row, from_attributes=True)


def _matches(db: Session, owner: User, filters: Search, restaurant_id: str | None = None,
             *, restaurants: bool = False):
    profile = owner.profile
    if filters.city and filters.city.strip().casefold() != profile.city.casefold():
        raise CommerceError("outside_city", "Search is limited to your profile city.")
    if restaurant_id:
        info = restaurant(db, owner, restaurant_id)
        if not info.is_open:
            raise CommerceError("restaurant_closed", "Restaurant is closed.")
    if not restaurants and not filters.is_open:
        return  # Dishes and menus are always orderable results.
    query = select(Restaurant).where(
        Restaurant.city == profile.city, Restaurant.is_open == filters.is_open,
    ).options(selectinload(Restaurant.dishes))
    if restaurant_id:
        query = query.where(Restaurant.id == restaurant_id)
    if filters.restaurant_name:
        query = query.where(Restaurant.name.icontains(filters.restaurant_name, autoescape=True))
    if filters.cuisine:
        query = query.where(Restaurant.cuisine.icontains(filters.cuisine, autoescape=True))
    if restaurants:
        query = query.where(Restaurant.rating >= filters.min_rating)
    limits = effective(profile, Restrictions(
        diet=filters.diet, allergens=filters.allergens, max_eta=filters.max_eta,
    ))
    target = destination(profile)
    for place in db.scalars(query):
        dishes = []
        for dish in place.dishes:
            if filters.dish_name and filters.dish_name.casefold() not in dish.name.casefold():
                continue
            if not restaurants and dish.rating < filters.min_rating:
                continue
            if not filters.min_spice <= dish.spice_level <= filters.max_spice:
                continue
            if dish.price > limits.budget or (filters.max_price and dish.price > filters.max_price):
                continue
            delivery = estimate(place, target, dish.prep_minutes)
            if dish_issue(dish, limits, delivery) is None:
                dishes.append(DishView(
                    id=dish.id, name=dish.name, restaurant_id=place.id,
                    restaurant_name=place.name, cuisine=place.cuisine, veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly, allergens=dish.allergens,
                    spice_level=dish.spice_level, price=dish.price, rating=dish.rating,
                    delivery=delivery,
                ))
        if dishes:
            yield place, dishes


def _sort(rows, filters: Search) -> None:
    def key(row):
        if filters.sort == "price":
            return row.min_price if isinstance(row, RestaurantMatch) else row.price
        if filters.sort == "eta":
            eta = row.fastest_delivery if isinstance(row, RestaurantMatch) else row.delivery
            return eta.eta_minutes
        if filters.sort == "name":
            return row.name.casefold()
        return -row.rating

    rows.sort(key=lambda row: (key(row), row.id))


def _page(rows, filters: Search) -> Page:
    _sort(rows, filters)
    start = filters.offset
    return Page(items=rows[start:start + filters.limit], total=len(rows),
                limit=filters.limit, offset=start)


def search_restaurants(db: Session, owner: User, filters: Search, *,
                       include_dishes: bool = False) -> Page[RestaurantMatch]:
    matches = []
    for place, dishes in _matches(db, owner, filters, restaurants=True):
        fastest = min(dishes, key=lambda d: (d.delivery.eta_minutes, d.id))
        match = RestaurantMatch(
            **RestaurantView.model_validate(place, from_attributes=True).model_dump(),
            matching_dishes=len(dishes), min_price=min(d.price for d in dishes),
            fastest_delivery=fastest.delivery,
        )
        if include_dishes:
            _sort(dishes, filters)
            match = RestaurantWithDishes(**match.model_dump(), dishes=dishes if place.is_open else [])
        matches.append(match)
    return _page(matches, filters)


def search_dishes(db: Session, owner: User, filters: Search,
                  restaurant_id: str | None = None) -> Page[DishView]:
    matches = [dish for _, dishes in _matches(db, owner, filters, restaurant_id) for dish in dishes]
    return _page(matches, filters)
