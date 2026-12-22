from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import User
from app.schemas import Credentials, Identity, ProfileData, ProfileView, Signup, Token
from app.services import auth
from app.services.profiles import IncompleteAccount, UpdatedProfile, profile_view, update_profile


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api", dependencies=[Depends(prevent_caching)])
Database = Annotated[Session, Depends(get_session)]
bearer = HTTPBearer(auto_error=False)


def current_user(
    request: Request,
    db: Database,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials and len(request.headers.getlist("authorization")) == 1:
        user = auth.authenticate(db, credentials.credentials)
        if user is not None:
            return user
    raise HTTPException(401, "Valid bearer token required", headers={"WWW-Authenticate": "Bearer"})


Owner = Annotated[User, Depends(current_user)]


@router.post("/auth/signup", status_code=201, tags=["authentication"])
def signup(data: Signup, db: Database) -> Token:
    try:
        return auth.signup(db, data)
    except auth.DuplicateEmail:
        raise HTTPException(409, "Email already registered") from None


@router.post("/auth/login", tags=["authentication"])
def login(data: Credentials, db: Database) -> Token:
    token = auth.login(db, data)
    if token is None:
        raise HTTPException(401, "Invalid email or password", headers={"WWW-Authenticate": "Bearer"})
    return token


@router.get("/auth/me", tags=["authentication"])
def me(owner: Owner) -> Identity:
    return Identity(id=owner.id, email=owner.email)


@router.get("/profile", tags=["profile"])
def read_profile(owner: Owner) -> ProfileView:
    if owner.profile is None:
        raise HTTPException(409, "Account is incomplete")
    return profile_view(owner.profile)


@router.patch("/profile", tags=["profile"])
def edit_profile(data: ProfileData, owner: Owner, db: Database) -> UpdatedProfile:
    try:
        view = update_profile(db, owner, data)
    except IncompleteAccount:
        raise HTTPException(409, "Account is incomplete") from None
    db.commit()
    return view


@router.post("/eval/token", tags=["evaluation"])
def evaluation_token(profile: ProfileData, db: Database) -> Token:
    """Competition only. Create an independent account for every evaluation."""
    return auth.provision_evaluator(db, profile)
