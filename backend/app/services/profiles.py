from sqlalchemy.orm import Session

from app.commerce_schemas import Violation
from app.models import User, UserProfile
from app.schemas import ProfileData, ProfileView
from app.services.cart import inspect_cart, invalidate, lock_cart
from app.services.delivery import destination


class IncompleteAccount(Exception):
    pass


class UpdatedProfile(ProfileView):
    cart_violations: list[Violation]


def profile_view(profile: UserProfile) -> ProfileView:
    data = ProfileData.model_validate(profile, from_attributes=True)
    return ProfileView(**data.model_dump(), delivery_coordinates=destination(profile))


def update_profile(db: Session, owner: User, patch: ProfileData) -> UpdatedProfile:
    cart = lock_cart(db, owner)
    profile = owner.profile
    if profile is None:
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
        invalidate(db, cart)
    # Accept tighter safety preferences even if they block current cart contents.
    issues = inspect_cart(db, owner, cart).violations
    return UpdatedProfile(**profile_view(profile).model_dump(), cart_violations=issues)
