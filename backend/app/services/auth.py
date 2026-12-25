from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.config import Settings, get_settings
from app.core.request import client_ip, user_agent
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.models.auth import RefreshToken, User
from app.models.enums import RoleName
from app.models.reference import Role
from app.schemas.auth import UserRead


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def get_role(db: Session, user: User) -> Role | None:
    return db.get(Role, user.role_id)


def get_role_by_name(db: Session, name: str) -> Role | None:
    return db.scalar(select(Role).where(Role.name == name))


def authenticate_user(db: Session, username: str, password: str) -> tuple[User | None, bool]:
    user = get_user_by_username(db, username)
    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_ok = verify_password(password, password_hash)
    return user, password_ok


def create_refresh_token(
    db: Session,
    user: User,
    request: Request,
    *,
    settings: Settings | None = None,
) -> tuple[str, RefreshToken]:
    active_settings = settings or get_settings()
    raw_token = generate_refresh_token()
    token = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(days=active_settings.refresh_token_expire_days),
        user_agent=user_agent(request),
        ip_address=client_ip(request),
    )
    db.add(token)
    db.flush()
    return raw_token, token


def find_refresh_token(db: Session, raw_token: str) -> RefreshToken | None:
    return db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    )


def revoke_refresh_token(db: Session, token: RefreshToken) -> None:
    if token.revoked_at is None:
        token.revoked_at = datetime.now(UTC)


def revoke_all_refresh_tokens(db: Session, user_id: int) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


def user_to_read(user: User, role_name: RoleName | str) -> UserRead:
    return UserRead(
        id=user.id,
        username=user.username,
        role=RoleName(role_name),
        is_active=user.is_active,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )
