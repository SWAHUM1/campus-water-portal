from datetime import timedelta

from sqlalchemy import select

from app.core.cookies import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, REFRESH_COOKIE_NAME
from app.core.security import create_access_token, verify_password
from app.db.session import SessionLocal
from app.models.auth import RefreshToken, User
from app.models.operations import AuditLog
from app.services.auth import find_refresh_token

PASSWORD = "correct-horse-battery-staple"
NEW_PASSWORD = "another-secure-password"


def test_register_creates_viewer_without_exposing_password(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "  NewViewer  ", "password": PASSWORD},
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["username"] == "NewViewer"
    assert payload["role"] == "viewer"
    assert payload["is_active"] is True
    assert "password" not in payload

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "NewViewer"))
        assert user is not None
        assert user.password_hash != PASSWORD
        assert verify_password(PASSWORD, user.password_hash)


def test_register_rejects_duplicate_username_case_insensitively(client, user_factory):
    user_factory("ExistingViewer")

    response = client.post(
        "/api/v1/auth/register",
        json={"username": "existingviewer", "password": PASSWORD},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_RESOURCE"


def test_register_can_be_disabled(client, monkeypatch):
    from app.api.v1 import auth as auth_module

    monkeypatch.setattr(
        auth_module,
        "settings",
        auth_module.settings.model_copy(update={"allow_self_registration": False}),
    )

    response = client.post(
        "/api/v1/auth/register",
        json={"username": "DisabledViewer", "password": PASSWORD},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REGISTRATION_DISABLED"


def test_register_is_rate_limited(client):
    for index in range(5):
        response = client.post(
            "/api/v1/auth/register",
            json={"username": f"RateViewer{index}", "password": PASSWORD},
        )
        assert response.status_code == 201, response.text

    limited = client.post(
        "/api/v1/auth/register",
        json={"username": "RateViewerBlocked", "password": PASSWORD},
    )

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert int(limited.headers["Retry-After"]) >= 1


def test_login_sets_secure_session_cookies_and_returns_access_token(client, user_factory):
    user_factory("LoginViewer", password=PASSWORD)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "loginviewer", "password": PASSWORD},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["expires_in"] == 1800
    assert payload["user"]["username"] == "LoginViewer"
    assert payload["user"]["role"] == "viewer"
    assert "refresh_token" not in payload
    assert "csrf_token" not in payload

    set_cookie_headers = response.headers.get_list("set-cookie")
    refresh_header = next(
        header for header in set_cookie_headers if header.startswith(f"{REFRESH_COOKIE_NAME}=")
    )
    assert "HttpOnly" in refresh_header
    assert "Path=/api/v1/auth" in refresh_header
    assert "SameSite=lax" in refresh_header
    assert client.cookies.get(REFRESH_COOKIE_NAME)
    assert client.cookies.get(CSRF_COOKIE_NAME)

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["username"] == "LoginViewer"


def test_login_rejects_invalid_credentials(client, user_factory):
    user_factory("WrongPasswordViewer", password=PASSWORD)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "WrongPasswordViewer", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert client.cookies.get(REFRESH_COOKIE_NAME) is None


def test_login_rejects_inactive_user(client, user_factory):
    user_factory("InactiveViewer", password=PASSWORD, is_active=False)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "InactiveViewer", "password": PASSWORD},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_failed_logins_are_rate_limited_and_audited_without_passwords(client, user_factory):
    user_factory("RateLoginViewer", password=PASSWORD)

    for _ in range(5):
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "RateLoginViewer", "password": "wrong-password"},
        )
        assert response.status_code == 401

    limited = client.post(
        "/api/v1/auth/login",
        json={"username": "RateLoginViewer", "password": PASSWORD},
    )

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert limited.headers["Retry-After"]

    with SessionLocal() as db:
        audits = list(
            db.scalars(select(AuditLog).where(AuditLog.action == "auth.login_failed")).all()
        )
    assert len(audits) >= 6
    for audit in audits:
        assert "wrong-password" not in str(audit.details)
        assert PASSWORD not in str(audit.details)


def test_access_token_authentication_failures(client, user_factory):
    user = user_factory("TokenViewer")

    missing = client.get("/api/v1/auth/me")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "TOKEN_MISSING"

    invalid = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert invalid.status_code == 401
    assert invalid.json()["error"]["code"] == "TOKEN_INVALID"

    expired_token = create_access_token(
        user.id, "viewer", user.password_hash, expires_delta=timedelta(seconds=-1)
    )
    expired = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "TOKEN_EXPIRED"

    inactive = user_factory("InactiveTokenViewer", is_active=False)
    inactive_token = create_access_token(inactive.id, "viewer", inactive.password_hash)
    blocked = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {inactive_token}"})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_refresh_requires_csrf(client, user_factory):
    user_factory("CsrfViewer", password=PASSWORD)
    client.post(
        "/api/v1/auth/login",
        json={"username": "CsrfViewer", "password": PASSWORD},
    )

    missing = client.post("/api/v1/auth/refresh")
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "CSRF_FAILED"

    mismatched = client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: "wrong-token"})
    assert mismatched.status_code == 403
    assert mismatched.json()["error"]["code"] == "CSRF_FAILED"


def test_refresh_rotates_and_revokes_old_token(client, user_factory):
    user_factory("RotateViewer", password=PASSWORD)
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "RotateViewer", "password": PASSWORD},
    )
    assert login.status_code == 200
    old_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    csrf = client.cookies.get(CSRF_COOKIE_NAME)

    response = client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: csrf})

    assert response.status_code == 200, response.text
    new_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    assert new_refresh and new_refresh != old_refresh
    assert response.json()["access_token"]

    with SessionLocal() as db:
        old_row = find_refresh_token(db, old_refresh)
        assert old_row is not None
        assert old_row.revoked_at is not None


def test_reusing_refresh_token_revokes_all_sessions(client, user_factory):
    user = user_factory("ReuseViewer", password=PASSWORD)
    client.post(
        "/api/v1/auth/login",
        json={"username": "ReuseViewer", "password": PASSWORD},
    )
    old_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    refreshed = client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: csrf})
    assert refreshed.status_code == 200

    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    client.cookies.clear()
    client.cookies.set(
        REFRESH_COOKIE_NAME,
        old_refresh,
        path="/api/v1/auth",
    )
    client.cookies.set(CSRF_COOKIE_NAME, csrf, path="/")
    reuse = client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: csrf})

    assert reuse.status_code == 401
    assert reuse.json()["error"]["code"] == "TOKEN_INVALID"

    with SessionLocal() as db:
        active_tokens = db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
            )
        ).all()
        reuse_audit = db.scalars(
            select(AuditLog).where(AuditLog.action == "auth.refresh_reuse")
        ).all()
    assert not active_tokens
    assert reuse_audit


def test_logout_revokes_refresh_token_and_clears_cookies(client, user_factory):
    user_factory("LogoutViewer", password=PASSWORD)
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "LogoutViewer", "password": PASSWORD},
    )
    access_token = login.json()["access_token"]
    refresh_token = client.cookies.get(REFRESH_COOKIE_NAME)
    csrf = client.cookies.get(CSRF_COOKIE_NAME)

    response = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access_token}",
            CSRF_HEADER_NAME: csrf,
        },
    )

    assert response.status_code == 204
    assert client.cookies.get(REFRESH_COOKIE_NAME) is None
    assert client.cookies.get(CSRF_COOKIE_NAME) is None

    with SessionLocal() as db:
        row = find_refresh_token(db, refresh_token)
        assert row is not None
        assert row.revoked_at is not None


def test_logout_requires_csrf_when_refresh_cookie_exists(client, user_factory):
    user_factory("LogoutCsrfViewer", password=PASSWORD)
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "LogoutCsrfViewer", "password": PASSWORD},
    )

    response = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_password_change_revokes_sessions_and_updates_password(client, user_factory):
    user_factory("PasswordViewer", password=PASSWORD)
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "PasswordViewer", "password": PASSWORD},
    )
    access_token = login.json()["access_token"]
    refresh_token = client.cookies.get(REFRESH_COOKIE_NAME)

    response = client.patch(
        "/api/v1/auth/me/password",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 204
    with SessionLocal() as db:
        row = find_refresh_token(db, refresh_token)
        assert row is not None
        assert row.revoked_at is not None

    stale_access = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert stale_access.status_code == 401
    assert stale_access.json()["error"]["code"] == "TOKEN_INVALID"

    old_login = client.post(
        "/api/v1/auth/login",
        json={"username": "PasswordViewer", "password": PASSWORD},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/v1/auth/login",
        json={"username": "PasswordViewer", "password": NEW_PASSWORD},
    )
    assert new_login.status_code == 200


def test_password_change_rejects_wrong_current_password(client, user_factory):
    user_factory("WrongCurrentViewer", password=PASSWORD)
    headers = client.post(
        "/api/v1/auth/login",
        json={"username": "WrongCurrentViewer", "password": PASSWORD},
    )
    access_token = headers.json()["access_token"]

    response = client.patch(
        "/api/v1/auth/me/password",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"current_password": "wrong-password", "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PASSWORD"


def test_refresh_is_rate_limited(client, user_factory):
    user_factory("RefreshRateViewer", password=PASSWORD)
    client.post(
        "/api/v1/auth/login",
        json={"username": "RefreshRateViewer", "password": PASSWORD},
    )

    for _ in range(30):
        csrf = client.cookies.get(CSRF_COOKIE_NAME)
        response = client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: csrf})
        assert response.status_code == 200, response.text

    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    limited = client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: csrf})

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"


def test_audit_does_not_store_raw_tokens(client, user_factory):
    user_factory("AuditTokenViewer", password=PASSWORD)
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "AuditTokenViewer", "password": PASSWORD},
    )
    access_token = login.json()["access_token"]
    refresh_token = client.cookies.get(REFRESH_COOKIE_NAME)
    csrf = client.cookies.get(CSRF_COOKIE_NAME)

    client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access_token}",
            CSRF_HEADER_NAME: csrf,
        },
    )

    with SessionLocal() as db:
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "auth.logout"))
    assert audit is not None
    serialized = str(audit.details)
    assert access_token not in serialized
    assert refresh_token not in serialized
    assert PASSWORD not in serialized


def test_registration_uses_argon2_hash(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "ArgonViewer", "password": PASSWORD},
    )
    assert response.status_code == 201

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "ArgonViewer"))
    assert user is not None
    assert user.password_hash.startswith("$argon2")
    assert verify_password(PASSWORD, user.password_hash)
