from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.schemas import Tokens

hasher = PasswordHash.recommended()
issuer = "cloudsentinel"
audience = "cloudsentinel-api"


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        hasher.hash(password)
        return None
    if not hasher.verify(password, user.password_hash) or not user.active:
        return None
    return user


def issue(user: User, refresh_deadline: datetime | None = None) -> Tokens:
    now = datetime.now(UTC)
    key = settings().jwt_secret.get_secret_value()
    common = {"sub": str(user.id), "iss": issuer, "aud": audience, "iat": now}
    if refresh_deadline is None:
        refresh_deadline = now + timedelta(hours=8)
    access = jwt.encode(
        {
            **common,
            "kind": "access",
            "exp": min(now + timedelta(minutes=15), refresh_deadline),
        },
        key,
        algorithm="HS256",
    )
    refresh = jwt.encode(
        {**common, "kind": "refresh", "exp": refresh_deadline},
        key,
        algorithm="HS256",
    )
    return Tokens(access_token=access, refresh_token=refresh)


def verify(db: Session, token: str, kind: str) -> tuple[User, datetime] | None:
    try:
        claims = jwt.decode(
            token,
            settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience=audience,
            issuer=issuer,
            options={"require": ["sub", "exp", "iat", "aud", "iss", "kind"]},
        )
        user_id = int(claims["sub"])
        deadline = datetime.fromtimestamp(int(claims["exp"]), tz=UTC)
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError, OSError):
        return None
    if claims["kind"] != kind or not 1 <= user_id <= 2_147_483_647:
        return None
    user = db.get(User, user_id)
    return (user, deadline) if user and user.active else None
