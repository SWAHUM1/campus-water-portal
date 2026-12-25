from fastapi.testclient import TestClient

from app.core.cookies import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.main import app

PASSWORD = "correct-horse-battery-staple"
NEW_PASSWORD = "another-secure-password"


def test_admin_can_create_list_and_get_users(client, user_factory, login_headers):
    user_factory("UserAdmin", password=PASSWORD, role_name="admin")
    headers = login_headers("UserAdmin", PASSWORD)

    created = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "CreatedFieldUser",
            "password": PASSWORD,
            "role": "field_user",
        },
    )
    assert created.status_code == 201, created.text
    created_payload = created.json()
    assert created_payload["username"] == "CreatedFieldUser"
    assert created_payload["role"] == "field_user"
    assert "password" not in created_payload

    listed = client.get(
        "/api/v1/users", headers=headers, params={"q": "createdfield", "role": "field_user"}
    )
    assert listed.status_code == 200
    listed_payload = listed.json()
    assert listed_payload["total"] == 1
    assert listed_payload["items"][0]["username"] == "CreatedFieldUser"

    detail = client.get(f"/api/v1/users/{created_payload['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["role"] == "field_user"


def test_only_admin_can_manage_users(client, user_factory, login_headers):
    user_factory("ViewerNoAdmin", password=PASSWORD)
    user_factory("FieldNoAdmin", password=PASSWORD, role_name="field_user")

    viewer_headers = login_headers("ViewerNoAdmin", PASSWORD)
    field_headers = login_headers("FieldNoAdmin", PASSWORD)

    for headers in (viewer_headers, field_headers):
        response = client.get("/api/v1/users", headers=headers)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "ROLE_REQUIRED"


def test_admin_can_change_role_and_status(client, user_factory, login_headers):
    user_factory("RoleAdmin", password=PASSWORD, role_name="admin")
    target = user_factory("RoleTarget", password=PASSWORD)
    headers = login_headers("RoleAdmin", PASSWORD)

    role_change = client.patch(
        f"/api/v1/users/{target.id}/role",
        headers=headers,
        json={"role": "field_user"},
    )
    assert role_change.status_code == 200
    assert role_change.json()["role"] == "field_user"

    status_change = client.patch(
        f"/api/v1/users/{target.id}/status",
        headers=headers,
        json={"is_active": False},
    )
    assert status_change.status_code == 200
    assert status_change.json()["is_active"] is False

    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"username": "RoleTarget", "password": PASSWORD},
    )
    assert blocked_login.status_code == 403
    assert blocked_login.json()["error"]["code"] == "ACCOUNT_INACTIVE"

    reactivated = client.patch(
        f"/api/v1/users/{target.id}/status",
        headers=headers,
        json={"is_active": True},
    )
    assert reactivated.status_code == 200
    assert reactivated.json()["is_active"] is True


def test_admin_cannot_deactivate_or_demote_self(client, user_factory, login_headers):
    user = user_factory("SelfAdmin", password=PASSWORD, role_name="admin")
    headers = login_headers("SelfAdmin", PASSWORD)

    deactivate = client.patch(
        f"/api/v1/users/{user.id}/status",
        headers=headers,
        json={"is_active": False},
    )
    assert deactivate.status_code == 400
    assert deactivate.json()["error"]["code"] == "INVALID_STATE"

    demote = client.patch(
        f"/api/v1/users/{user.id}/role",
        headers=headers,
        json={"role": "viewer"},
    )
    assert demote.status_code == 400
    assert demote.json()["error"]["code"] == "INVALID_STATE"


def test_admin_update_requires_a_change(client, user_factory, login_headers):
    user_factory("UpdateAdmin", password=PASSWORD, role_name="admin")
    target = user_factory("UpdateTarget", password=PASSWORD)
    headers = login_headers("UpdateAdmin", PASSWORD)

    response = client.patch(f"/api/v1/users/{target.id}", headers=headers, json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_admin_create_rejects_duplicate_username(client, user_factory, login_headers):
    user_factory("DuplicateAdmin", password=PASSWORD, role_name="admin")
    user_factory("DuplicateTarget", password=PASSWORD)
    headers = login_headers("DuplicateAdmin", PASSWORD)

    response = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "duplicatetarget",
            "password": PASSWORD,
            "role": "viewer",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_RESOURCE"


def test_deactivated_user_access_token_is_rejected(client, user_factory, login_headers):
    user_factory("DeactivateAdmin", password=PASSWORD, role_name="admin")
    target = user_factory("DeactivateTarget", password=PASSWORD)
    admin_headers = login_headers("DeactivateAdmin", PASSWORD)
    user_headers = login_headers("DeactivateTarget", PASSWORD)

    response = client.patch(
        f"/api/v1/users/{target.id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert response.status_code == 200

    me = client.get("/api/v1/auth/me", headers=user_headers)
    assert me.status_code == 403
    assert me.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_admin_password_reset_revokes_refresh_tokens(client, user_factory, login_headers):
    user_factory("ResetAdmin", password=PASSWORD, role_name="admin")
    target = user_factory("ResetTarget", password=PASSWORD)
    admin_headers = login_headers("ResetAdmin", PASSWORD)

    with TestClient(app) as user_client:
        login = user_client.post(
            "/api/v1/auth/login",
            json={"username": "ResetTarget", "password": PASSWORD},
        )
        assert login.status_code == 200
        user_access_token = login.json()["access_token"]
        csrf = user_client.cookies.get(CSRF_COOKIE_NAME)

        reset = client.post(
            f"/api/v1/users/{target.id}/reset-password",
            headers=admin_headers,
            json={"new_password": NEW_PASSWORD},
        )
        assert reset.status_code == 204

        refresh = user_client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: csrf})
        assert refresh.status_code == 401

        stale_access = user_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {user_access_token}"},
        )
        assert stale_access.status_code == 401

    old_login = client.post(
        "/api/v1/auth/login",
        json={"username": "ResetTarget", "password": PASSWORD},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/v1/auth/login",
        json={"username": "ResetTarget", "password": NEW_PASSWORD},
    )
    assert new_login.status_code == 200


def test_admin_user_not_found(client, user_factory, login_headers):
    user_factory("NotFoundAdmin", password=PASSWORD, role_name="admin")
    headers = login_headers("NotFoundAdmin", PASSWORD)

    response = client.get("/api/v1/users/999999", headers=headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_admin_actions_are_audited_without_secrets(client, user_factory, login_headers):
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models.operations import AuditLog

    user_factory("AuditAdmin", password=PASSWORD, role_name="admin")
    headers = login_headers("AuditAdmin", PASSWORD)

    created = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "AuditCreatedUser",
            "password": PASSWORD,
            "role": "viewer",
        },
    )
    assert created.status_code == 201
    target_id = created.json()["id"]

    assert (
        client.patch(
            f"/api/v1/users/{target_id}/role",
            headers=headers,
            json={"role": "field_user"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/users/{target_id}/status",
            headers=headers,
            json={"is_active": False},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/users/{target_id}/reset-password",
            headers=headers,
            json={"new_password": NEW_PASSWORD},
        ).status_code
        == 204
    )

    with SessionLocal() as db:
        audits = list(
            db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(
                        [
                            "users.create",
                            "users.role_update",
                            "users.status_update",
                            "users.password_reset",
                        ]
                    )
                )
            ).all()
        )

    assert {audit.action for audit in audits} == {
        "users.create",
        "users.role_update",
        "users.status_update",
        "users.password_reset",
    }
    for audit in audits:
        assert PASSWORD not in str(audit.details)
        assert NEW_PASSWORD not in str(audit.details)
