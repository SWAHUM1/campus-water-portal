PASSWORD = "correct-horse-battery-staple"


def _confirmed_ticket(client, headers, asset_id, image_bytes, notes="Blocked drain"):
    draft = client.post(
        "/api/v1/health-logs",
        headers=headers,
        data={"asset_id": str(asset_id), "notes": notes},
        files=[("photos", ("blocked.jpg", image_bytes(), "image/jpeg"))],
    )
    assert draft.status_code == 201, draft.text
    confirmed = client.patch(
        f"/api/v1/health-logs/{draft.json()['id']}/confirm",
        headers=headers,
        json={"final_status": "blocked"},
    )
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()["ticket"]


def test_maintenance_create_list_edit_permissions(
    client,
    user_factory,
    login_headers,
    asset_factory,
):
    field = user_factory("MaintField", password=PASSWORD, role_name="field_user")
    user_factory("MaintOther", password=PASSWORD, role_name="field_user")
    user_factory("MaintAdmin", password=PASSWORD, role_name="admin")
    user_factory("MaintViewer", password=PASSWORD)
    field_headers = login_headers("MaintField", PASSWORD)
    other_headers = login_headers("MaintOther", PASSWORD)
    admin_headers = login_headers("MaintAdmin", PASSWORD)
    viewer_headers = login_headers("MaintViewer", PASSWORD)
    asset = asset_factory(created_by=field.id)

    forbidden = client.post(
        "/api/v1/maintenance-records",
        headers=viewer_headers,
        json={"asset_id": asset.id, "activity_type": "inspection"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "ROLE_REQUIRED"

    created = client.post(
        "/api/v1/maintenance-records",
        headers=field_headers,
        json={
            "asset_id": asset.id,
            "activity_type": "debris_removal",
            "description": "Removed leaves and plastic.",
        },
    )
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["asset_id"] == asset.id
    assert record["performed_by"] == field.id
    assert record["activity_type"] == "debris_removal"

    listed = client.get(
        "/api/v1/maintenance-records",
        headers=viewer_headers,
        params={"asset_id": asset.id},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    detail = client.get(
        f"/api/v1/maintenance-records/{record['id']}",
        headers=viewer_headers,
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == record["id"]

    other_edit = client.patch(
        f"/api/v1/maintenance-records/{record['id']}",
        headers=other_headers,
        json={"description": "Hijacked"},
    )
    assert other_edit.status_code == 403

    owner_edit = client.patch(
        f"/api/v1/maintenance-records/{record['id']}",
        headers=field_headers,
        json={"description": "Cleared the grate."},
    )
    assert owner_edit.status_code == 200, owner_edit.text
    assert owner_edit.json()["description"] == "Cleared the grate."

    admin_edit = client.patch(
        f"/api/v1/maintenance-records/{record['id']}",
        headers=admin_headers,
        json={"activity_type": "inspection"},
    )
    assert admin_edit.status_code == 200, admin_edit.text
    assert admin_edit.json()["activity_type"] == "inspection"

    missing = client.get("/api/v1/maintenance-records/999999", headers=viewer_headers)
    assert missing.status_code == 404


def test_notifications_and_audit_access(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    image_bytes,
):
    reporter = user_factory("NotifyReporter", password=PASSWORD, role_name="field_user")
    user_factory("NotifyAdmin", password=PASSWORD, role_name="admin")
    user_factory("NotifyViewer", password=PASSWORD)
    reporter_headers = login_headers("NotifyReporter", PASSWORD)
    admin_headers = login_headers("NotifyAdmin", PASSWORD)
    viewer_headers = login_headers("NotifyViewer", PASSWORD)
    asset = asset_factory(created_by=reporter.id)

    first_ticket = _confirmed_ticket(client, reporter_headers, asset.id, image_bytes)
    second_ticket = _confirmed_ticket(
        client,
        reporter_headers,
        asset.id,
        image_bytes,
        notes="Second blocked drain",
    )

    notifications = client.get("/api/v1/notifications", headers=admin_headers)
    assert notifications.status_code == 200
    items = notifications.json()["items"]
    assert any(item["ticket_id"] == first_ticket["id"] for item in items)
    assert any(item["ticket_id"] == second_ticket["id"] for item in items)

    unread = client.get(
        "/api/v1/notifications",
        headers=admin_headers,
        params={"unread_only": "true"},
    )
    assert unread.status_code == 200
    assert unread.json()["total"] >= 2
    notification_id = unread.json()["items"][0]["id"]

    wrong_user = client.patch(
        f"/api/v1/notifications/{notification_id}/read",
        headers=reporter_headers,
    )
    assert wrong_user.status_code == 404

    read_one = client.patch(
        f"/api/v1/notifications/{notification_id}/read",
        headers=admin_headers,
    )
    assert read_one.status_code == 200, read_one.text
    assert read_one.json()["read_at"] is not None

    unread_after = client.get(
        "/api/v1/notifications",
        headers=admin_headers,
        params={"unread_only": "true"},
    )
    assert all(item["id"] != notification_id for item in unread_after.json()["items"])

    read_all = client.patch("/api/v1/notifications/read-all", headers=admin_headers)
    assert read_all.status_code == 200
    assert read_all.json()["updated"] >= 1

    audits = client.get(
        "/api/v1/audit-logs",
        headers=admin_headers,
        params={"action": "health_logs.confirm", "entity_type": "health_log"},
    )
    assert audits.status_code == 200
    assert audits.json()["total"] >= 2

    forbidden_audit = client.get("/api/v1/audit-logs", headers=viewer_headers)
    assert forbidden_audit.status_code == 403
    assert forbidden_audit.json()["error"]["code"] == "ROLE_REQUIRED"
