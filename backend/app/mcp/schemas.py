"""Only the additional shapes needed by the eight MCP tools."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.commerce_schemas import (
    CartView, DishID, DishView, Page, Quantity, RestaurantView, Restrictions, Search,
)
from app.schemas import Input


class MenuInput(Search):
    restaurant_id: str = Field(pattern=r"^R[0-9]{3}$")
    is_open: Literal[True] = True


class Menu(Page[DishView]):
    restaurant: RestaurantView


class CartInput(Restrictions):
    dish_id: DishID
    action: Literal["add", "set", "remove", "replace"] = "add"
    quantity: Quantity | None = None
    replace_with: DishID | None = None

    @model_validator(mode="after")
    def check_action(self) -> Self:
        if (self.action == "replace") != (self.replace_with is not None):
            raise ValueError("Use replace_with only with action replace")
        if self.action == "set" and self.quantity is None:
            raise ValueError("Set requires quantity")
        if self.action == "remove" and (
            self.quantity is not None or self.allergens or self.diet or self.budget or self.max_eta
        ):
            raise ValueError("Remove takes only action and dish_id")
        return self


class CartResult(CartView):
    restaurant: RestaurantView | None


class OrderInput(Input):
    order_id: Quantity
