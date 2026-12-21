"""Issue one-time-visible opaque tokens. Only their digests reach the database."""

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import SESSION_TTL_MINUTES
from app.models import AuthSession, Cart, User, UserProfile
from app.schemas import Credentials, ProfileData, Signup, Token

password_hasher = PasswordHasher()
# Evaluation identities have no password login. Use a real verification for unknown
# accounts as well, so a missing email does not skip the expensive Argon2 step.
DUMMY_HASH = password_hasher.hash(secrets.token_urlsafe(32))


class DuplicateEmail(Exception):
    pass


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _issue(db: Session, user: User) -> Token:
    raw = secrets.token_urlsafe(32)
    db.add(AuthSession(
        user_id=user.id,
        token_digest=_digest(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=SESSION_TTL_MINUTES),
    ))
    return Token(token=raw)


def _provision(db: Session, email: str, password_hash: str, profile: ProfileData) -> Token:
    with db.begin():
        user = User(email=email, password_hash=password_hash,
                    profile=UserProfile(**profile.model_dump()), cart=Cart())
        db.add(user)
        db.flush()
        return _issue(db, user)


def signup(db: Session, data: Signup) -> Token:
    encoded = password_hasher.hash(data.password.get_secret_value())
    try:
        return _provision(db, data.email, encoded, data.profile)
    except IntegrityError:
        # Rely on the unique index for concurrent registrations. Do not disguise
        # unrelated integrity failures as duplicate email errors.
        if db.scalar(select(User.id).where(User.email == data.email)) is not None:
            raise DuplicateEmail from None
        raise


def provision_evaluator(db: Session, profile: ProfileData) -> Token:
    # .invalid is reserved. The marker cannot be verified as an Argon2 hash.
    return _provision(db, f"{secrets.token_hex(20)}@eval.invalid", "!", profile)


def login(db: Session, data: Credentials) -> Token | None:
    with db.begin():
        user = db.scalar(select(User).where(User.email == data.email))
        enabled = user is not None and user.password_hash.startswith("$argon2id$")
        encoded = user.password_hash if enabled else DUMMY_HASH
        try:
            password_hasher.verify(encoded, data.password.get_secret_value())
        except (InvalidHashError, VerificationError):
            return None
        if not enabled:
            return None
        if password_hasher.check_needs_rehash(encoded):
            user.password_hash = password_hasher.hash(data.password.get_secret_value())
        return _issue(db, user)


def authenticate(db: Session, token: str) -> User | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    # Compare in SQL to avoid mixing SQLite's offset-free values with aware datetimes.
    return db.scalar(
        select(User).join(AuthSession).where(
            AuthSession.token_digest == _digest(token),
            AuthSession.expires_at > datetime.now(timezone.utc),
        )
    )
