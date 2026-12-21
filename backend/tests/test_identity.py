"""Exercise the real FastAPI dependencies on freshly migrated SQLite databases."""

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from argon2 import PasswordHasher
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select

from app.config import DATASET_DIR
from app.db import application_engine
from app.main import app
from app.models import AuthSession, Cart, Order, OrderConfirmation, User, UserProfile
from app.services.auth import authenticate
from app.services.ownership import owned_cart, owned_order

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(session):
    # DATABASE_URL points to this test's private migrated database.
    engine = application_engine(str(session.bind.url))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
            yield api
    finally:
        engine.dispose()
        application_engine.cache_clear()


@pytest.fixture
def credentials():
    return {"email": "  Riya+Food@Example.com ", "password": secrets.token_urlsafe(18)}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def evaluate(client, **profile):
    response = await client.post("/api/eval/token", json=profile)
    assert response.status_code == 200
    assert set(response.json()) == {"token"}
    assert response.headers["cache-control"] == "no-store"
    return response.json()["token"]


async def test_signup_login_and_storage(client, session, credentials, caplog):
    signup = await client.post("/api/auth/signup", json={
        **credentials, "profile": {"city": " Delhi ", "diet": "jain", "budget": 350},
    })
    assert signup.status_code == 201
    assert set(signup.json()) == {"token"}
    token = signup.json()["token"]
    user = session.scalar(select(User))
    assert user.email == "riya+food@example.com"
    assert user.password_hash.startswith("$argon2id$")
    assert PasswordHasher().verify(user.password_hash, credentials["password"])
    assert user.cart.items == []
    assert user.profile.city == "Delhi" and user.profile.diet == "jain"
    row = session.scalar(select(AuthSession))
    assert row.token_digest == hashlib.sha256(token.encode()).hexdigest()
    assert row.token_digest != token and row.user_id == user.id

    login = await client.post("/api/auth/login", json={**credentials, "email": user.email})
    assert login.status_code == 200
    assert set(login.json()) == {"token"}
    assert token != login.json()["token"]
    for raw in (token, login.json()["token"]):
        me = await client.get("/api/auth/me", headers=bearer(raw))
        assert me.json() == {"id": user.id, "email": user.email}
        assert raw not in caplog.text
    for secret in (credentials["password"], user.password_hash):
        assert secret not in caplog.text + signup.text + login.text + me.text


async def test_duplicate_normalized_email(client, credentials, session):
    assert (await client.post("/api/auth/signup", json=credentials)).status_code == 201
    duplicate = {**credentials, "email": "riya+food@EXAMPLE.COM"}
    response = await client.post("/api/auth/signup", json=duplicate)
    assert response.status_code == 409
    for table in (User, UserProfile, Cart, AuthSession):
        assert session.scalar(select(func.count()).select_from(table)) == 1


async def test_wrong_password_and_unknown_email_return_same_error(client, credentials):
    await client.post("/api/auth/signup", json=credentials)
    wrong = await client.post("/api/auth/login", json={
        **credentials, "password": secrets.token_urlsafe(24),
    })
    missing = await client.post("/api/auth/login", json={
        **credentials, "email": "missing@example.com",
    })
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json()


async def test_rejected_inputs_never_echo_secrets(client, credentials, caplog):
    for data in (
        {**credentials, "password": secrets.token_hex(3)},
        {**credentials, "email": "invalid"},
        {**credentials, "profile": {"lat": 13}},
        {**credentials, "user_id": 22},
    ):
        response = await client.post("/api/auth/signup", json=data)
        assert response.status_code == 422
        assert data["password"] not in response.text + caplog.text
    malformed = '{"password":"' + credentials["password"] + '"'
    response = await client.post("/api/auth/signup", content=malformed,
                                 headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert credentials["password"] not in response.text + caplog.text


async def test_bearer_validation_and_expiry(client, session):
    token = await evaluate(client)
    for headers in (
        {}, {"Authorization": "Bearer"}, {"Authorization": "Basic " + token},
        bearer("bad"), bearer(secrets.token_urlsafe(32)), bearer(token + " extra"),
        [("Authorization", f"Bearer {token}"), ("Authorization", f"Bearer {token}")],
    ):
        result = await client.get("/api/auth/me", headers=headers)
        assert result.status_code == 401
        assert result.headers["www-authenticate"] == "Bearer"
        assert token not in result.text
    assert (await client.get("/api/profile")).status_code == 401
    assert (await client.patch("/api/profile", json={"budget": 5})).status_code == 401
    row = session.scalar(select(AuthSession))
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.commit()
    assert (await client.get("/api/profile", headers=bearer(token))).status_code == 401


async def test_signup_rollback_when_session_insert_fails(client, session, credentials):
    def fail_insert(mapper, connection, target):
        # The user, profile and cart have already flushed before the session insert.
        assert connection.scalar(select(func.count()).select_from(Cart)) == 1
        raise RuntimeError("simulated session failure")

    event.listen(AuthSession, "before_insert", fail_insert)
    try:
        with pytest.raises(RuntimeError, match="simulated session failure"):
            await client.post("/api/auth/signup", json=credentials)
    finally:
        event.remove(AuthSession, "before_insert", fail_insert)
    for table in (User, UserProfile, Cart, AuthSession):
        assert session.scalar(select(func.count()).select_from(table)) == 0


@pytest.mark.parametrize("diet", ["veg", "nonveg", "jain", "eggetarian"])
async def test_evaluation_profile_and_exact_contract(client, diet):
    profile = {"city": "Bengaluru", "diet": diet, "allergens": ["peanut"], "budget": 500}
    token = await evaluate(client, **profile)
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200
    returned = (await client.get("/api/profile", headers=bearer(token))).json()
    assert {k: returned[k] for k in profile} == profile


async def test_all_supplied_profiles_issue_independent_sessions(client):
    intents = json.loads((DATASET_DIR / "intents.json").read_bytes())
    identities = set()
    for intent in intents:
        profile = intent["profile"]
        headers = bearer(await evaluate(client, **profile))
        identities.add((await client.get("/api/auth/me", headers=headers)).json()["id"])
        saved = (await client.get("/api/profile", headers=headers)).json()
        assert {field: saved[field] for field in profile} == profile
    assert len(identities) == len(intents) == 40


async def test_evaluation_fresh_identity_and_cart(client, session):
    first = await evaluate(client, diet="veg", city="Pune", allergens=[])
    second = await evaluate(client, diet="veg", city="Pune", allergens=[])
    assert first != second
    one, two = authenticate(session, first), authenticate(session, second)
    assert one.id != two.id and one.cart.id != two.cart.id
    assert not one.cart.items and not two.cart.items
    assert one.profile.budget is None
    assert owned_cart(session, one, two.cart.id) is None
    assert owned_cart(session, two, one.cart.id) is None
    assert owned_cart(session, one, one.cart.id) == one.cart
    forged = await client.patch("/api/profile", headers=bearer(first),
                                json={"user_id": two.id, "budget": 1})
    assert forged.status_code == 422
    await client.patch("/api/profile", headers=bearer(first), json={"budget": 100})
    other = await client.get("/api/profile", headers=bearer(second), params={"user_id": one.id})
    assert other.json()["budget"] is None


def confirmation(user):
    return OrderConfirmation(
        cart_id=user.cart.id, user_id=user.id, cart_version=user.cart.version,
        total=343, token_digest=secrets.token_hex(32),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )


async def test_owned_orders_and_preview_invalidation(client, catalog):
    token, other_token = await evaluate(client), await evaluate(client)
    owner, other = authenticate(catalog, token), authenticate(catalog, other_token)
    used, pending, unrelated = confirmation(owner), confirmation(owner), confirmation(other)
    used.consumed_at = datetime.now(timezone.utc)
    catalog.add_all([used, pending, unrelated])
    catalog.flush()
    order = Order(user_id=owner.id, confirmation_id=used.id, restaurant_id="R001",
                  total=343, delivery_address="Test address")
    catalog.add(order)
    catalog.commit()
    assert owned_order(catalog, owner, order.id) == order
    assert owned_order(catalog, other, order.id) is None
    assert owned_order(catalog, other, 9999) is None
    previous_expiry = used.expires_at
    catalog.rollback()

    for _ in range(2):
        response = await client.patch("/api/profile", json={"budget": 400}, headers=bearer(token))
        assert response.status_code == 200
    catalog.expire_all()
    assert owner.cart.version == 2 and other.cart.version == 1
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    assert pending.expires_at <= now < unrelated.expires_at
    assert used.expires_at == previous_expiry


async def test_profile_defaults_aliases_and_coordinate_fallback(client):
    headers = bearer(await evaluate(client))
    data = (await client.get("/api/profile", headers=headers)).json()
    assert data["city"] == "Bengaluru" and data["diet"] == "veg"
    assert data["budget"] is None and data["allergens"] == []
    assert data["lat"] is data["lng"] is None
    assert data["delivery_coordinates"] == {
        "lat": 12.9716, "lng": 77.5946, "source": "city_centre",
    }
    response = await client.patch("/api/profile", headers=headers, json={
        "address": "  Test Street  ", "city": "mumbai", "lat": 19.1, "lng": 72.9,
        "allergens": ["Peanuts", "peanut", "tree nuts", "Milk", "gluten",
                      "soya", "EGGS", "shell-fish"], "diet": "eggetarian", "budget": 1000,
    })
    assert response.status_code == 200
    data = response.json()
    assert data["allergens"] == ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"]
    assert data["address"] == "Test Street"
    assert data["delivery_coordinates"] == {"lat": 19.1, "lng": 72.9, "source": "provided"}
    changed = await client.patch("/api/profile", headers=headers, json={"city": "Chennai"})
    assert changed.json()["delivery_coordinates"] == {
        "lat": 13.0827, "lng": 80.2707, "source": "city_centre",
    }
    assert changed.json()["lat"] is changed.json()["lng"] is None
    assert changed.json()["diet"] == "eggetarian"
    cleared = await client.patch("/api/profile", headers=headers, json={
        "lat": None, "lng": None, "address": None, "budget": None,
    })
    assert cleared.json()["budget"] is None and cleared.json()["address"] is None


@pytest.mark.parametrize("invalid", [
    {"city": "Unknown"}, {"diet": "vegan"}, {"allergens": ["milk", "mystery"]},
    {"allergens": "soy"}, {"allergens": None}, {"budget": -1}, {"budget": 0},
    {"budget": 0.5}, {"budget": True}, {"budget": "400"}, {"lat": 10}, {"lng": None},
    {"lat": 91, "lng": 0}, {"lat": 0, "lng": -181}, {"lat": 1, "lng": None},
    {"lat": True, "lng": 34}, {"address": "   "}, {"user_id": 1},
])
async def test_invalid_profiles_are_rejected_atomically(client, invalid):
    headers = bearer(await evaluate(client, allergens=["soy"]))
    before = (await client.get("/api/profile", headers=headers)).json()
    assert (await client.post("/api/eval/token", json=invalid)).status_code == 422
    response = await client.patch("/api/profile", headers=headers, json=invalid)
    assert response.status_code == 422
    assert (await client.get("/api/profile", headers=headers)).json() == before
