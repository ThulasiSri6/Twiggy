"""Cart operations use the caller's transaction. Validate a candidate before applying it."""

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.commerce_schemas import AddItem, CartView, EditItem, Line, Restrictions, Violation
from app.models import Cart, CartItem, Dish, OrderConfirmation, User
from app.services.delivery import destination, estimate
from app.services.ownership import owned_cart
from app.services.policy import CommerceError, combine, dish_issue, effective, restaurant_issue


def lock_cart(db: Session, owner: User) -> Cart:
    # Take the write lock before reading lines or profile. UPDATE also serializes
    # SQLite writers, where SELECT FOR UPDATE has no effect. No version bump here.
    db.execute(update(Cart).where(Cart.user_id == owner.id).values(version=Cart.version))
    cart = owned_cart(db, owner)
    if cart is None:
        raise CommerceError("missing_cart", "Account has no cart.")
    db.refresh(cart)
    db.expire(owner, ["profile"])
    return cart


def invalidate(db: Session, cart: Cart) -> None:
    cart.version += 1
    now = datetime.now(timezone.utc)
    db.execute(update(OrderConfirmation).where(
        OrderConfirmation.cart_id == cart.id,
        OrderConfirmation.user_id == cart.user_id,
        OrderConfirmation.consumed_at.is_(None),
        OrderConfirmation.expires_at > now,
    ).values(expires_at=now).execution_options(synchronize_session=False))


def quantities(cart: Cart) -> dict[str, int]:
    return {line.dish_id: line.quantity for line in cart.items}


def inspect_cart(db: Session, owner: User, cart: Cart, *,
                 proposed: dict[str, int] | None = None,
                 requested: Restrictions | None = None) -> CartView:
    profile = owner.profile
    counts = quantities(cart) if proposed is None else proposed
    limits = effective(profile, requested or Restrictions(**(cart.restrictions or {})))
    lines, problems = [], []
    delivery = restaurant_id = None
    if counts:
        query = select(Dish).where(Dish.id.in_(counts)).order_by(Dish.id).options(
            joinedload(Dish.restaurant, innerjoin=True)
        ).execution_options(populate_existing=True)
        # Lock referenced prices and availability until the write transaction commits.
        if db.get_bind().dialect.name == "postgresql":
            query = query.with_for_update(read=True)
        dishes = db.scalars(query).all()
        if len(dishes) != len(counts):
            raise CommerceError("dish_not_found", "Dish ID does not exist.")
        restaurant_id = dishes[0].restaurant_id
        if any(d.restaurant_id != restaurant_id for d in dishes):
            raise CommerceError("restaurant_conflict", "Clear the cart before switching restaurants.")
        place = dishes[0].restaurant
        if issue := restaurant_issue(place, profile.city):
            problems.append(issue)
        target = destination(profile)
        for dish in dishes:
            quantity = counts[dish.id]
            if not 1 <= quantity <= 2_147_483_647:
                raise CommerceError("invalid_quantity", "Quantity must be a positive integer.")
            eta = estimate(place, target, dish.prep_minutes)
            if issue := dish_issue(dish, limits, eta):
                problems.append(issue)
            if delivery is None or eta.eta_minutes > delivery.eta_minutes:
                delivery = eta
            lines.append(Line(dish_id=dish.id, dish_name=dish.name, quantity=quantity,
                              unit_price=dish.price, subtotal=dish.price * quantity))
    total = sum(line.subtotal for line in lines)
    if total > limits.budget:
        problems.append(Violation(code="budget_exceeded", total=total, budget=limits.budget,
                                  message="Reduce the cart total or clarify the spending limit."))
    return CartView(version=cart.version, restaurant_id=restaurant_id, items=lines,
                    total=total, effective_limits=limits, delivery=delivery, violations=problems)


def require_valid(view: CartView) -> None:
    if view.violations:
        raise CommerceError(**view.violations[0].model_dump())


def view_cart(db: Session, owner: User) -> CartView:
    cart = owned_cart(db, owner)
    if cart is None:
        raise CommerceError("missing_cart", "Account has no cart.")
    return inspect_cart(db, owner, cart)


def _apply(db: Session, owner: User, cart: Cart, counts: dict[str, int],
           extra: Restrictions | None = None) -> CartView:
    requested = combine(Restrictions(**(cart.restrictions or {})), extra or Restrictions())
    if not counts:
        requested = Restrictions()
    result = inspect_cart(db, owner, cart, proposed=counts, requested=requested)
    require_valid(result)
    existing = {item.dish_id: item for item in cart.items}
    for dish_id, line in existing.items():
        if dish_id not in counts:
            cart.items.remove(line)
    for dish_id, quantity in counts.items():
        if dish_id in existing:
            existing[dish_id].quantity = quantity
        else:
            cart.items.append(CartItem(dish_id=dish_id, quantity=quantity))
    cart.restrictions = requested.model_dump() if counts else None
    invalidate(db, cart)
    result.version = cart.version
    return result


def add_item(db: Session, owner: User, data: AddItem) -> CartView:
    cart = lock_cart(db, owner)
    counts = quantities(cart)
    counts[data.dish_id] = counts.get(data.dish_id, 0) + data.quantity
    return _apply(db, owner, cart, counts, data)


def tighten_restrictions(db: Session, owner: User, cart: Cart, requested: Restrictions) -> CartView:
    """Apply additional limits under the caller's existing cart lock."""
    current = Restrictions(**(cart.restrictions or {}))
    if combine(current, requested) == current:
        return inspect_cart(db, owner, cart)
    return _apply(db, owner, cart, quantities(cart), requested)


def edit_item(db: Session, owner: User, dish_id: str, data: EditItem | None) -> CartView:
    cart = lock_cart(db, owner)
    counts = quantities(cart)
    if dish_id not in counts:
        raise CommerceError("item_not_found", "Dish is absent from your cart.")
    old_quantity = counts.pop(dish_id)
    if data is not None:
        target = data.replace_with or dish_id
        if target != dish_id:
            # A one-line swap must obey the same restaurant rule as an addition.
            incoming = db.get(Dish, target)
            if incoming is None:
                raise CommerceError("dish_not_found", "Replacement dish does not exist.")
            if incoming.restaurant_id != db.get(Dish, dish_id).restaurant_id:
                raise CommerceError("restaurant_conflict", "Clear the cart before switching restaurants.")
        counts[target] = counts.get(target, 0) + (data.quantity or old_quantity)
    return _apply(db, owner, cart, counts, data)


def clear_cart(db: Session, owner: User) -> CartView:
    return _apply(db, owner, lock_cart(db, owner), {})
