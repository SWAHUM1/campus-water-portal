import pytest

PASSWORD = "correct-horse-battery-staple"

ADMIN_ONLY_GET = (
    "/api/v1/users",
    "/api/v1/audit-logs",
    "/api/v1/duplicates",
    "/api/v1/analytics/exports?dataset=assets&format=csv",
)

ADMIN_ONLY_POST = (
    "/api/v1/ai/reload",
    "/api/v1/risk/run",
    "/api/v1/weather/refresh",
    "/api/v1/duplicates/scan",
)

AUTHENTICATED_GET = (
    "/api/v1/assets",
    "/api/v1/assets/geojson",
    "/api/v1/health-logs",
    "/api/v1/tickets",
    "/api/v1/notifications",
    "/api/v1/analytics/summary",
    "/api/v1/ai/models",
    "/api/v1/risk/ranking",
    "/api/v1/risk/model",
    "/api/v1/asset-types",
    "/api/v1/campuses",
)

VIEWER_FORBIDDEN_WRITES = (
    ("post", "/api/v1/assets"),
    ("post", "/api/v1/health-logs"),
    ("post", "/api/v1/maintenance-records"),
)


@pytest.mark.parametrize("path", ADMIN_ONLY_GET)
def test_admin_only_reads_reject_non_admins(client, user_factory, login_headers, path):
    user_factory("MatrixViewer", password=PASSWORD, role_name="viewer")
    user_factory("MatrixField", password=PASSWORD, role_name="field_user")

    for username in ("MatrixViewer", "MatrixField"):
        response = client.get(path, headers=login_headers(username))
        assert response.status_code == 403, (username, path, response.text)
        assert response.json()["error"]["code"] == "ROLE_REQUIRED"


@pytest.mark.parametrize("path", ADMIN_ONLY_POST)
def test_admin_only_writes_reject_non_admins(client, user_factory, login_headers, path):
    user_factory("MatrixViewer", password=PASSWORD, role_name="viewer")
    user_factory("MatrixField", password=PASSWORD, role_name="field_user")

    for username in ("MatrixViewer", "MatrixField"):
        response = client.post(path, headers=login_headers(username), json={})
        assert response.status_code == 403, (username, path, response.text)
        assert response.json()["error"]["code"] == "ROLE_REQUIRED"


def test_admin_can_read_admin_only_resources(client, user_factory, login_headers):
    user_factory("MatrixAdmin", password=PASSWORD, role_name="admin")
    headers = login_headers("MatrixAdmin")

    for path in ADMIN_ONLY_GET:
        response = client.get(path, headers=headers)
        assert response.status_code == 200, (path, response.text)


@pytest.mark.parametrize("path", AUTHENTICATED_GET)
def test_viewer_can_read_shared_resources(client, user_factory, login_headers, path):
    user_factory("MatrixReader", password=PASSWORD, role_name="viewer")

    response = client.get(path, headers=login_headers("MatrixReader"))
    assert response.status_code == 200, (path, response.text)


@pytest.mark.parametrize("method,path", VIEWER_FORBIDDEN_WRITES)
def test_viewer_cannot_use_field_or_admin_writes(client, user_factory, login_headers, method, path):
    user_factory("MatrixWriter", password=PASSWORD, role_name="viewer")

    response = getattr(client, method)(path, headers=login_headers("MatrixWriter"), json={})
    assert response.status_code == 403, (path, response.text)
    assert response.json()["error"]["code"] == "ROLE_REQUIRED"


@pytest.mark.parametrize(
    "path",
    ("/api/v1/assets", "/api/v1/tickets", "/api/v1/analytics/summary"),
)
def test_unauthenticated_reads_are_rejected(client, path):
    response = client.get(path)

    assert response.status_code == 401


@pytest.mark.parametrize("path", ("/api/v1/ai/reload", "/api/v1/risk/run"))
def test_unauthenticated_admin_writes_are_rejected(client, path):
    response = client.post(path, json={})

    assert response.status_code == 401
