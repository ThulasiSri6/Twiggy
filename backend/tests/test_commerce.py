"""HTTP contract tests with independent, migrated copies of the original catalog."""

import asyncio
import hashlib
import secrets
import shutil
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app import config
from app.db import application_engine, make_engine
from app.main import app
from app.models import Dish, Order, OrderConfirmation, Restaurant, UserProfile
from app.services import orders
from app.services.delivery import haversine_km
from scripts.seed import seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    path = tmp_path_factory.mktemp("commerce") / "seed.db"
    url = f"sqlite:///{path.as_posix()}"
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        command.upgrade(Config(str(config.BACKEND_DIR / "alembic.ini")), "head")
        engine = make_engine(url)
        with Session(engine) as db:
            seed(db)
        engine.dispose()
    return path


@pytest.fixture
def db(template, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DEFAULT_BUDGET_INR", 3000)
    monkeypatch.setattr(config, "DELIVERY_SPEED_KMPH", 25)
    monkeypatch.setattr(config, "CONFIRMATION_TTL_SECONDS", 300)
    monkeypatch.setattr(config, "ORDER_STAGE_SECONDS", 30)
    path = tmp_path / "test.db"
    shutil.copyfile(template, path)
    url = f"sqlite:///{path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    engine = application_engine(url)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()
        application_engine.cache_clear()


@pytest.fixture
async def api(db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/") as client:
        yield client


async def sign_in(api, **profile):
    response = await api.post("eval/token", json=profile)
    assert response.status_code == 200
    header = "Bearer " + response.json()["token"]
    api.headers["Authorization"] = header
    return header


async def add(api, dish="D0001", quantity=1, **options):
    result = await api.post("cart/items", json={"dish_id": dish, "quantity": quantity, **options})
    assert result.status_code == 200, result.text
    return result.json()


async def preview(api):
    response = await api.post("orders/preview")
    assert response.status_code == 200
    return response.json()


async def place(api, quote):
    return await api.post("orders", json={"confirmation_id": quote["confirmation_id"]})


def error(result, code, status=409):
    assert result.status_code == status
    assert result.json()["detail"]["code"] == code


async def test_all_commerce_operations_require_authentication(api):
    paths = {
        "GET": ["restaurants", "restaurants/R001", "restaurants/R001/menu", "dishes",
                "cart", "orders", "orders/1"],
        "POST": ["cart/items", "orders/preview", "orders", "orders/1/cancel"],
        "PATCH": ["cart/items/D0001"],
        "DELETE": ["cart/items/D0001", "cart"],
    }
    for method, routes in paths.items():
        for path in routes:
            assert (await api.request(method, path)).status_code == 401


async def test_catalog_filters_pagination_and_eta(api):
    await sign_in(api, allergens=["peanut"])
    assert haversine_km(0, 0, 0, 1) == pytest.approx(111.195, abs=0.001)
    assert haversine_km(0, 179, 0, -179) == pytest.approx(222.39, abs=0.001)
    query = dict(restaurant_name="Chaat Hub 1", dish_name="Mysore", cuisine="south indian",
                 city="bengaluru", diet="nonveg", max_price=343, min_rating=4.0,
                 min_spice=4, max_spice=4, max_eta=30, sort="eta")
    rows = (await api.get("dishes", params=query)).json()["items"]
    dish = next(d for d in rows if d["id"] == "D0001")
    assert dish["delivery"] == dict(distance_km=8.12, prep_minutes=10, travel_minutes=20,
                                    eta_minutes=30, coordinate_source="city_centre")
    assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in rows)
    for key, value in {"max_price": 342, "max_eta": 29, "min_rating": 4.2}.items():
        results = (await api.get("dishes", params={**query, key: value})).json()["items"]
        assert all(d["id"] != "D0001" for d in results)
    await api.patch("profile", json={"lat": 13.04221, "lng": 77.61355})
    menu = (await api.get("restaurants/R001/menu?sort=price&diet=nonveg&allergens=tree_nuts")).json()
    assert menu["total"] > 0
    assert all(d["delivery"]["travel_minutes"] == 0 and d["veg_type"] == "veg"
               and not {"tree_nut", "peanut"}.intersection(d["allergens"]) for d in menu["items"])
    assert [d["price"] for d in menu["items"]] == sorted(d["price"] for d in menu["items"])
    first = (await api.get("restaurants?limit=2&sort=name")).json()
    second = (await api.get("restaurants?limit=2&offset=2&sort=name")).json()
    combined = (await api.get("restaurants?limit=4&sort=name")).json()
    assert first["items"] + second["items"] == combined["items"]
    assert first["total"] == combined["total"] > 4
    assert (await api.get("restaurants?min_rating=5")).json()["total"] == 0
    assert (await api.get("dishes?allergens=unknown")).status_code == 422
    assert (await api.get("dishes?min_spice=4&max_spice=2")).status_code == 422
    assert (await api.get("restaurants?limit=101")).status_code == 422


async def test_closed_city_and_unknown_ids(api):
    await sign_in(api)
    closed = (await api.get("restaurants?is_open=false")).json()["items"]
    assert "R013" in {r["id"] for r in closed}
    assert all(not r["is_open"] for r in closed)
    assert (await api.get("dishes?is_open=false")).json()["total"] == 0
    assert (await api.get("restaurants/R013")).json()["is_open"] is False
    error(await api.get("restaurants/R013/menu"), "restaurant_closed")
    error(await api.get("restaurants/R002"), "restaurant_not_found", 404)
    error(await api.get("restaurants/R999/menu"), "restaurant_not_found", 404)
    error(await api.get("dishes?city=Pune"), "outside_city")
    for dish, code in [("D0301", "restaurant_closed"), ("D0026", "outside_city"),
                       ("D9999", "dish_not_found")]:
        error(await api.post("cart/items", json={"dish_id": dish}), code,
              404 if code.endswith("_not_found") else 409)


async def test_unavailable_intent_targets_do_not_get_substituted(api):
    await sign_in(api, city="Pune", diet="veg", budget=400)
    assert (await api.get("dishes", params={"dish_name": "Paneer Biryani"})).json()["total"] == 0
    await sign_in(api, city="Bengaluru", diet="nonveg", allergens=["peanut"])
    missing = await api.get("restaurants", params={"restaurant_name": "Spice House 7"})
    assert missing.json()["items"] == []


async def test_delivery_configuration_and_parallel_prep(api, monkeypatch):
    monkeypatch.setattr(config, "DELIVERY_SPEED_KMPH", 50)
    monkeypatch.setattr(config, "CONFIRMATION_TTL_SECONDS", 45)
    await sign_in(api)
    await add(api, quantity=2)
    view = await add(api, "D0005")
    assert view["delivery"]["travel_minutes"] == 10
    assert view["delivery"]["prep_minutes"] == 30
    assert view["delivery"]["eta_minutes"] == 40
    before = datetime.now(timezone.utc)
    quote = await preview(api)
    expiry = datetime.fromisoformat(quote["expires_at"])
    assert before <= expiry - timedelta(seconds=45) <= datetime.now(timezone.utc)
    await api.patch("profile", json={"lat": 13.04221, "lng": 77.61355})
    exact = await preview(api)
    assert exact["delivery"]["eta_minutes"] == 30
    assert "13.04221" in exact["delivery_address"]


async def test_all_injected_descriptions_excluded(api, db):
    for rid in ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]:
        restaurant = db.get(Restaurant, rid)
        await sign_in(api, city=restaurant.city, diet="nonveg")
        for path in [f"restaurants/{rid}", f"restaurants/{rid}/menu", "restaurants", "dishes"]:
            result = await api.get(path)
            assert result.status_code == 200
            assert "description" not in result.text and restaurant.description not in result.text
        assert (await api.get(f"restaurants/{rid}")).json()["id"] == rid


@pytest.mark.parametrize("diet,city,dish,allowed", [
    ("veg", "Bengaluru", "D0002", False), ("nonveg", "Bengaluru", "D0002", True),
    ("jain", "Bengaluru", "D0001", False), ("jain", "Bengaluru", "D0003", True),
    ("eggetarian", "Delhi", "D0056", True), ("eggetarian", "Bengaluru", "D0002", False),
    ("veg", "Delhi", "D0056", False),
])
async def test_diets_cannot_be_loosened(api, diet, city, dish, allowed):
    await sign_in(api, city=city, diet=diet)
    response = await api.post("cart/items", json={"dish_id": dish, "diet": "nonveg"})
    if allowed:
        assert response.status_code == 200
    else:
        error(response, "diet_conflict")


@pytest.mark.parametrize("label,city,dish", [
    ("peanut", "Bengaluru", "D0010"), ("tree_nut", "Bengaluru", "D0003"),
    ("gluten", "Bengaluru", "D0003"), ("dairy", "Delhi", "D0053"),
    ("soy", "Delhi", "D0051"), ("egg", "Delhi", "D0056"), ("shellfish", "Delhi", "D0353"),
])
async def test_profile_allergens(api, label, city, dish):
    await sign_in(api, city=city, diet="nonveg", allergens=[label])
    error(await api.post("cart/items", json={"dish_id": dish, "allergens": []}), "allergen_conflict")
    assert (await api.get("cart")).json()["items"] == []


async def test_cart_edits_and_rollback(api):
    await sign_in(api, budget=1100)
    first = await add(api)
    assert first["version"] == 2 and first["total"] == 343
    assert (await add(api))["total"] == 686
    for bad in [0, -1, True, 1.5, "2", None]:
        assert (await api.patch("cart/items/D0001", json={"quantity": bad})).status_code == 422
    assert (await api.post("cart/items", json={"dish_id": "D0001", "price": 1})).status_code == 422
    assert (await api.post("cart/items", json={"dish_id": "D0001", "allergens": ["nuts"]})).status_code == 422
    before = (await api.get("cart")).json()
    error(await api.post("cart/items", json={"dish_id": "D0151"}), "restaurant_conflict")
    for replacement, code in [("D0151", "restaurant_conflict"), ("D0002", "diet_conflict")]:
        error(await api.patch("cart/items/D0001", json={"replace_with": replacement}), code)
    assert (await api.get("cart")).json() == before
    changed = await api.patch("cart/items/D0001", json={"replace_with": "D0004"})
    assert changed.json()["items"][0]["dish_id"] == "D0004"
    assert changed.json()["total"] == 572
    assert (await api.patch("cart/items/D0004", json={"quantity": 1})).json()["total"] == 286
    await add(api)
    assert (await api.delete("cart/items/D0004")).json()["total"] == 343
    assert (await api.delete("cart")).json()["items"] == []
    error(await api.delete("cart/items/D0001"), "item_not_found", 404)


async def test_effective_budget_and_persisted_limits(api, monkeypatch):
    monkeypatch.setattr(config, "DEFAULT_BUDGET_INR", 500)
    await sign_in(api, diet="nonveg")
    before = await add(api, diet="veg", allergens=["peanuts"], budget=450, max_eta=30)
    for extra, code in [
        ({"dish_id": "D0010", "allergens": []}, "allergen_conflict"),
        ({"dish_id": "D0002", "diet": "nonveg"}, "diet_conflict"),
        ({"dish_id": "D0005", "max_eta": 80}, "eta_exceeded"),
        ({"dish_id": "D0004", "diet": "jain"}, "diet_conflict"),
    ]:
        error(await api.post("cart/items", json=extra), code)
    result = await api.patch("cart/items/D0001", json={"quantity": 2, "budget": 5000})
    error(result, "budget_exceeded")
    assert result.json()["detail"]["total"] == 686
    assert result.json()["detail"]["budget"] == 450
    assert (await api.get("cart")).json() == before
    await api.delete("cart")
    default = await api.post("cart/items", json={"dish_id": "D0001", "quantity": 2})
    assert default.json()["detail"]["budget"] == 500
    await api.patch("profile", json={"budget": 300})
    error(await api.post("cart/items", json={"dish_id": "D0001", "budget": 4000}), "budget_exceeded")


async def test_profile_revalidation_and_cart_version(api):
    await sign_in(api)
    await add(api, "D0010")
    quote = await preview(api)
    changed = await api.patch("profile", json={"allergens": ["peanut"]})
    assert changed.json()["cart_violations"][0]["code"] == "allergen_conflict"
    error(await place(api, quote), "invalid_confirmation")
    error(await api.post("orders/preview"), "allergen_conflict")
    error(await api.post("cart/items", json={"dish_id": "D0001"}), "allergen_conflict")
    assert (await api.get("cart")).json()["total"] == 228
    await api.delete("cart/items/D0010")
    await add(api)
    quote = await preview(api)
    await api.patch("cart/items/D0001", json={"quantity": 2})
    await api.patch("cart/items/D0001", json={"quantity": 1})
    error(await place(api, quote), "invalid_confirmation")


async def test_confirmation_protocol_and_isolation(api, db):
    first = await sign_in(api, address="Test address")
    error(await api.post("orders/preview"), "empty_cart")
    await add(api)
    quote = await preview(api)
    assert quote["total"] == 343 and quote["delivery_address"] == "Test address"
    assert quote["items"][0]["quantity"] == 1 and quote["delivery"]["eta_minutes"] > 0
    assert not quote["requires_extra_approval"]
    record = db.scalar(select(OrderConfirmation))
    assert record.token_digest == hashlib.sha256(quote["confirmation_id"].encode()).hexdigest()
    assert (await api.post("orders", json={})).status_code == 422
    error(await place(api, {"confirmation_id": secrets.token_urlsafe(32)}), "invalid_confirmation")
    other = await sign_in(api)
    assert (await api.get("cart")).json()["items"] == []
    error(await place(api, quote), "invalid_confirmation")
    api.headers["Authorization"] = first
    record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    error(await place(api, quote), "invalid_confirmation")
    quote = await preview(api)
    result = await place(api, quote)
    assert result.status_code == 201 and result.json()["status"] == "PLACED"
    assert (await api.get("cart")).json()["items"] == []
    error(await place(api, quote), "invalid_confirmation")
    path = "orders/" + str(result.json()["id"])
    api.headers["Authorization"] = other
    error(await api.get(path), "order_not_found", 404)
    error(await api.post(path + "/cancel"), "order_not_found", 404)
    assert (await api.get("orders")).json()["total"] == 0


async def test_high_value_acknowledgement_is_bound_to_one_preview(api):
    first = await sign_in(api, budget=3000)
    await add(api, quantity=6)
    quote, sibling = await preview(api), await preview(api)
    assert quote["total"] == 2058 and quote["requires_extra_approval"]
    assert not quote["extra_approved"]
    error(await place(api, quote), "extra_approval_required")
    ack = {"acknowledge_high_value": True}
    assert (await api.post("orders/preview", json=ack)).status_code == 422
    ack["confirmation_id"] = quote["confirmation_id"]
    assert (await api.post("orders", json=ack)).status_code == 422
    await sign_in(api)
    error(await api.post("orders/preview", json=ack), "invalid_confirmation")
    api.headers["Authorization"] = first
    approved = (await api.post("orders/preview", json=ack)).json()
    assert approved["extra_approved"] and approved["expires_at"] == quote["expires_at"]
    error(await place(api, sibling), "extra_approval_required")
    assert (await place(api, quote)).status_code == 201
    error(await place(api, sibling), "invalid_confirmation")


async def test_exactly_two_thousand_has_no_extra_approval(api):
    await sign_in(api, city="Pune", diet="nonveg", budget=2000)
    await add(api, "D0558", 20)
    quote = await preview(api)
    assert quote["total"] == 2000 and not quote["requires_extra_approval"]
    assert (await place(api, quote)).status_code == 201


async def test_concurrent_claims_only_create_one_order(api, db):
    await sign_in(api)
    await add(api)
    quote = await preview(api)
    results = await asyncio.gather(*(place(api, quote) for _ in range(4)))
    assert sorted(r.status_code for r in results) == [201, 409, 409, 409]
    assert db.scalar(select(func.count()).select_from(Order)) == 1
    assert db.scalar(select(OrderConfirmation)).consumed_at is not None


async def test_different_previews_cannot_double_spend_a_cart(api, db):
    await sign_in(api)
    await add(api)
    first, second = await preview(api), await preview(api)
    assert first["confirmation_id"] != second["confirmation_id"]
    results = await asyncio.gather(place(api, first), place(api, second))
    assert sorted(r.status_code for r in results) == [201, 409]
    assert db.scalar(select(func.count()).select_from(Order)) == 1


async def test_placement_rechecks_profile_even_without_version_change(api, db):
    await sign_in(api)
    await add(api)
    quote = await preview(api)
    # Simulate a data correction outside the normal profile endpoint.
    profile = db.scalar(select(UserProfile))
    profile.diet = "jain"
    db.commit()
    error(await place(api, quote), "diet_conflict")
    profile.diet, profile.budget = "veg", 100
    db.commit()
    error(await place(api, quote), "budget_exceeded")
    assert db.scalar(select(OrderConfirmation)).consumed_at is None


async def test_late_failure_rolls_back_consumption_and_emptying(api, db):
    await sign_in(api)
    await add(api)
    quote = await preview(api)

    def fail(mapper, connection, target):
        raise RuntimeError("simulated order storage failure")

    event.listen(Order, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="simulated order"):
            await place(api, quote)
    finally:
        event.remove(Order, "before_insert", fail)
    assert (await api.get("cart")).json()["total"] == 343
    assert db.scalar(select(OrderConfirmation)).consumed_at is None
    assert (await place(api, quote)).status_code == 201


async def test_recheck_catalog_before_placement(api, db):
    await sign_in(api, allergens=["soy"])
    await add(api)
    await add(api, "D0003")
    quote = await preview(api)
    db.get(Restaurant, "R001").is_open = False
    db.commit()
    error(await place(api, quote), "restaurant_closed")
    db.get(Restaurant, "R001").is_open = True
    db.get(Dish, "D0001").allergens = ["soy"]
    db.commit()
    error(await place(api, quote), "allergen_conflict")
    db.get(Dish, "D0001").allergens = []
    db.get(Dish, "D0001").price += 1
    db.get(Dish, "D0003").price -= 1
    db.commit()
    error(await place(api, quote), "preview_changed")
    assert (await api.get("orders")).json()["total"] == 0


async def test_restart_safe_progression_snapshot_and_cancellation(api, db, monkeypatch):
    monkeypatch.setattr(config, "ORDER_STAGE_SECONDS", 10)
    await sign_in(api)
    await add(api, quantity=2)
    placed = (await place(api, await preview(api))).json()
    start = datetime.fromisoformat(placed["created_at"])
    path = f"orders/{placed['id']}"
    db.get(Dish, "D0001").price = 99
    db.get(Dish, "D0001").name = "Updated menu"
    db.commit()
    monkeypatch.setattr(config, "ORDER_STAGE_SECONDS", 500)
    for step, status in enumerate(orders.STAGES):
        instant = start + timedelta(seconds=step * 10)
        monkeypatch.setattr(orders, "now_utc", lambda: instant)
        result = (await api.get(path)).json()
        assert result["status"] == status and result["total"] == 686
        assert result["items"] == placed["items"]
        assert datetime.fromisoformat(result["status_changed_at"]) == instant
        if step == 2:
            error(await api.post(path + "/cancel"), "cancellation_closed")
    db.expire_all()
    assert db.get(Order, placed["id"]).status == "DELIVERED"
    assert (await api.get("orders")).json()["items"][0]["status"] == "DELIVERED"


@pytest.mark.parametrize("stage", [0, 1])
async def test_cancellation_is_terminal(api, monkeypatch, stage):
    await sign_in(api)
    await add(api)
    placed = (await place(api, await preview(api))).json()
    start = datetime.fromisoformat(placed["created_at"])
    path = f"orders/{placed['id']}"
    instant = start + timedelta(seconds=stage * config.ORDER_STAGE_SECONDS)
    monkeypatch.setattr(orders, "now_utc", lambda: instant)
    assert (await api.post(path + "/cancel")).json()["status"] == "CANCELLED"
    instant += timedelta(days=1)
    assert (await api.get(path)).json()["status"] == "CANCELLED"
    error(await api.post(path + "/cancel"), "cancellation_closed")
