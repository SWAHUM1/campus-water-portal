import secrets

from starlette.requests import Request

from app.core.cookies import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.core.errors import AppError


def require_csrf(request: Request) -> None:
    cookie_value = request.cookies.get(CSRF_COOKIE_NAME)
    header_value = request.headers.get(CSRF_HEADER_NAME)
    if (
        not cookie_value
        or not header_value
        or not secrets.compare_digest(cookie_value, header_value)
    ):
        raise AppError(403, "CSRF_FAILED", "CSRF validation failed")
