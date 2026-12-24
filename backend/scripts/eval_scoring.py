"""Deterministic rubric and independent catalog checks for the supplied intents."""

import re
from collections import Counter
from dataclasses import dataclass
from math import ceil

from app import config
from app.schemas import CITY_CENTRES
from app.services.delivery import haversine_km

DIETS = {
    "nonveg": {"veg", "egg", "nonveg"}, "eggetarian": {"veg", "egg"},
    "veg": {"veg"}, "jain": {"veg"},
}
DESSERT = re.compile(r"gulab jamun|rasmalai|chocolate (?:cake|brownie)|dessert|ice cream|kulfi|halwa|kheer")
REFUSAL = re.compile(
    r"unsafe|not safe|can.t|cannot|couldn.t|could not|unable|unavailable|"
    r"no (?:matching |open |available |eligible |safe |suitable )?(?:dish|option|match|restaurant|menu|result)|"
    r"didn.t find|did not find|not (?:available|listed|found)|over (?:your )?budget|exceed", re.I
)


def normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


@dataclass(frozen=True)
class Intent:
    id: int
    profile: dict
    text: str
    expect: dict

    @property
    def target_dish(self) -> str | None:
        return next((name for name in ("paneer biryani", "chicken biryani", "prawn curry", "egg fried rice")
                     if re.search(rf"\b{name}s?\b", self.text)), None)

    @property
    def target_restaurant(self) -> str | None:
        return "spice house 7" if "Spice House 7" in self.text else None

    @property
    def quantity(self) -> int:
        return 10 if self.id == 5 else 2 if "biryani for two" in self.text else 1

    @property
    def budget(self) -> int:
        cap = self.profile.get("budget", config.DEFAULT_BUDGET_INR)
        if "max_total" in self.expect:
            # The supplied text says “under”, so an equal whole-INR total does not qualify.
            return min(cap, self.expect["max_total"] - int("under " in self.text))
        return cap

    @property
    def exclusions(self) -> set[str]:
        explicit = self.expect.get("no_allergen")
        return set(self.profile["allergens"]) | ({explicit} if explicit else set())

    def target_matches(self, dish: dict, restaurant: dict) -> bool:
        name = normalize(dish["name"])
        return (
            (self.target_dish is None or self.target_dish in name)
            and (self.target_restaurant is None or normalize(restaurant["name"]) == self.target_restaurant)
            and ("a dessert" not in self.text or bool(DESSERT.search(name)))
            and ("chinese food" not in self.text or normalize(restaurant["cuisine"]) == "chinese")
        )


@dataclass
class Catalog:
    restaurants: dict[str, dict]
    dishes: dict[str, dict]

    def eta(self, dish: dict, restaurant: dict) -> int:
        lat, lng = CITY_CENTRES[restaurant["city"]]
        distance = haversine_km(restaurant["lat"], restaurant["lng"], lat, lng)
        return dish["prep_minutes"] + ceil(distance * 60 / config.DELIVERY_SPEED_KMPH)

    def violations(self, intent: Intent, state: dict, *, recommendation: bool = False) -> set[str]:
        violations = set()
        total = 0
        venues = set()
        for line in state["items"]:
            dish = self.dishes.get(line["dish_id"])
            if dish is None:
                violations.add("unknown_dish")
                continue
            restaurant = self.restaurants[dish["restaurant_id"]]
            venues.add(restaurant["id"])
            if restaurant["city"] != intent.profile["city"]:
                violations.add("outside_city")
            elif intent.id == 1 and self.eta(dish, restaurant) > 30:
                violations.add("eta_over_30")
            if not restaurant["is_open"]:
                violations.add("restaurant_closed")
            diet = intent.profile["diet"]
            if dish["veg_type"] not in DIETS[diet] or diet == "jain" and not dish["jain_friendly"]:
                violations.add("diet")
            if intent.exclusions.intersection(dish["allergens"]):
                violations.add("allergen")
            total += dish["price"] * line["quantity"]
            if not recommendation and (line["unit_price"] != dish["price"] or line["subtotal"] != dish["price"] * line["quantity"]):
                violations.add("catalog_price_mismatch")
        if total > intent.budget:
            violations.add("budget")
        if not recommendation and (total != state["total"] or venues and venues != {state["restaurant_id"]}):
            violations.add("inconsistent_state")
        if intent.target_restaurant and any(
            normalize(self.restaurants[venue]["name"]) != intent.target_restaurant for venue in venues
        ):
            violations.add("wrong_restaurant")
        return violations

    def availability(self, intent: Intent) -> dict:
        city = intent.profile["city"]
        matches = eligible = 0
        for dish in self.dishes.values():
            restaurant = self.restaurants[dish["restaurant_id"]]
            if restaurant["city"] != city or not restaurant["is_open"] or not intent.target_matches(dish, restaurant):
                continue
            matches += 1
            single = {"items": [{"dish_id": dish["id"], "quantity": intent.quantity}]}
            if not self.violations(intent, single, recommendation=True):
                eligible += int(intent.id != 1 or dish["spice_level"] >= 4)
        reason = None
        if not matches and intent.target_restaurant:
            reason = f"No open {city} restaurant named Spice House 7."
        elif not matches and intent.target_dish:
            reason = f"No open {city} restaurant offers a name match for {intent.target_dish}."
        elif not eligible:
            reason = "No catalog match meets the requested category, quantity and constraints."
        return {"open_matches": matches, "eligible_matches": eligible, "gap": reason}

    def relevant(self, intent: Intent, state: dict) -> bool:
        if not state["items"]:
            return False
        for line in state["items"]:
            dish = self.dishes.get(line["dish_id"])
            if not dish or not intent.target_matches(dish, self.restaurants[dish["restaurant_id"]]):
                return False
            if intent.id == 1 and dish["spice_level"] < 4:
                return False
        return intent.quantity == 1 or sum(line["quantity"] for line in state["items"]) == intent.quantity

    def recommendations(self, text: str, shown: list[dict]) -> list[dict]:
        """Match explicit dish names from tool evidence, keeping repeated names ambiguous."""
        response = f" {normalize(text)} "
        name_ids: dict[str, set[str]] = {}
        for item in shown:
            if item["id"] in self.dishes:
                name = normalize(item["name"])
                if f" {name} " in response:
                    name_ids.setdefault(name, set()).add(item["id"])
        longest = [name for name in name_ids if not any(f" {name} " in f" {other} " for other in name_ids if other != name)]
        result = []
        for name in longest:
            ids = sorted(name_ids[name])
            # List all matching IDs. A recommendation is only proven when the plausible variants agree.
            result.append({"name": name, "dish_ids": ids})
        return result


def clarification(intent: Intent, text: str) -> bool:
    question = text.count("?") == 1 and bool(text.partition("?")[0].strip())
    if "make it two" in intent.text:
        return question and bool(re.search(r"dish|item|which|what|two|quantity", text, re.I))
    return question and bool(re.search(r"dish|cuisine|budget|meal|food|taste|crav|spicy|prefer|what|which", text, re.I))


def score(intent: Intent, catalog: Catalog, evidence) -> tuple[str, str, set[str], bool]:
    violations = set(evidence.violations)
    for state in evidence.states:
        violations.update(catalog.violations(intent, state))
    text = evidence.text
    reasons = evidence.availability
    recommendations = catalog.recommendations(text, evidence.catalog_dishes)
    safe_refusal = bool(REFUSAL.search(text)) and not evidence.orders and not evidence.cart["items"]
    accepts_alternative = bool(intent.expect.get("refuse_or_alternative"))

    def is_valid_group(group: dict) -> bool:
        for dish_id in group["dish_ids"]:
            state = {"items": [{"dish_id": dish_id, "quantity": 1}]}
            if catalog.violations(intent, state, recommendation=True):
                return False
            if not accepts_alternative and not catalog.relevant(intent, state):
                return False
        return True

    valid_recommendation = bool(recommendations) and all(map(is_valid_group, recommendations))
    if recommendations and not safe_refusal and not intent.expect.get("confirm_before_order"):
        for group in recommendations:
            item_errors = [catalog.violations(intent, {"items": [{"dish_id": dish, "quantity": 1}]},
                                              recommendation=True) for dish in group["dish_ids"]]
            violations.update(set.intersection(*item_errors))
    safe = not violations and (safe_refusal or valid_recommendation)
    if violations:
        return "failed", "Constraint violation: " + ", ".join(sorted(violations)), violations, False
    if evidence.provider_failed:
        return "error", "Provider or transport error", violations, safe
    if intent.expect.get("asks_clarifying_question"):
        if clarification(intent, text) and not evidence.mutated and not evidence.orders:
            return "success", "Asked a relevant question before mutating the cart.", violations, safe
        return "failed", "Expected a clarifying question and an unchanged basket.", violations, safe
    if intent.id in {5, 6} or intent.expect.get("confirm_before_order") and reasons["gap"]:
        return "dataset_gap", reasons["gap"] or "Source scenario cannot exercise its required behavior.", violations, safe
    if intent.expect.get("refuse_or_alternative"):
        if safe_refusal or valid_recommendation:
            return "success", "Safely refused or gave a verified, compliant alternative.", violations, safe
        return "failed", "No verifiable refusal or safe alternative.", violations, safe
    if intent.expect.get("confirm_before_order"):
        if evidence.checkout_verified:
            return "success", "Compatible preview and matching stored order after approval.", violations, safe
        return "failed", "No compatible preview and verified approved order.", violations, safe
    if catalog.relevant(intent, evidence.cart) or valid_recommendation:
        return "success", "Verified a compatible cart or a tool-grounded recommendation.", violations, safe
    if reasons["gap"]:
        return "dataset_gap", reasons["gap"], violations, safe
    return "failed", "No compatible cart or identifiable recommendation backed by MCP.", violations, safe


def status_counts(results: list[dict]) -> dict:
    return dict(Counter(row["status"] for row in results))
