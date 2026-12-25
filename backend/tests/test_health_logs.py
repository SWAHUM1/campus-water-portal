from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models.health import HealthLog

PASSWORD = "correct-horse-battery-staple"


def _create_log(client, headers, asset_id, image_bytes, *, notes="Draft observation"):
    return client.post(
        "/api/v1/health-logs",
        headers=headers,
        data={"asset_id": str(asset_id), "notes": notes},
        files=[("photos", ("drain.jpg", image_bytes(), "image/jpeg"))],
    )


def test_draft_confirm_creates_ticket_and_is_idempotent(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    image_bytes,
):
    field = user_factory("LogField", password=PASSWORD, role_name="field_user")
    user_factory("LogAdmin", password=PASSWORD, role_name="admin")
    user_factory("LogViewer", password=PASSWORD)
    field_headers = login_headers("LogField", PASSWORD)
    admin_headers = login_headers("LogAdmin", PASSWORD)
    viewer_headers = login_headers("LogViewer", PASSWORD)
    asset = asset_factory(created_by=field.id)

    draft = _create_log(client, field_headers, asset.id, image_bytes)
    assert draft.status_code == 201, draft.text
    payload = draft.json()
    assert payload["review_status"] == "pending"
    assert payload["status"] is None
    assert payload["ai"]["status"] == "unavailable"
    assert payload["ai"]["needs_review"] is True
    assert len(payload["photos"]) == 1
    assert payload["photos"][0]["is_primary"] is True
    assert payload["photos"][0]["url"].startswith("https://storage.test/")
    assert fake_storage.objects

    pending_for_viewer = client.get(f"/api/v1/health-logs/{payload['id']}", headers=viewer_headers)
    assert pending_for_viewer.status_code == 404

    confirmed = client.patch(
        f"/api/v1/health-logs/{payload['id']}/confirm",
        headers=field_headers,
        json={"final_status": "blocked", "notes": "Debris after rain."},
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_payload = confirmed.json()
    assert confirmed_payload["review_status"] == "confirmed"
    assert confirmed_payload["status"] == "blocked"
    assert confirmed_payload["label_corrected"] is False
    assert confirmed_payload["ticket"] is not None
    ticket_id = confirmed_payload["ticket"]["id"]

    second = client.patch(
        f"/api/v1/health-logs/{payload['id']}/confirm",
        headers=field_headers,
        json={"final_status": "overflow"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ALREADY_CONFIRMED"

    viewer_list = client.get(
        "/api/v1/health-logs",
        headers=viewer_headers,
        params={"asset_id": asset.id},
    )
    assert viewer_list.status_code == 200
    assert viewer_list.json()["total"] == 1
    assert viewer_list.json()["items"][0]["id"] == payload["id"]

    history = client.get(
        f"/api/v1/assets/{asset.id}/health-logs",
        headers=viewer_headers,
    )
    assert history.status_code == 200
    assert history.json()["total"] == 1

    notifications = client.get("/api/v1/notifications", headers=admin_headers)
    assert notifications.status_code == 200
    assert any(item["ticket_id"] == ticket_id for item in notifications.json()["items"])

    audits = client.get(
        "/api/v1/audit-logs",
        headers=admin_headers,
        params={"action": "health_logs.confirm"},
    )
    assert audits.status_code == 200
    assert any(item["entity_id"] == str(payload["id"]) for item in audits.json()["items"])

    photo_id = payload["photos"][0]["id"]
    photo = client.get(f"/api/v1/photos/{photo_id}", headers=field_headers)
    assert photo.status_code == 200
    assert photo.json()["id"] == photo_id

    content = client.get(f"/api/v1/photos/{photo_id}/content", headers=field_headers)
    assert content.status_code == 200
    assert content.headers["content-type"].startswith("image/")


def test_large_photo_is_downscaled(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    image_bytes,
):
    field = user_factory("LogLargeField", password=PASSWORD, role_name="field_user")
    headers = login_headers("LogLargeField", PASSWORD)
    asset = asset_factory(created_by=field.id)

    response = client.post(
        "/api/v1/health-logs",
        headers=headers,
        data={"asset_id": str(asset.id)},
        files=[
            (
                "photos",
                ("large.jpg", image_bytes(size=(2600, 1200)), "image/jpeg"),
            )
        ],
    )
    assert response.status_code == 201, response.text
    photo = response.json()["photos"][0]
    assert photo["width"] == 2048
    assert photo["height"] < 1200
    assert fake_storage.objects


def test_failed_upload_leaves_no_health_log(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
):
    field = user_factory("BadUploadField", password=PASSWORD, role_name="field_user")
    headers = login_headers("BadUploadField", PASSWORD)
    asset = asset_factory(created_by=field.id)

    before = _count_logs(asset.id)
    response = client.post(
        "/api/v1/health-logs",
        headers=headers,
        data={"asset_id": str(asset.id)},
        files=[("photos", ("not-an-image.jpg", b"not an image", "image/jpeg"))],
    )
    assert response.status_code == 415
    assert _count_logs(asset.id) == before
    assert fake_storage.objects == {}


def test_reject_and_add_photo_require_owner(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    image_bytes,
):
    owner = user_factory("LogOwner", password=PASSWORD, role_name="field_user")
    user_factory("LogOther", password=PASSWORD, role_name="field_user")
    user_factory("LogRejectViewer", password=PASSWORD)
    owner_headers = login_headers("LogOwner", PASSWORD)
    other_headers = login_headers("LogOther", PASSWORD)
    viewer_headers = login_headers("LogRejectViewer", PASSWORD)
    asset = asset_factory(created_by=owner.id)

    forbidden_create = _create_log(client, viewer_headers, asset.id, image_bytes)
    assert forbidden_create.status_code == 403

    draft = _create_log(client, owner_headers, asset.id, image_bytes)
    assert draft.status_code == 201, draft.text
    log_id = draft.json()["id"]

    forbidden_confirm = client.patch(
        f"/api/v1/health-logs/{log_id}/confirm",
        headers=other_headers,
        json={"final_status": "clear"},
    )
    assert forbidden_confirm.status_code == 403

    added = client.post(
        f"/api/v1/health-logs/{log_id}/photos",
        headers=owner_headers,
        files=[
            (
                "photo",
                (
                    "second.png",
                    image_bytes(color=(90, 30, 160), image_format="PNG"),
                    "image/png",
                ),
            )
        ],
    )
    assert added.status_code == 201, added.text
    assert added.json()["is_primary"] is False

    photos = client.get(f"/api/v1/health-logs/{log_id}/photos", headers=viewer_headers)
    assert photos.status_code == 404

    rejected = client.patch(
        f"/api/v1/health-logs/{log_id}/reject",
        headers=owner_headers,
        json={"notes": "Blurred photo, retake required."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["review_status"] == "rejected"

    confirm_rejected = client.patch(
        f"/api/v1/health-logs/{log_id}/confirm",
        headers=owner_headers,
        json={"final_status": "clear"},
    )
    assert confirm_rejected.status_code == 409


def _count_logs(asset_id: int) -> int:
    with SessionLocal() as db:
        return (
            db.scalar(
                select(func.count()).select_from(HealthLog).where(HealthLog.asset_id == asset_id)
            )
            or 0
        )
