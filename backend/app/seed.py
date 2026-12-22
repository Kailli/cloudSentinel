import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models import User
from app.schemas import Login
from app.services.auth import hasher


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision a CloudSentinel user")
    parser.add_argument("username")
    parser.add_argument("role", choices=["admin", "operator", "viewer"])
    args = parser.parse_args()
    password = getpass("Password: ")
    if not 12 <= len(password) <= 128 or password != getpass("Confirm password: "):
        parser.error("Passwords must match and have 12–128 characters")
    try:
        request = Login(username=args.username, password=password)
    except ValidationError:
        parser.error(
            "Username must contain 3–64 letters, digits, dots, underscores, or hyphens"
        )
    with Session(engine()) as db:
        db.add(
            User(
                username=request.username,
                password_hash=hasher.hash(password),
                role=args.role,
            )
        )
        try:
            db.commit()
        except IntegrityError:
            parser.exit(
                1, "Could not create the user. Check migrations and username.\n"
            )


if __name__ == "__main__":
    main()
