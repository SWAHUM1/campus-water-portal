from datetime import UTC, datetime, timedelta

from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from app.db.session import SessionLocal
from app.models.enums import ReviewStatus
from app.models.health import HealthLog, Photo
from app.models.risk import WeatherDaily

PASSWORD = "correct-horse-battery-staple"


def _insert_log(asset, user_id, *, status="blocked", latitude=None, longitude=None, days_ago=1):
    with SessionLocal() as db:
        log = HealthLog(
            asset_id=asset.id,
            reported_by=user_id,
            observed_at=datetime.now(UTC) - timedelta(days=days_ago),
            location=from_shape(
                Point(
                    longitude if longitude is not None else 77.5946,
                    latitude if latitude is not None else 12.9716,
                ),
                srid=4326,
            ),
            location_accuracy_m=3.0,
            status=status,
            notes="Test observation",
            review_status=ReviewStatus.CONFIRMED.value,
            confirmed_by=user_id,
            confirmed_at=datetime.now(UTC),
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        db.expunge(log)
        return log


def _insert_photo(asset, user_id, log_id, phash, *, suffix):
    with SessionLocal() as db:
        photo = Photo(
            health_log_id=log_id,
            uploaded_by=user_id,
            bucket="campus-water-photos",
            storage_key=f"photos/test/{suffix}.jpg",
            original_filename=f"{suffix}.jpg",
            content_type="image/jpeg",
            size_bytes=100,
            sha256=f"{suffix:0>64}"[:64],
            phash=phash,
            width=320,
            height=240,
            is_primary=True,
            privacy_blurred=False,
        )
        db.add(photo)
        db.commit()
        db.refresh(photo)
        db.expunge(photo)
        return photo


def test_risk_run_ranking_and_features(
    client,
    user_factory,
    login_headers,
    campus_factory,
    asset_factory,
):
    user_factory("RiskAdmin", password=PASSWORD, role_name="admin")
    field = user_factory("RiskField", password=PASSWORD, role_name="field_user")
    user_factory("RiskViewer", password=PASSWORD)
    admin_headers = login_headers("RiskAdmin", PASSWORD)
    field_headers = login_headers("RiskField", PASSWORD)
    viewer_headers = login_headers("RiskViewer", PASSWORD)
    campus = campus_factory()
    asset = asset_factory(created_by=field.id, campus_id=campus.id)

    _insert_log(asset, field.id, status="blocked", days_ago=10)
    with SessionLocal() as db:
        today = datetime.now(UTC).date()
        db.add_all(
            [
                WeatherDaily(campus_id=campus.id, weather_date=today, rain_mm=20.0),
                WeatherDaily(
                    campus_id=campus.id,
                    weather_date=today - timedelta(days=1),
                    rain_mm=10.0,
                ),
                WeatherDaily(
                    campus_id=campus.id,
                    weather_date=today - timedelta(days=5),
                    rain_mm=30.0,
                ),
            ]
        )
        db.commit()

    forbidden = client.post("/api/v1/risk/run", headers=field_headers, json={})
    assert forbidden.status_code == 403

    run = client.post("/api/v1/risk/run", headers=admin_headers, json={})
    assert run.status_code == 200, run.text
    payload = run.json()
    assert payload["scored_assets"] == 1
    assert payload["model_version"] == "rules-v1"
    assert payload["source"] == "rules"

    ranking = client.get("/api/v1/risk/ranking", headers=viewer_headers)
    assert ranking.status_code == 200, ranking.text
    body = ranking.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["asset_id"] == asset.id
    assert 0.3 < item["risk"] <= 1.0
    assert item["risk_band"] in {"medium", "high"}
    assert item["top_factors"]["scoring_mode"] == "rules"
    assert item["top_factors"]["rain_3d_mm"] == 30.0
    assert item["features"]["provenance"]["source"] == "rules"
    assert item["features"]["provenance"]["data_quality"]["rain_3d_days_available"] == 2
    assert item["features"]["provenance"]["data_quality"]["missing_weather_data"] is True

    model = client.get("/api/v1/risk/model", headers=viewer_headers)
    assert model.status_code == 200
    assert model.json()["feature_names"][0] == "days_since_inspect"

    missing_campus = client.post(
        "/api/v1/risk/run",
        headers=admin_headers,
        json={"campus_id": 999999},
    )
    assert missing_campus.status_code == 404


def test_risk_features_use_sentinel_without_inspection(
    db_session,
    user_factory,
    campus_factory,
    asset_factory,
):
    from app.services.risk_scoring import build_asset_features

    field = user_factory("RiskSentinel", password=PASSWORD, role_name="field_user")
    campus = campus_factory()
    asset = asset_factory(created_by=field.id, campus_id=campus.id)
    features = build_asset_features(db_session, asset, as_of=datetime.now(UTC).date())
    assert features["days_since_inspect"] == 365.0
    assert features["blocked_count_90d"] == 0.0
    assert features["last_status_code"] == 0.0
    assert features["rain_3d_mm"] == 0.0


def test_hotspots_cluster_confirmed_problems(
    client,
    user_factory,
    login_headers,
    campus_factory,
    asset_factory,
):
    field = user_factory("HotspotField", password=PASSWORD, role_name="field_user")
    user_factory("HotspotViewer", password=PASSWORD)
    login_headers("HotspotField", PASSWORD)
    viewer_headers = login_headers("HotspotViewer", PASSWORD)
    campus = campus_factory()
    first = asset_factory(
        created_by=field.id,
        campus_id=campus.id,
        latitude=12.9716,
        longitude=77.5946,
    )
    second = asset_factory(
        created_by=field.id,
        campus_id=campus.id,
        latitude=12.97165,
        longitude=77.59465,
    )
    _insert_log(first, field.id, status="blocked", latitude=12.9716, longitude=77.5946)
    _insert_log(second, field.id, status="overflow", latitude=12.97165, longitude=77.59465)
    _insert_log(
        first,
        field.id,
        status="blocked",
        latitude=12.99,
        longitude=77.62,
        days_ago=2,
    )

    response = client.get(
        "/api/v1/analytics/hotspots",
        headers=viewer_headers,
        params={"campus_id": campus.id, "eps_m": 40, "min_samples": 2},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["event_count"] == 3
    assert body["total"] == 1
    hotspot = body["items"][0]
    assert hotspot["event_count"] == 2
    assert hotspot["asset_count"] == 2
    assert hotspot["blocked_count"] == 1
    assert hotspot["overflow_count"] == 1
    assert {asset["asset_id"] for asset in hotspot["assets"]} == {first.id, second.id}

    missing = client.get(
        "/api/v1/analytics/hotspots",
        headers=viewer_headers,
        params={"campus_id": 999999},
    )
    assert missing.status_code == 404


def test_duplicate_scan_and_review(
    client,
    user_factory,
    login_headers,
    campus_factory,
    asset_factory,
):
    user_factory("DupAdmin", password=PASSWORD, role_name="admin")
    field = user_factory("DupField", password=PASSWORD, role_name="field_user")
    user_factory("DupViewer", password=PASSWORD)
    admin_headers = login_headers("DupAdmin", PASSWORD)
    field_headers = login_headers("DupField", PASSWORD)
    viewer_headers = login_headers("DupViewer", PASSWORD)
    campus = campus_factory()
    first = asset_factory(
        created_by=field.id,
        campus_id=campus.id,
        latitude=12.9716,
        longitude=77.5946,
    )
    second = asset_factory(
        created_by=field.id,
        campus_id=campus.id,
        latitude=12.97161,
        longitude=77.59461,
    )
    first_log = _insert_log(first, field.id, status="clear")
    second_log = _insert_log(second, field.id, status="clear")
    _insert_photo(first, field.id, first_log.id, "0000000000000000", suffix=1)
    _insert_photo(second, field.id, second_log.id, "0000000000000001", suffix=2)

    forbidden = client.get("/api/v1/duplicates", headers=viewer_headers)
    assert forbidden.status_code == 403
    forbidden_scan = client.post("/api/v1/duplicates/scan", headers=field_headers, json={})
    assert forbidden_scan.status_code == 403

    scan = client.post("/api/v1/duplicates/scan", headers=admin_headers, json={})
    assert scan.status_code == 200, scan.text
    result = scan.json()
    assert result["scanned_photos"] == 2
    assert result["scanned_assets"] == 2
    assert result["new_photo_candidates"] == 1
    assert result["new_asset_candidates"] == 1

    listed = client.get("/api/v1/duplicates", headers=admin_headers)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total"] == 2
    photo_candidate = next(item for item in body["items"] if item["kind"] == "photo")
    asset_candidate = next(item for item in body["items"] if item["kind"] == "asset")
    assert photo_candidate["photo_a"] is not None
    assert photo_candidate["photo_b"] is not None
    assert asset_candidate["asset_a"]["id"] in {first.id, second.id}

    reviewed = client.patch(
        f"/api/v1/duplicates/{photo_candidate['id']}",
        headers=admin_headers,
        json={"status": "dismissed", "note": "Different angles, not duplicates."},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "dismissed"
    assert reviewed.json()["details"]["review_note"].startswith("Different angles")

    again = client.patch(
        f"/api/v1/duplicates/{photo_candidate['id']}",
        headers=admin_headers,
        json={"status": "confirmed"},
    )
    assert again.status_code == 409

    dismissed = client.get(
        "/api/v1/duplicates",
        headers=admin_headers,
        params={"status": "dismissed"},
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["total"] == 1

    still_pending = client.get("/api/v1/duplicates", headers=admin_headers)
    assert still_pending.json()["total"] == 1
    assert still_pending.json()["items"][0]["kind"] == "asset"
