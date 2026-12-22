"""Restart-safe, owner-scoped order tracking without a background timer."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app import config
from app.commerce_schemas import Line, OrderView, Page
from app.models import Order, User
from app.services.ownership import owned_order
from app.services.policy import CommerceError

STAGES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes for stored UTC values.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def order_view(order: Order) -> OrderView:
    return OrderView(
        id=order.id, restaurant_id=order.restaurant_id, status=order.status,
        created_at=utc(order.created_at), status_changed_at=utc(order.status_changed_at or order.created_at),
        delivery_address=order.delivery_address, delivery=order.delivery_estimate, total=order.total,
        items=[Line(dish_id=i.dish_id, dish_name=i.dish_name, quantity=i.quantity,
                    unit_price=i.unit_price, subtotal=i.quantity * i.unit_price)
               for i in sorted(order.items, key=lambda i: i.dish_id)],
    )


def _advance(db: Session, order: Order, now: datetime) -> None:
    if order.status in ("CANCELLED", "DELIVERED"):
        return
    seconds = order.stage_seconds or config.ORDER_STAGE_SECONDS
    start = utc(order.created_at)
    index = min(int((now - start).total_seconds() // seconds), len(STAGES) - 1)
    if index <= STAGES.index(order.status):
        return
    # A simultaneous cancellation or a later poll must never be overwritten.
    db.execute(update(Order).where(
        Order.id == order.id, Order.user_id == order.user_id, Order.status == order.status,
    ).values(status=STAGES[index], status_changed_at=start + timedelta(seconds=index * seconds))
        .execution_options(synchronize_session=False))
    db.refresh(order)


def _find(db: Session, owner: User, order_id: int) -> Order:
    order = owned_order(db, owner, order_id)
    if order is None:
        raise CommerceError("order_not_found", "Order not found.")
    return order


def track(db: Session, owner: User, order_id: int) -> OrderView:
    order = _find(db, owner, order_id)
    _advance(db, order, now_utc())
    return order_view(order)


def list_orders(db: Session, owner: User, offset: int, limit: int) -> Page[OrderView]:
    total = db.scalar(select(func.count()).select_from(Order).where(Order.user_id == owner.id))
    orders = db.scalars(select(Order).where(Order.user_id == owner.id)
                        .order_by(Order.id.desc()).offset(offset).limit(limit)
                        .options(selectinload(Order.items))).all()
    now = now_utc()
    for order in orders:
        _advance(db, order, now)
    return Page[OrderView](items=[order_view(o) for o in orders], total=total,
                           offset=offset, limit=limit)


def cancel(db: Session, owner: User, order_id: int) -> OrderView:
    db.execute(update(Order).where(Order.id == order_id, Order.user_id == owner.id)
               .values(status=Order.status))
    order = _find(db, owner, order_id)
    now = now_utc()
    _advance(db, order, now)
    if order.status not in ("PLACED", "ACCEPTED"):
        raise CommerceError("cancellation_closed", "Only placed or accepted orders can be cancelled.")
    order.status = "CANCELLED"
    order.status_changed_at = now
    return order_view(order)
