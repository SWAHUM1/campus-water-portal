from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import CurrentPrincipal, DbSession
from app.core.config import get_settings
from app.core.cookies import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    set_auth_cookies,
)
from app.core.csrf import require_csrf
from app.core.errors import AppError
from app.core.rate_limit import (
    enforce_rate_limit,
    login_failure_limiter,
    refresh_limiter,
    register_limiter,
)
from app.core.request import rate_limit_key
from app.core.security import (
    create_access_token,
    generate_csrf_token,
    hash_password,
    verify_password,
)
from app.models.auth import User
from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    RegisterRequest,
    TokenResponse,
    UserRead,
)
from app.services.audit import write_audit
from app.services.auth import (
    authenticate_user,
    create_refresh_token,
    find_refresh_token,
    get_role,
    get_role_by_name,
    get_user_by_username,
    revoke_all_refresh_tokens,
    revoke_refresh_token,
    user_to_read,
)

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


def _access_response(user: User, role_name: str, request: Request, response: Response, db: Session):
    refresh_token, _ = create_refresh_token(db, user, request)
    csrf_token = generate_csrf_token()
    set_auth_cookies(
        response,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        settings=settings,
    )
    return TokenResponse(
        access_token=create_access_token(user.id, role_name, user.password_hash),
        expires_in=settings.access_token_expire_minutes * 60,
        user=user_to_read(user, role_name),
    )


@router.post(
    "/register",
    response_model=UserRead,
    status_code=201,
    summary="Self-register as a viewer",
)
def register(payload: RegisterRequest, request: Request, db: DbSession) -> UserRead:
    if not settings.allow_self_registration:
        raise AppError(403, "REGISTRATION_DISABLED", "Self-registration is disabled")

    key = rate_limit_key(request)
    enforce_rate_limit(register_limiter, key, "Too many registration attempts")
    register_limiter.hit(key)

    if get_user_by_username(db, payload.username) is not None:
        raise AppError(409, "DUPLICATE_RESOURCE", "Username is already registered")

    role = get_role_by_name(db, "viewer")
    if role is None:
        raise AppError(500, "INTERNAL_ERROR", "Viewer role is not configured")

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
        action="auth.register",
        entity_id=user.id,
        actor_user_id=user.id,
        details={"role": role.name},
    )
    db.commit()
    db.refresh(user)
    return user_to_read(user, role.name)


@router.post("/login", response_model=TokenResponse, summary="Log in with username and password")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> TokenResponse:
    key = rate_limit_key(request)
    retry_after = login_failure_limiter.retry_after(key)
    if retry_after is not None:
        write_audit(
            db,
            request,
            action="auth.login_failed",
            details={"username": payload.username, "reason": "rate_limited"},
        )
        db.commit()
        raise AppError(
            429,
            "RATE_LIMITED",
            "Too many failed login attempts",
            {"retry_after_seconds": retry_after},
            headers={"Retry-After": str(retry_after)},
        )

    user, password_ok = authenticate_user(db, payload.username, payload.password)
    if user is None or not password_ok:
        login_failure_limiter.hit(key)
        write_audit(
            db,
            request,
            action="auth.login_failed",
            actor_user_id=user.id if user is not None else None,
            entity_id=user.id if user is not None else None,
            details={"username": payload.username, "reason": "invalid_credentials"},
        )
        db.commit()
        raise AppError(
            401,
            "INVALID_CREDENTIALS",
            "Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        write_audit(
            db,
            request,
            action="auth.login_failed",
            actor_user_id=user.id,
            entity_id=user.id,
            details={"username": user.username, "reason": "inactive"},
        )
        db.commit()
        raise AppError(403, "ACCOUNT_INACTIVE", "Account is inactive")

    role = get_role(db, user)
    if role is None:
        raise AppError(500, "INTERNAL_ERROR", "User role is not configured")

    login_failure_limiter.reset(key)
    user.last_login_at = datetime.now(UTC)
    write_audit(
        db,
        request,
        action="auth.login",
        actor_user_id=user.id,
        entity_id=user.id,
        details={"role": role.name},
    )
    result = _access_response(user, role.name, request, response, db)
    db.commit()
    return result


@router.post("/refresh", response_model=TokenResponse, summary="Rotate refresh token")
def refresh(
    request: Request,
    response: Response,
    db: DbSession,
) -> TokenResponse:
    require_csrf(request)
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_token:
        raise AppError(401, "TOKEN_MISSING", "Refresh token is missing")

    token = find_refresh_token(db, raw_token)
    if token is None:
        raise AppError(401, "TOKEN_INVALID", "Refresh token is invalid")

    user = db.get(User, token.user_id)
    if user is None:
        raise AppError(401, "TOKEN_INVALID", "Refresh token is invalid")

    enforce_rate_limit(refresh_limiter, str(user.id), "Too many refresh attempts")

    now = datetime.now(UTC)
    if token.revoked_at is not None:
        revoke_all_refresh_tokens(db, user.id)
        write_audit(
            db,
            request,
            action="auth.refresh_reuse",
            actor_user_id=user.id,
            entity_id=user.id,
            details={"reason": "revoked_token_reused"},
        )
        db.commit()
        raise AppError(401, "TOKEN_INVALID", "Refresh token has already been used")

    if token.expires_at <= now:
        token.revoked_at = now
        write_audit(
            db,
            request,
            action="auth.refresh_failed",
            actor_user_id=user.id,
            entity_id=user.id,
            details={"reason": "expired"},
        )
        db.commit()
        raise AppError(401, "TOKEN_EXPIRED", "Refresh token has expired")

    if not user.is_active:
        revoke_all_refresh_tokens(db, user.id)
        write_audit(
            db,
            request,
            action="auth.refresh_failed",
            actor_user_id=user.id,
            entity_id=user.id,
            details={"reason": "inactive"},
        )
        db.commit()
        raise AppError(403, "ACCOUNT_INACTIVE", "Account is inactive")

    role = get_role(db, user)
    if role is None:
        raise AppError(500, "INTERNAL_ERROR", "User role is not configured")

    refresh_limiter.hit(str(user.id))
    token.revoked_at = now
    result = _access_response(user, role.name, request, response, db)
    write_audit(
        db,
        request,
        action="auth.refresh",
        actor_user_id=user.id,
        entity_id=user.id,
        details={"role": role.name},
    )
    db.commit()
    return result


@router.post("/logout", status_code=204, summary="Log out and revoke refresh token")
def logout(
    request: Request,
    principal: CurrentPrincipal,
    db: DbSession,
) -> Response:
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_token:
        require_csrf(request)
        token = find_refresh_token(db, raw_token)
        if token is not None and token.user_id == principal.user.id:
            revoke_refresh_token(db, token)
        write_audit(
            db,
            request,
            action="auth.logout",
            actor_user_id=principal.user.id,
            entity_id=principal.user.id,
        )
        db.commit()

    response = Response(status_code=204)
    clear_auth_cookies(response, settings)
    return response


@router.get("/me", response_model=UserRead, summary="Current user")
def me(principal: CurrentPrincipal) -> UserRead:
    return user_to_read(principal.user, principal.role)


@router.patch("/me/password", status_code=204, summary="Change own password")
def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    principal: CurrentPrincipal,
    db: DbSession,
) -> Response:
    if not verify_password(payload.current_password, principal.user.password_hash):
        raise AppError(400, "INVALID_PASSWORD", "Current password is incorrect")

    principal.user.password_hash = hash_password(payload.new_password)
    revoke_all_refresh_tokens(db, principal.user.id)
    write_audit(
        db,
        request,
        action="auth.password_change",
        actor_user_id=principal.user.id,
        entity_id=principal.user.id,
    )
    db.commit()
    response = Response(status_code=204)
    clear_auth_cookies(response, settings)
    return response
