"""Transaction-scoped preview, high-value acknowledgement and placement."""

import hashlib
import json
import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import config
from app.commerce_schemas import CartView, OrderView, PlaceInput, Preview, PreviewInput, Restrictions
from app.models import Cart, Order, OrderConfirmation, OrderItem, User
from app.services.cart import inspect_cart, invalidate, lock_cart, require_valid, tighten_restrictions
from app.services.orders import now_utc, order_view, utc
from app.services.policy import CommerceError

HIGH_VALUE_INR = 2000


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _address(owner: User) -> str:
    profile = owner.profile
    if profile.address:
        return profile.address
    if profile.lat is not None:
        return f"{profile.city} ({profile.lat}, {profile.lng})"
    return f"{profile.city} (city centre simulation)"


def _fingerprint(view: CartView, owner: User) -> str:
    # Bind line prices independently: two price changes can cancel out in the total.
    snapshot = {"cart": view.model_dump(), "address": _address(owner)}
    return _digest(json.dumps(snapshot, sort_keys=True, separators=(",", ":")))


def _validated(db: Session, owner: User, cart: Cart, restrictions: Restrictions | None = None) -> CartView:
    view = (tighten_restrictions(db, owner, cart, restrictions) if restrictions is not None
            else inspect_cart(db, owner, cart))
    if not view.items:
        raise CommerceError("empty_cart", "Add at least one dish first.")
    require_valid(view)
    return view


def _invalid() -> CommerceError:
    return CommerceError("invalid_confirmation", "Confirmation unavailable. Request a fresh preview.")


def _resolve(db: Session, owner: User, cart: Cart, raw: str) -> tuple[OrderConfirmation, CartView]:
    record = db.scalar(select(OrderConfirmation).where(
        OrderConfirmation.user_id == owner.id,
        OrderConfirmation.cart_id == cart.id,
        OrderConfirmation.cart_version == cart.version,
        OrderConfirmation.token_digest == _digest(raw),
        OrderConfirmation.consumed_at.is_(None),
        OrderConfirmation.expires_at > now_utc(),
    ))
    if record is None:
        raise _invalid()
    view = _validated(db, owner, cart)
    if record.total != view.total or record.snapshot_digest != _fingerprint(view, owner):
        raise CommerceError("preview_changed", "The quoted order changed. Request a fresh preview.")
    return record, view


def preview(db: Session, owner: User, data: PreviewInput) -> Preview:
    cart = lock_cart(db, owner)
    if data.acknowledge_high_value:
        raw = data.confirmation_id
        record, view = _resolve(db, owner, cart, raw)
        if view.total <= HIGH_VALUE_INR:
            raise CommerceError("approval_unnecessary", "This preview needs no extra approval.")
        if record.extra_confirmed_at is None:
            record.extra_confirmed_at = now_utc()
    else:
        view = _validated(db, owner, cart, data.restrictions)
        raw = secrets.token_urlsafe(32)
        record = OrderConfirmation(
            cart_id=cart.id, user_id=owner.id, cart_version=cart.version, total=view.total,
            token_digest=_digest(raw), snapshot_digest=_fingerprint(view, owner),
            expires_at=now_utc() + timedelta(seconds=config.CONFIRMATION_TTL_SECONDS),
        )
        db.add(record)
    return Preview(
        **view.model_dump(), confirmation_id=raw, expires_at=utc(record.expires_at),
        delivery_address=_address(owner), requires_extra_approval=view.total > HIGH_VALUE_INR,
        extra_approved=record.extra_confirmed_at is not None,
    )


def place(db: Session, owner: User, data: PlaceInput) -> OrderView:
    cart = lock_cart(db, owner)
    record, view = _resolve(db, owner, cart, data.confirmation_id)
    if view.total > HIGH_VALUE_INR and record.extra_confirmed_at is None:
        raise CommerceError("extra_approval_required",
                            "Acknowledge this high-value preview before placing the order.")
    now = now_utc()
    claimed = db.execute(update(OrderConfirmation).where(
        OrderConfirmation.id == record.id, OrderConfirmation.user_id == owner.id,
        OrderConfirmation.cart_id == cart.id, OrderConfirmation.cart_version == cart.version,
        OrderConfirmation.consumed_at.is_(None), OrderConfirmation.expires_at > now,
    ).values(consumed_at=now).execution_options(synchronize_session=False))
    if claimed.rowcount != 1:
        raise _invalid()

    order = Order(
        user_id=owner.id, restaurant_id=view.restaurant_id, confirmation_id=record.id,
        total=view.total, delivery_address=_address(owner), delivery_estimate=view.delivery.model_dump(),
        stage_seconds=config.ORDER_STAGE_SECONDS, created_at=now, status_changed_at=now,
        items=[OrderItem(**item.model_dump(exclude={"subtotal"})) for item in view.items],
    )
    db.add(order)
    cart.items.clear()
    cart.restrictions = None
    invalidate(db, cart)
    db.flush()
    return order_view(order)
