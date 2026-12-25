PASSWORD = "correct-horse-battery-staple"


def _asset_type_id(client, headers):
    response = client.get("/api/v1/asset-types", headers=headers)
    assert response.status_code == 200
    return next(
        item["id"] for item in response.json()["items"] if item["code"] == "stormwater_drain"
    )


def test_asset_create_filter_geojson_and_permissions(
    client,
    user_factory,
    login_headers,
    campus_factory,
):
    campus = campus_factory()
    user_factory("AssetField", password=PASSWORD, role_name="field_user")
    user_factory("AssetOtherField", password=PASSWORD, role_name="field_user")
    user_factory("AssetAdmin", password=PASSWORD, role_name="admin")
    user_factory("AssetViewer", password=PASSWORD)
    field_headers = login_headers("AssetField", PASSWORD)
    other_headers = login_headers("AssetOtherField", PASSWORD)
    admin_headers = login_headers("AssetAdmin", PASSWORD)
    viewer_headers = login_headers("AssetViewer", PASSWORD)
    asset_type_id = _asset_type_id(client, field_headers)

    payload = {
        "asset_code": "drn-test-001",
        "name": "Test stormwater drain",
        "asset_type_id": asset_type_id,
        "campus_id": campus.id,
        "description": "Near the test path",
        "latitude": 12.97161,
        "longitude": 77.59462,
        "location_accuracy_m": 4.2,
    }
    created = client.post("/api/v1/assets", headers=field_headers, json=payload)
    assert created.status_code == 201, created.text
    asset = created.json()
    assert asset["asset_code"] == "DRN-TEST-001"
    assert asset["location"] == {"latitude": 12.97161, "longitude": 77.59462}
    assert asset["created_by_username"] == "AssetField"
    assert asset["is_active"] is True

    duplicate = client.post(
        "/api/v1/assets",
        headers=field_headers,
        json={**payload, "asset_code": "drn-test-001"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "DUPLICATE_RESOURCE"

    viewer_create = client.post(
        "/api/v1/assets",
        headers=viewer_headers,
        json={**payload, "asset_code": "DRN-VIEWER"},
    )
    assert viewer_create.status_code == 403
    assert viewer_create.json()["error"]["code"] == "ROLE_REQUIRED"

    other_edit = client.patch(
        f"/api/v1/assets/{asset['id']}",
        headers=other_headers,
        json={"name": "Hijacked"},
    )
    assert other_edit.status_code == 403

    edited = client.patch(
        f"/api/v1/assets/{asset['id']}",
        headers=field_headers,
        json={"name": "Updated drain", "location_accuracy_m": 2.5},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["name"] == "Updated drain"
    assert edited.json()["location_accuracy_m"] == 2.5

    filtered = client.get(
        "/api/v1/assets",
        headers=viewer_headers,
        params={"q": "updated", "campus_id": campus.id},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1

    bbox = client.get(
        "/api/v1/assets",
        headers=viewer_headers,
        params={"bbox": "77.59,12.97,77.60,12.98"},
    )
    assert bbox.status_code == 200
    assert any(item["id"] == asset["id"] for item in bbox.json()["items"])

    geojson = client.get("/api/v1/assets/geojson", headers=viewer_headers)
    assert geojson.status_code == 200
    feature = next(
        item for item in geojson.json()["features"] if item["properties"]["asset_id"] == asset["id"]
    )
    assert feature["geometry"]["type"] == "Point"

    deactivated = client.delete(f"/api/v1/assets/{asset['id']}", headers=admin_headers)
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False

    inactive = client.get(
        "/api/v1/assets",
        headers=viewer_headers,
        params={"is_active": "false"},
    )
    assert any(item["id"] == asset["id"] for item in inactive.json()["items"])


def test_asset_validation_and_not_found(client, user_factory, login_headers, campus_factory):
    campus = campus_factory()
    user_factory("AssetValidateField", password=PASSWORD, role_name="field_user")
    headers = login_headers("AssetValidateField", PASSWORD)
    asset_type_id = _asset_type_id(client, headers)

    invalid = client.post(
        "/api/v1/assets",
        headers=headers,
        json={
            "asset_code": "DRN-BAD",
            "name": "Bad",
            "asset_type_id": asset_type_id,
            "campus_id": campus.id,
            "latitude": 120,
            "longitude": 77.59,
        },
    )
    assert invalid.status_code == 422

    missing = client.get("/api/v1/assets/999999", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"
