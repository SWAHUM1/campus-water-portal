import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from jose import jwt
from passlib.context import CryptContext

from app.core.config import Settings, get_settings

pwd_context = CryptContext(schemes=["argon2", "bcrypt"], deprecated="auto")
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128
DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$7917L0UoZSzFmDNmbC1FiA$"
    "sYdc9uPX88e+OZjGRciojaeaeS+OjvCwj3BR11qtRmU"
)


def validate_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_LENGTH} characters")
    if not password.strip():
        raise ValueError("Password must not be whitespace only")
    return password


def hash_password(password: str) -> str:
    validate_password(password)
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return pwd_context.verify(password, password_hash)
    except (TypeError, ValueError):
        return False


def password_fingerprint(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


def create_access_token(
    user_id: int,
    role: str,
    password_hash: str,
    *,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    active_settings = settings or get_settings()
    now = datetime.now(UTC)
    expires_at = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=active_settings.access_token_expire_minutes)
    )
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "pwd": password_fingerprint(password_hash),
        "iss": active_settings.jwt_issuer,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": secrets.token_hex(16),
    }
    return jwt.encode(payload, active_settings.jwt_secret_key, algorithm=active_settings.algorithm)


def decode_access_token(token: str, *, settings: Settings | None = None) -> dict:
    active_settings = settings or get_settings()
    return jwt.decode(
        token,
        active_settings.jwt_secret_key,
        algorithms=[active_settings.algorithm],
        issuer=active_settings.jwt_issuer,
        options={"require": ["exp", "iat", "sub", "type", "pwd", "iss"]},
    )


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)
