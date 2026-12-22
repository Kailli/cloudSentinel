from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import Database
from app.models import User
from app.schemas import Login, Profile, Refresh, Tokens
from app.services.auth import authenticate, issue, verify

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"}
    )


def current_user(
    credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Database,
) -> User:
    verified = verify(db, credential.credentials, "access") if credential else None
    if verified is None:
        raise unauthorized()
    return verified[0]


Principal = Annotated[User, Depends(current_user)]


def editor(user: Principal) -> User:
    if user.role not in {"admin", "operator"}:
        raise HTTPException(403, "Operator role required")
    return user


Editor = Annotated[User, Depends(editor)]


@router.post("/login")
def login(data: Login, db: Database) -> Tokens:
    user = authenticate(db, data.username, data.password.get_secret_value())
    if user is None:
        raise unauthorized()
    return issue(user)


@router.post("/refresh")
def refresh(data: Refresh, db: Database) -> Tokens:
    verified = verify(db, data.refresh_token, "refresh")
    if verified is None:
        raise unauthorized()
    return issue(*verified)


@router.get("/me", response_model=Profile)
def identity(user: Principal) -> User:
    return user
