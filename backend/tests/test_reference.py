PASSWORD = "correct-horse-battery-staple"


def test_admin_can_create_and_update_campus(client, user_factory, login_headers):
    user_factory("CampusAdmin", password=PASSWORD, role_name="admin")
    headers = login_headers("CampusAdmin", PASSWORD)

    created = client.post(
        "/api/v1/campuses",
        headers=headers,
        json={
            "code": "MAIN",
            "name": "Main Campus",
            "description": "Administrator-provided campus",
            "boundary": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [77.58, 12.96],
                        [77.60, 12.96],
                        [77.60, 12.98],
                        [77.58, 12.98],
                        [77.58, 12.96],
                    ]
                ],
            },
            "center": {"latitude": 12.97, "longitude": 77.59},
            "default_zoom": 15,
        },
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["code"] == "MAIN"
    assert payload["boundary"]["type"] == "Polygon"
    assert payload["center"] == {"latitude": 12.97, "longitude": 77.59}
    assert payload["default_zoom"] == 15

    listed = client.get("/api/v1/campuses", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == payload["id"] for item in listed.json()["items"])

    updated = client.patch(
        f"/api/v1/campuses/{payload['id']}",
        headers=headers,
        json={"name": "Main Campus Updated", "is_active": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Main Campus Updated"
    assert updated.json()["is_active"] is False


def test_campus_create_requires_admin_and_valid_polygon(client, user_factory, login_headers):
    user_factory("CampusViewer", password=PASSWORD)
    viewer_headers = login_headers("CampusViewer", PASSWORD)

    forbidden = client.post(
        "/api/v1/campuses",
        headers=viewer_headers,
        json={"code": "VIEWER", "name": "Viewer Campus"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "ROLE_REQUIRED"

    user_factory("CampusAdminTwo", password=PASSWORD, role_name="admin")
    admin_headers = login_headers("CampusAdminTwo", PASSWORD)
    invalid = client.post(
        "/api/v1/campuses",
        headers=admin_headers,
        json={
            "code": "BADPOLY",
            "name": "Bad Polygon",
            "boundary": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [77.58, 12.96],
                        [77.60, 12.98],
                        [77.60, 12.96],
                        [77.58, 12.98],
                        [77.58, 12.96],
                    ]
                ],
            },
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


def test_admin_can_manage_asset_types(client, user_factory, login_headers):
    user_factory("TypeAdmin", password=PASSWORD, role_name="admin")
    user_factory("TypeViewer", password=PASSWORD)
    admin_headers = login_headers("TypeAdmin", PASSWORD)
    viewer_headers = login_headers("TypeViewer", PASSWORD)

    created = client.post(
        "/api/v1/asset-types",
        headers=admin_headers,
        json={"code": "sediment_trap", "name": "Sediment trap"},
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["code"] == "sediment_trap"

    duplicate = client.post(
        "/api/v1/asset-types",
        headers=admin_headers,
        json={"code": "sediment_trap", "name": "Duplicate"},
    )
    assert duplicate.status_code == 409

    listed = client.get("/api/v1/asset-types", headers=viewer_headers)
    assert listed.status_code == 200
    assert any(item["code"] == "sediment_trap" for item in listed.json()["items"])

    forbidden = client.post(
        "/api/v1/asset-types",
        headers=viewer_headers,
        json={"code": "viewer_type", "name": "Nope"},
    )
    assert forbidden.status_code == 403

    updated = client.patch(
        f"/api/v1/asset-types/{payload['id']}",
        headers=admin_headers,
        json={"name": "Sediment trap updated", "is_active": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Sediment trap updated"
    assert updated.json()["is_active"] is False
