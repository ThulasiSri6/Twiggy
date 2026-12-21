from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Cart, OrderConfirmation, User, UserProfile
from app.schemas import CITY_CENTRES, DeliveryCoordinates, ProfileData, ProfileView
from app.services.ownership import owned_cart


class IncompleteAccount(Exception):
    pass


def profile_view(profile: UserProfile) -> ProfileView:
    data = ProfileData.model_validate(profile, from_attributes=True)
    if data.lat is None:
        lat, lng = CITY_CENTRES[data.city]
        location = DeliveryCoordinates(lat=lat, lng=lng, source="city_centre")
    else:
        location = DeliveryCoordinates(lat=data.lat, lng=data.lng, source="provided")
    return ProfileView(**data.model_dump(), delivery_coordinates=location)


def update_profile(db: Session, owner: User, patch: ProfileData) -> ProfileView:
    profile = owner.profile
    cart = owned_cart(db, owner)
    if profile is None or cart is None:
        raise IncompleteAccount

    changes = patch.model_dump(exclude_unset=True)
    # A new destination must never inherit a previous address's exact coordinates.
    if "lat" not in changes and any(
        key in changes and changes[key] != getattr(profile, key) for key in ("address", "city")
    ):
        changes.update(lat=None, lng=None)

    if any(getattr(profile, key) != value for key, value in changes.items()):
        for key, value in changes.items():
            setattr(profile, key, value)
        # Increment in SQL so competing changes cannot lose a version increment.
        db.execute(
            update(Cart).where(Cart.id == cart.id, Cart.user_id == owner.id)
            .values(version=Cart.version + 1)
        )
        now = datetime.now(timezone.utc)
        db.execute(
            update(OrderConfirmation).where(
                OrderConfirmation.cart_id == cart.id,
                OrderConfirmation.user_id == owner.id,
                OrderConfirmation.consumed_at.is_(None),
                OrderConfirmation.expires_at > now,
            ).values(expires_at=now).execution_options(synchronize_session=False)
        )
    return profile_view(profile)
