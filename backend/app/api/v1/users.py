import math
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import DbSession, Principal, require_roles
from app.core.config import get_settings
from app.core.cookies import clear_auth_cookies
from app.core.errors import AppError
from app.core.security import hash_password
from app.models.auth import User
from app.models.enums import RoleName
from app.models.reference import Role
from app.schemas.auth import (
    AdminUserCreate,
    AdminUserUpdate,
    PasswordResetRequest,
    RoleUpdate,
    StatusUpdate,
    UserListResponse,
    UserRead,
)
from app.services.audit import write_audit
from app.services.auth import (
    get_role,
    get_role_by_name,
    get_user,
    get_user_by_username,
    revoke_all_refresh_tokens,
    user_to_read,
)

router = APIRouter(prefix="/users", tags=["users"])
settings = get_settings()
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "User not found")


def _role_or_error(db: Session, name: RoleName) -> Role:
    role = get_role_by_name(db, name.value)
    if role is None:
        raise AppError(500, "INTERNAL_ERROR", "Role is not configured")
    return role


def _active_admin_count_excluding(db: Session, user_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .join(Role, User.role_id == Role.id)
            .where(
                Role.name == RoleName.ADMIN.value,
                User.is_active.is_(True),
                User.id != user_id,
            )
        )
        or 0
    )


def _validate_role_change(
    db: Session,
    principal: Principal,
    target: User,
    current_role: Role,
    new_role: RoleName,
    new_is_active: bool,
) -> None:
    if target.id == principal.user.id:
        if not new_is_active:
            raise AppError(400, "INVALID_STATE", "You cannot deactivate your own account")
        if new_role != RoleName.ADMIN:
            raise AppError(400, "INVALID_STATE", "You cannot change your own admin role")

    removing_active_admin = current_role.name == RoleName.ADMIN.value and target.is_active
    if (
        removing_active_admin
        and (new_role != RoleName.ADMIN or not new_is_active)
        and _active_admin_count_excluding(db, target.id) == 0
    ):
        raise AppError(409, "INVALID_STATE", "At least one active admin must remain")


def _apply_user_update(
    db: Session,
    request: Request,
    principal: Principal,
    target: User,
    *,
    new_role_name: RoleName,
    new_is_active: bool,
    action: str,
) -> UserRead:
    current_role = get_role(db, target)
    if current_role is None:
        raise AppError(500, "INTERNAL_ERROR", "User role is not configured")

    new_role = _role_or_error(db, new_role_name)
    _validate_role_change(db, principal, target, current_role, new_role_name, new_is_active)

    target.role_id = new_role.id
    target.is_active = new_is_active
    if not new_is_active:
        revoke_all_refresh_tokens(db, target.id)

    write_audit(
        db,
        request,
        action=action,
        entity_id=target.id,
        actor_user_id=principal.user.id,
        details={"role": new_role.name, "is_active": new_is_active},
    )
    db.commit()
    db.refresh(target)
    return user_to_read(target, new_role.name)


@router.get("", response_model=UserListResponse, summary="List and search users")
def list_users(
    db: DbSession,
    _: AdminPrincipal,
    q: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    role: Annotated[RoleName | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> UserListResponse:
    conditions = []
    if q:
        conditions.append(func.lower(User.username).contains(q.strip().lower()))
    if role is not None:
        conditions.append(Role.name == role.value)
    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))

    total = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .join(Role, User.role_id == Role.id)
            .where(*conditions)
        )
        or 0
    )

    rows = db.execute(
        select(User, Role.name)
        .join(Role, User.role_id == Role.id)
        .where(*conditions)
        .order_by(func.lower(User.username))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return UserListResponse(
        items=[
            UserRead(
                id=user.id,
                username=user.username,
                role=RoleName(role_name),
                is_active=user.is_active,
                created_at=user.created_at,
                last_login_at=user.last_login_at,
            )
            for user, role_name in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.post("", response_model=UserRead, status_code=201, summary="Create a user")
def create_user(
    payload: AdminUserCreate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> UserRead:
    if get_user_by_username(db, payload.username) is not None:
        raise AppError(409, "DUPLICATE_RESOURCE", "Username is already registered")

    role = _role_or_error(db, payload.role)
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    write_audit(
        db,
        request,
        action="users.create",
        entity_id=user.id,
        actor_user_id=principal.user.id,
        details={"role": role.name},
    )
    db.commit()
    db.refresh(user)
    return user_to_read(user, role.name)


@router.get("/{user_id}", response_model=UserRead, summary="User detail")
def get_user_detail(
    user_id: int,
    _: AdminPrincipal,
    db: DbSession,
) -> UserRead:
    user = get_user(db, user_id)
    if user is None:
        raise _not_found()
    role = get_role(db, user)
    if role is None:
        raise AppError(500, "INTERNAL_ERROR", "User role is not configured")
    return user_to_read(user, role.name)


@router.patch("/{user_id}", response_model=UserRead, summary="Update role or active state")
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> UserRead:
    target = get_user(db, user_id)
    if target is None:
        raise _not_found()
    current_role = get_role(db, target)
    if current_role is None:
        raise AppError(500, "INTERNAL_ERROR", "User role is not configured")

    new_role_name = payload.role or RoleName(current_role.name)
    new_is_active = payload.is_active if payload.is_active is not None else target.is_active
    return _apply_user_update(
        db,
        request,
        principal,
        target,
        new_role_name=new_role_name,
        new_is_active=new_is_active,
        action="users.update",
    )


@router.patch("/{user_id}/role", response_model=UserRead, summary="Change a user's role")
def update_user_role(
    user_id: int,
    payload: RoleUpdate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> UserRead:
    target = get_user(db, user_id)
    if target is None:
        raise _not_found()
    return _apply_user_update(
        db,
        request,
        principal,
        target,
        new_role_name=payload.role,
        new_is_active=target.is_active,
        action="users.role_update",
    )


@router.patch("/{user_id}/status", response_model=UserRead, summary="Activate or deactivate a user")
def update_user_status(
    user_id: int,
    payload: StatusUpdate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> UserRead:
    target = get_user(db, user_id)
    if target is None:
        raise _not_found()
    current_role = get_role(db, target)
    if current_role is None:
        raise AppError(500, "INTERNAL_ERROR", "User role is not configured")
    return _apply_user_update(
        db,
        request,
        principal,
        target,
        new_role_name=RoleName(current_role.name),
        new_is_active=payload.is_active,
        action="users.status_update",
    )


@router.post(
    "/{user_id}/reset-password",
    status_code=204,
    summary="Set a user's password and revoke their refresh tokens",
)
def reset_user_password(
    user_id: int,
    payload: PasswordResetRequest,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> Response:
    target = get_user(db, user_id)
    if target is None:
        raise _not_found()

    target.password_hash = hash_password(payload.new_password)
    revoke_all_refresh_tokens(db, target.id)
    write_audit(
        db,
        request,
        action="users.password_reset",
        entity_id=target.id,
        actor_user_id=principal.user.id,
    )
    db.commit()
    response = Response(status_code=204)
    if target.id == principal.user.id:
        clear_auth_cookies(response, settings)
    return response
