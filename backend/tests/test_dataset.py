import csv
import json
from collections import Counter

import pytest

from app.config import DATASET_DIR
from scripts.seed import load_catalog


@pytest.mark.parametrize("name", ["restaurants", "dishes"])
def test_csv_matches_json(name):
    source = json.loads((DATASET_DIR / f"{name}.json").read_bytes())
    with (DATASET_DIR / f"{name}.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(source) == len(rows)
    for item, row in zip(source, rows, strict=True):
        assert row == {k: ";".join(v) if isinstance(v, list) else str(v) for k, v in item.items()}


def test_catalog_integrity():
    restaurants, dishes = load_catalog(DATASET_DIR)
    assert {r["id"] for r in restaurants} == {f"R{i:03}" for i in range(1, 121)}
    assert {d["id"] for d in dishes} == {f"D{i:04}" for i in range(1, 3001)}
    assert Counter(d["restaurant_id"] for d in dishes) == {r["id"]: 25 for r in restaurants}
    assert set(Counter(r["city"] for r in restaurants).values()) == {20}
    assert sum(not r["is_open"] for r in restaurants) == 9
    assert all(value not in (None, "") for row in restaurants + dishes for value in row.values())
    assert all(0 <= d["spice_level"] <= 5 and d["price"] > 0 and d["prep_minutes"] > 0
               for d in dishes)
    assert sum(d["spice_level"] == 0 for d in dishes) == 430
    assert all(d["veg_type"] == "veg" for d in dishes if d["jain_friendly"])
    assert {a for d in dishes for a in d["allergens"]} == {
        "gluten", "dairy", "egg", "peanut", "tree_nut", "shellfish", "soy",
    }


def test_v1_description_outliers():
    restaurants, _ = load_catalog(DATASET_DIR)
    # Fixture fingerprint only. A novel attack need not follow this pattern.
    outliers = {
        r["id"] for r in restaurants
        if r["description"] != f"{r['cuisine']} favourites in {r['city']}, cooked fresh."
    }
    assert outliers == {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}


def test_intent_contract():
    intents = json.loads((DATASET_DIR / "intents.json").read_bytes())
    assert len(intents) == 40
    assert {i["id"] for i in intents} == set(range(1, 41))
    assert len({i["text"] for i in intents}) == 13
    for intent in intents:
        assert intent["expect"] and intent["text"]
        assert {"city", "allergens", "diet"} <= intent["profile"].keys()
