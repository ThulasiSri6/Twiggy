"""Shared catalog, basket and checkout policy. No HTTP or model-generated decisions."""

from app import config
from app.commerce_schemas import Estimate, Restrictions, Violation
from app.models import Dish, Restaurant, UserProfile


class CommerceError(Exception):
    def __init__(self, code: str, message: str, **details):
        self.issue = Violation(code=code, message=message, **details)
        super().__init__(message)


# Each diet allows a subset of the preceding diet's foods.
DIETS = ("nonveg", "eggetarian", "veg", "jain")


def combine(*limits: Restrictions) -> Restrictions:
    return Restrictions(
        diet=max((r.diet for r in limits if r.diet), key=DIETS.index, default=None),
        allergens=sorted({a for r in limits for a in r.allergens}),
        budget=min((r.budget for r in limits if r.budget is not None), default=None),
        max_eta=min((r.max_eta for r in limits if r.max_eta is not None), default=None),
    )


def effective(profile: UserProfile, requested: Restrictions) -> Restrictions:
    return combine(requested, Restrictions(
        diet=profile.diet, allergens=profile.allergens,
        budget=profile.budget if profile.budget is not None else config.DEFAULT_BUDGET_INR,
    ))


def compatible(dish: Dish, diet: str) -> bool:
    if diet == "jain":
        return dish.veg_type == "veg" and dish.jain_friendly
    if diet == "veg":
        return dish.veg_type == "veg"
    if diet == "eggetarian":
        return dish.veg_type in {"veg", "egg"}
    return diet == "nonveg"


def dish_issue(dish: Dish, limits: Restrictions, eta: Estimate) -> Violation | None:
    if not compatible(dish, limits.diet):
        return Violation(code="diet_conflict", message="Dish violates the dietary preference.",
                         dish_id=dish.id)
    conflicts = sorted(set(dish.allergens).intersection(limits.allergens))
    if conflicts:
        return Violation(code="allergen_conflict", dish_id=dish.id,
                         message="Excluded allergens: " + ", ".join(conflicts))
    if limits.max_eta is not None and eta.eta_minutes > limits.max_eta:
        return Violation(code="eta_exceeded", message="Dish exceeds the delivery time limit.",
                         dish_id=dish.id)
    return None


def restaurant_issue(restaurant: Restaurant, city: str) -> Violation | None:
    if restaurant.city != city:
        return Violation(code="outside_city", message="Restaurant is outside the delivery city.")
    if not restaurant.is_open:
        return Violation(code="restaurant_closed", message="Restaurant is closed.")
    return None
