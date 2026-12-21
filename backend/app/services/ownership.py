"""Scope queries before looking up a resource, including for future MCP clients."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Cart, Order, User


def owned_cart(db: Session, owner: User, cart_id: int | None = None) -> Cart | None:
    query = select(Cart).where(Cart.user_id == owner.id)
    if cart_id is not None:
        query = query.where(Cart.id == cart_id)
    return db.scalar(query)


def owned_order(db: Session, owner: User, order_id: int) -> Order | None:
    return db.scalar(select(Order).where(Order.user_id == owner.id, Order.id == order_id))
