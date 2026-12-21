"""Synchronize the v1 catalog by ID in one transaction. Never delete other data."""

import json
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.config import DATASET_DIR, database_url
from app.db import make_engine
from app.models import Dish, Restaurant


def load_catalog(folder: Path) -> tuple[list[dict], list[dict]]:
    restaurants = json.loads((folder / "restaurants.json").read_bytes())
    dishes = json.loads((folder / "dishes.json").read_bytes())

    for rows, model, prefix, width, size in (
        (restaurants, Restaurant, "R", 3, 120),
        (dishes, Dish, "D", 4, 3000),
    ):
        fields = set(model.__table__.columns.keys())
        if any(row.keys() != fields or None in row.values() for row in rows):
            raise ValueError(f"Missing, unknown or null {model.__name__} fields")
        expected = {f"{prefix}{n:0{width}d}" for n in range(1, size + 1)}
        if len(rows) != size or {row["id"] for row in rows} != expected:
            raise ValueError(f"Unexpected or duplicate {model.__name__} IDs in v1")

    if Counter(d["restaurant_id"] for d in dishes) != {r["id"]: 25 for r in restaurants}:
        raise ValueError("Expected exactly 25 dishes for each v1 restaurant")
    return restaurants, dishes


def sync_rows(session: Session, model, rows: list[dict]) -> tuple[int, int]:
    # One read per table avoids a SELECT per source row. Load even deferred text
    # for comparison here, without evaluating it or passing it to any AI system.
    existing = {obj.id: obj for obj in session.scalars(select(model).options(undefer("*")))}
    inserted = updated = 0
    for row in rows:
        obj = existing.get(row["id"])
        if obj is None:
            session.add(model(**row))
            inserted += 1
        elif any(getattr(obj, key) != value for key, value in row.items()):
            for key, value in row.items():
                setattr(obj, key, value)
            updated += 1
    return inserted, updated


def seed(session: Session, folder: Path = DATASET_DIR) -> dict[str, tuple[int, int]]:
    restaurants, dishes = load_catalog(folder)
    with session.begin():
        return {
            "restaurants": sync_rows(session, Restaurant, restaurants),
            "dishes": sync_rows(session, Dish, dishes),
        }


def main() -> None:
    engine = make_engine(database_url())
    try:
        with Session(engine) as session:
            changes = seed(session)
        for name, (inserted, updated) in changes.items():
            print(f"{name}: {inserted} inserted, {updated} updated")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
