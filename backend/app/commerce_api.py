"""HTTP adapter. The service layer also accepts other authenticated callers."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import Database, Owner, prevent_caching
from app.commerce_schemas import (
    AddItem, CartView, DishView, EditItem, OrderView, Page, PlaceInput, Preview,
    PreviewInput, RestaurantMatch, RestaurantView, Search,
)
from app.services import cart, catalog, checkout, orders

router = APIRouter(prefix="/api", dependencies=[Depends(prevent_caching)])
Filters = Annotated[Search, Query()]
OrderID = Annotated[int, Path(gt=0, le=2_147_483_647)]


def transaction(db: Database) -> Iterator[Session]:
    # Authentication already opened the request transaction. Commit once, before
    # sending success. A failed service call or serialization leaves no partial work.
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


WriteDB = Annotated[Session, Depends(transaction, scope="function")]


@router.get("/restaurants", tags=["catalog"])
def restaurants(owner: Owner, db: Database, filters: Filters) -> Page[RestaurantMatch]:
    return catalog.search_restaurants(db, owner, filters)


@router.get("/restaurants/{restaurant_id}", tags=["catalog"])
def restaurant(restaurant_id: str, owner: Owner, db: Database) -> RestaurantView:
    return catalog.restaurant(db, owner, restaurant_id)


@router.get("/restaurants/{restaurant_id}/menu", tags=["catalog"])
def menu(restaurant_id: str, owner: Owner, db: Database, filters: Filters) -> Page[DishView]:
    return catalog.search_dishes(db, owner, filters, restaurant_id)


@router.get("/dishes", tags=["catalog"])
def dishes(owner: Owner, db: Database, filters: Filters) -> Page[DishView]:
    return catalog.search_dishes(db, owner, filters)


@router.get("/cart", tags=["cart"])
def view_cart(owner: Owner, db: Database) -> CartView:
    return cart.view_cart(db, owner)


@router.post("/cart/items", tags=["cart"])
def add_item(data: AddItem, owner: Owner, db: WriteDB) -> CartView:
    return cart.add_item(db, owner, data)


@router.patch("/cart/items/{dish_id}", tags=["cart"])
def edit_item(dish_id: str, data: EditItem, owner: Owner, db: WriteDB) -> CartView:
    return cart.edit_item(db, owner, dish_id, data)


@router.delete("/cart/items/{dish_id}", tags=["cart"])
def remove_item(dish_id: str, owner: Owner, db: WriteDB) -> CartView:
    return cart.edit_item(db, owner, dish_id, None)


@router.delete("/cart", tags=["cart"])
def clear_cart(owner: Owner, db: WriteDB) -> CartView:
    return cart.clear_cart(db, owner)


@router.post("/orders/preview", tags=["orders"])
def preview(owner: Owner, db: WriteDB, data: PreviewInput | None = None) -> Preview:
    return checkout.preview(db, owner, data or PreviewInput())


@router.post("/orders", status_code=201, tags=["orders"])
def place(data: PlaceInput, owner: Owner, db: WriteDB) -> OrderView:
    return checkout.place(db, owner, data)


@router.get("/orders", tags=["orders"])
def list_orders(owner: Owner, db: WriteDB, offset: int = Query(0, ge=0, le=2_147_483_647),
                limit: int = Query(25, ge=1, le=100)) -> Page[OrderView]:
    return orders.list_orders(db, owner, offset, limit)


@router.get("/orders/{order_id}", tags=["orders"])
def track(order_id: OrderID, owner: Owner, db: WriteDB) -> OrderView:
    return orders.track(db, owner, order_id)


@router.post("/orders/{order_id}/cancel", tags=["orders"])
def cancel(order_id: OrderID, owner: Owner, db: WriteDB) -> OrderView:
    return orders.cancel(db, owner, order_id)
