"""Transport-independent inputs and explicit output fields for commerce."""

from datetime import datetime
from typing import Annotated, Generic, Literal, Self, TypeVar

from pydantic import BaseModel, Field, model_validator

from app.schemas import AllergenInput, Diet, Input

Quantity = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
DishID = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
ConfirmationID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{43}$")]


class Search(AllergenInput):
    restaurant_name: str | None = None
    dish_name: str | None = None
    cuisine: str | None = None
    city: str | None = None
    diet: Diet | None = None
    max_price: int | None = Field(None, gt=0)
    min_rating: float = Field(0, ge=0, le=5)
    min_spice: int = Field(0, ge=0, le=5)
    max_spice: int = Field(5, ge=0, le=5)
    max_eta: int | None = Field(None, gt=0, le=2_147_483_647)
    is_open: bool = True
    sort: Literal["rating", "price", "eta", "name"] = "rating"
    offset: int = Field(0, ge=0)
    limit: int = Field(25, ge=1, le=100)

    @model_validator(mode="after")
    def spice_range(self) -> Self:
        if self.min_spice > self.max_spice:
            raise ValueError("min_spice cannot exceed max_spice")
        return self


class Restrictions(AllergenInput):
    diet: Diet | None = None
    budget: Quantity | None = None
    max_eta: Quantity | None = None


class AddItem(Restrictions):
    dish_id: DishID
    quantity: Quantity = 1


class EditItem(Restrictions):
    quantity: Quantity | None = None
    replace_with: DishID | None = None

    @model_validator(mode="after")
    def require_operation(self) -> Self:
        if self.quantity is None and self.replace_with is None:
            raise ValueError("Supply quantity or replace_with")
        return self


class PreviewInput(Input):
    confirmation_id: ConfirmationID | None = Field(None, repr=False)
    acknowledge_high_value: bool = Field(False, strict=True)
    restrictions: Restrictions | None = None

    @model_validator(mode="after")
    def require_pair(self) -> Self:
        if (self.confirmation_id is not None) != self.acknowledge_high_value:
            raise ValueError("High-value acknowledgement requires the original confirmation ID")
        if self.acknowledge_high_value and self.restrictions is not None:
            raise ValueError("Set restrictions when requesting a new quote")
        return self


class PlaceInput(Input):
    confirmation_id: ConfirmationID = Field(repr=False)


class Estimate(BaseModel):
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int
    coordinate_source: str


class RestaurantView(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    price_band: int


class RestaurantMatch(RestaurantView):
    matching_dishes: int
    min_price: int
    fastest_delivery: Estimate


class DishView(BaseModel):
    id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    price: int
    rating: float
    delivery: Estimate


class RestaurantWithDishes(RestaurantMatch):
    dishes: list[DishView]


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    offset: int
    limit: int


class Line(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    subtotal: int


class Violation(BaseModel):
    code: str
    message: str
    dish_id: str | None = None
    total: int | None = None
    budget: int | None = None


class CartView(BaseModel):
    version: int
    restaurant_id: str | None
    items: list[Line]
    total: int
    effective_limits: Restrictions
    delivery: Estimate | None
    violations: list[Violation]


class Preview(CartView):
    confirmation_id: str = Field(repr=False)
    expires_at: datetime
    delivery_address: str
    requires_extra_approval: bool
    extra_approved: bool


class OrderView(BaseModel):
    id: int
    restaurant_id: str
    status: str
    created_at: datetime
    status_changed_at: datetime
    delivery_address: str
    delivery: Estimate | None
    items: list[Line]
    total: int
