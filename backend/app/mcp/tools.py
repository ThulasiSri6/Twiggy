"""Map validated arguments to existing services. All handlers use the caller's transaction."""

from collections.abc import Callable
from dataclasses import dataclass

from mcp.types import Tool, ToolAnnotations
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.commerce_schemas import (
    AddItem, CartView, EditItem, OrderView, Page, PlaceInput, Preview, PreviewInput,
    RestaurantView, RestaurantWithDishes, Search,
)
from app.mcp.schemas import CartInput, CartResult, Menu, MenuInput, OrderInput
from app.models import Restaurant, User
from app.schemas import Input
from app.services import cart, catalog, checkout, orders


def search_restaurants(db: Session, owner: User, data: Search) -> Page[RestaurantWithDishes]:
    """Find restaurants and matching dishes in the profile city. Use min_rating for restaurants.
    Price in INR, spice 0-5 and ETA minutes are inclusive. Page by restaurant. Closed listings
    have no orderable dishes. Carry requested order limits into add_to_cart."""
    page = catalog.search_restaurants(db, owner, data, include_dishes=True)
    return Page[RestaurantWithDishes].model_validate(page, from_attributes=True)


def get_menu(db: Session, owner: User, data: MenuInput) -> Menu:
    """List eligible dishes by original restaurant ID. min_rating filters dishes.
    Check restaurant.is_open before recommending. Closed restaurants have empty menus."""
    info = catalog.restaurant(db, owner, data.restaurant_id)
    if not info.is_open:
        return Menu(restaurant=info, items=[], total=0, offset=data.offset, limit=data.limit)
    page = catalog.search_dishes(db, owner, data, data.restaurant_id)
    return Menu(restaurant=info, **page.model_dump())


def _cart_result(db: Session, view: CartView) -> CartResult:
    # A profile change can leave the existing restaurant outside the new city.
    row = db.get(Restaurant, view.restaurant_id) if view.restaurant_id else None
    info = RestaurantView.model_validate(row, from_attributes=True) if row else None
    return CartResult(**view.model_dump(), restaurant=info)


def add_to_cart(db: Session, owner: User, data: CartInput) -> CartResult:
    """Add or increment by quantity (default one). Use action set with an exact quantity,
    remove with only dish_id, or replace with old dish_id and replace_with (new ID, preserves
    quantity unless supplied). Diet, allergens, budget in INR and max_eta in minutes tighten
    the basket. Successful edits invalidate previews."""
    if data.action == "add":
        item = AddItem(**data.model_dump(exclude={"action", "replace_with"}, exclude_none=True))
        view = cart.add_item(db, owner, item)
    else:
        edit = None if data.action == "remove" else EditItem(**data.model_dump(exclude={"action", "dish_id"}))
        view = cart.edit_item(db, owner, data.dish_id, edit)
    return _cart_result(db, view)


def view_cart(db: Session, owner: User, data: Input) -> CartResult:
    """Read this user's cart, current prices, ETA, restrictions and violations before checkout."""
    return _cart_result(db, cart.view_cart(db, owner))


def preview_order(db: Session, owner: User, data: PreviewInput) -> Preview:
    """Request a quote, optionally tightening cart restrictions. Display it and obtain explicit user approval
    before placement. Above INR 2000, obtain additional explicit acknowledgement, then call
    again with the same confirmation_id and acknowledge_high_value=true. Never infer consent."""
    return checkout.preview(db, owner, data)


def place_order(db: Session, owner: User, data: PlaceInput) -> OrderView:
    """Place a simulated order only after explicit approval of the displayed preview.
    Pass its original unexpired confirmation_id exactly once. Never invent an ID."""
    return checkout.place(db, owner, data)


def track_order(db: Session, owner: User, data: OrderInput) -> OrderView:
    """Check a purchased order by ID. Advances the simulated status according to elapsed time."""
    return orders.track(db, owner, data.order_id)


def cancel_order(db: Session, owner: User, data: OrderInput) -> OrderView:
    """Cancel this user's order only on request and only during PLACED or ACCEPTED."""
    return orders.cancel(db, owner, data.order_id)


@dataclass(frozen=True)
class Operation:
    handler: Callable
    arguments: type[Input]
    result: type[BaseModel]
    read_only: bool = False
    destructive: bool = False
    idempotent: bool = False

    def schema(self) -> Tool:
        return Tool(
            name=self.handler.__name__,
            description=" ".join(self.handler.__doc__.split()),
            input_schema=self.arguments.model_json_schema(),
            output_schema=self.result.model_json_schema(mode="serialization"),
            annotations=ToolAnnotations(
                read_only_hint=self.read_only, destructive_hint=self.destructive,
                idempotent_hint=self.read_only or self.idempotent, open_world_hint=False,
            ),
        )


OPERATIONS = {op.handler.__name__: op for op in (
    Operation(search_restaurants, Search, Page[RestaurantWithDishes], read_only=True),
    Operation(get_menu, MenuInput, Menu, read_only=True),
    Operation(add_to_cart, CartInput, CartResult, destructive=True),
    Operation(view_cart, Input, CartResult, read_only=True),
    Operation(preview_order, PreviewInput, Preview),
    Operation(place_order, PlaceInput, OrderView, destructive=True, idempotent=True),
    Operation(track_order, OrderInput, OrderView),
    Operation(cancel_order, OrderInput, OrderView, destructive=True, idempotent=True),
)}
