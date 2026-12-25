import argparse
import getpass
import os
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import hash_password, validate_password
from app.db.session import SessionLocal
from app.models.auth import User
from app.models.reference import Role


def create_admin(session: Session, username: str, password: str) -> User:
    username = username.strip()
    if not 3 <= len(username) <= 64:
        raise ValueError("Username must be between 3 and 64 characters")
    validate_password(password)

    role = session.scalar(select(Role).where(Role.name == "admin"))
    if role is None:
        raise RuntimeError("Admin role is missing; run python -m app.db.seed first")

    existing = session.scalar(select(User.id).where(func.lower(User.username) == username.lower()))
    if existing is not None:
        raise ValueError(f"User {username!r} already exists")

    user = User(
        username=username,
        password_hash=hash_password(password),
        role_id=role.id,
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the first administrator account.")
    parser.add_argument(
        "--username",
        default=os.environ.get("BOOTSTRAP_ADMIN_USERNAME"),
        help="Administrator username; defaults to BOOTSTRAP_ADMIN_USERNAME.",
    )
    args = parser.parse_args(argv)

    username = args.username or input("Admin username: ").strip()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD")
    if password is None:
        password = getpass.getpass("Admin password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            print("error: passwords do not match", file=sys.stderr)
            return 1

    try:
        with SessionLocal() as session:
            user = create_admin(session, username, password)
    except (ValueError, RuntimeError, SQLAlchemyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Created admin user {user.username!r} (id={user.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
