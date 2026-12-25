from collections.abc import Generator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import ExpiredSignatureError, JWTError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_access_token, password_fingerprint
from app.db.session import get_db as _get_db
from app.models.auth import User
from app.models.enums import RoleName
from app.models.reference import Role
from app.services.storage import StorageBackend, get_storage

bearer_scheme = HTTPBearer(auto_error=False)
AUTH_HEADERS = {"WWW-Authenticate": "Bearer"}


@dataclass(frozen=True)
class Principal:
    user: User
    role: RoleName


def get_db() -> Generator[Session, None, None]:
    yield from _get_db()


DbSession = Annotated[Session, Depends(get_db)]
StorageDep = Annotated[StorageBackend, Depends(get_storage)]


def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> Principal:
    if credentials is None:
        raise AppError(401, "TOKEN_MISSING", "Authentication required", headers=AUTH_HEADERS)
    try:
        payload = decode_access_token(credentials.credentials)
    except ExpiredSignatureError as exc:
        raise AppError(
            401, "TOKEN_EXPIRED", "Access token has expired", headers=AUTH_HEADERS
        ) from exc
    except JWTError as exc:
        raise AppError(
            401, "TOKEN_INVALID", "Access token is invalid", headers=AUTH_HEADERS
        ) from exc

    if payload.get("type") != "access":
        raise AppError(401, "TOKEN_INVALID", "Access token is invalid", headers=AUTH_HEADERS)

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError(
            401, "TOKEN_INVALID", "Access token is invalid", headers=AUTH_HEADERS
        ) from exc

    user = db.get(User, user_id)
    if user is None:
        raise AppError(401, "TOKEN_INVALID", "Access token is invalid", headers=AUTH_HEADERS)
    if payload.get("pwd") != password_fingerprint(user.password_hash):
        raise AppError(401, "TOKEN_INVALID", "Access token is invalid", headers=AUTH_HEADERS)
    if not user.is_active:
        raise AppError(403, "ACCOUNT_INACTIVE", "Account is inactive")

    role = db.get(Role, user.role_id)
    if role is None:
        raise AppError(403, "FORBIDDEN", "User role is not configured")

    try:
        role_name = RoleName(role.name)
    except ValueError as exc:
        raise AppError(403, "FORBIDDEN", "User role is not configured") from exc

    return Principal(user=user, role=role_name)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]


def get_current_user(principal: CurrentPrincipal) -> User:
    return principal.user


def require_roles(*allowed_roles: RoleName | str):
    allowed = {RoleName(role) for role in allowed_roles}

    def dependency(principal: CurrentPrincipal) -> Principal:
        if principal.role not in allowed:
            raise AppError(
                403,
                "ROLE_REQUIRED",
                "Insufficient role for this operation",
                {"required_roles": sorted(role.value for role in allowed)},
            )
        return principal

    return dependency
