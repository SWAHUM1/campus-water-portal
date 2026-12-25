from datetime import UTC, datetime, timedelta

import httpx
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from app.db.session import SessionLocal
from app.models.enums import ReviewStatus
from app.models.health import HealthLog
from app.models.tickets import Ticket

PASSWORD = "correct-horse-battery-staple"


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self.payload = payload or {}
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("upstream failed", request=None, response=None)

    def json(self):
        return self.payload


class FakeClient:
    payload = None
    error = None

    def __init__(self, *args, **kwargs):
        pass

    def get(self, url, params=None):
        if self.error is not None:
            raise self.error
        return FakeResponse(self.payload)

    def close(self):
        pass


def _weather_payload(today):
    return {
        "daily": {
            "time": [
                (today - timedelta(days=1)).isoformat(),
                today.isoformat(),
                (today + timedelta(days=1)).isoformat(),
            ],
            "precipitation_sum": [1.5, 2.5, 3.5],
        }
    }


def _insert_log(asset, user_id, *, status="blocked", ai_label=None, days_ago=1):
    now = datetime.now(UTC)
    with SessionLocal() as db:
        log = HealthLog(
            asset_id=asset.id,
            reported_by=user_id,
            observed_at=now - timedelta(days=days_ago),
            created_at=now - timedelta(days=days_ago) + timedelta(minutes=15),
            location=from_shape(Point(77.5946, 12.9716), srid=4326),
            location_accuracy_m=3.0,
            status=status,
            notes="Analytics fixture",
            ai_label=ai_label,
            ai_conf=0.8 if ai_label else None,
            model_version="fixture-v1" if ai_label else None,
            label_corrected=bool(ai_label and ai_label != status),
            review_status=ReviewStatus.CONFIRMED.value,
            confirmed_by=user_id,
            confirmed_at=now,
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        db.expunge(log)
        return log


def _insert_ticket(asset, log, user_id, *, acknowledged_minutes=10, resolved_minutes=60):
    now = datetime.now(UTC)
    with SessionLocal() as db:
        ticket = Ticket(
            ticket_number=f"CWP-TEST-{log.id}",
            health_log_id=log.id,
            asset_id=asset.id,
            title="Test ticket",
            status="resolved",
            priority="high",
            created_by=user_id,
            created_at=now - timedelta(hours=2),
            acknowledged_at=now - timedelta(hours=2) + timedelta(minutes=acknowledged_minutes),
            resolved_at=now - timedelta(hours=2) + timedelta(minutes=resolved_minutes),
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        db.expunge(ticket)
        return ticket


def test_weather_refresh_current_history_and_failure_retains_data(
    client,
    user_factory,
    login_headers,
    campus_factory,
    monkeypatch,
):
    admin = user_factory("WeatherAdmin", password=PASSWORD, role_name="admin")
    user_factory("WeatherField", password=PASSWORD, role_name="field_user")
    user_factory("WeatherViewer", password=PASSWORD)
    admin_headers = login_headers("WeatherAdmin", PASSWORD)
    field_headers = login_headers("WeatherField", PASSWORD)
    viewer_headers = login_headers("WeatherViewer", PASSWORD)
    campus = campus_factory()
    today = datetime.now(UTC).date()
    FakeClient.payload = _weather_payload(today)
    FakeClient.error = None
    monkeypatch.setattr("app.services.weather.httpx.Client", FakeClient)

    forbidden = client.post("/api/v1/weather/refresh", headers=field_headers, json={})
    assert forbidden.status_code == 403

    refreshed = client.post(
        "/api/v1/weather/refresh",
        headers=admin_headers,
        json={"campus_id": campus.id},
    )
    assert refreshed.status_code == 200, refreshed.text
    body = refreshed.json()
    assert body["refreshed"][0]["campus_id"] == campus.id
    assert body["refreshed"][0]["days_upserted"] == 3
    assert body["errors"] == []

    current = client.get(
        "/api/v1/weather/current",
        headers=viewer_headers,
        params={"campus_id": campus.id},
    )
    assert current.status_code == 200, current.text
    current_body = current.json()
    assert current_body["status"] == "ok"
    assert current_body["stale"] is False
    assert current_body["rain_mm"] == 3.5
    assert current_body["forecast_rain_48h"] == 6.0
    assert "Open-Meteo" in current_body["attribution"]

    history = client.get(
        "/api/v1/weather/history",
        headers=viewer_headers,
        params={"campus_id": campus.id, "days": 7},
    )
    assert history.status_code == 200, history.text
    assert len(history.json()["items"]) == 3

    FakeClient.error = httpx.ConnectError("offline")
    failed = client.post(
        "/api/v1/weather/refresh",
        headers=admin_headers,
        json={"campus_id": campus.id},
    )
    assert failed.status_code == 502
    assert failed.json()["error"]["code"] == "WEATHER_UPSTREAM_ERROR"

    still_there = client.get(
        "/api/v1/weather/current",
        headers=viewer_headers,
        params={"campus_id": campus.id},
    )
    assert still_there.status_code == 200
    assert still_there.json()["rain_mm"] == 3.5

    missing = client.get(
        "/api/v1/weather/current",
        headers=viewer_headers,
        params={"campus_id": 999999},
    )
    assert missing.status_code == 404

    audits = client.get(
        "/api/v1/audit-logs",
        headers=admin_headers,
        params={"action": "weather.refresh"},
    )
    assert audits.status_code == 200
    assert audits.json()["total"] >= 1
    assert admin.id


def test_analytics_summary_coverage_trends_distribution_and_times(
    client,
    user_factory,
    login_headers,
    campus_factory,
    asset_factory,
):
    admin = user_factory("AnalyticsAdmin", password=PASSWORD, role_name="admin")
    field = user_factory("AnalyticsField", password=PASSWORD, role_name="field_user")
    user_factory("AnalyticsViewer", password=PASSWORD)
    admin_headers = login_headers("AnalyticsAdmin", PASSWORD)
    viewer_headers = login_headers("AnalyticsViewer", PASSWORD)
    campus = campus_factory()
    asset = asset_factory(created_by=field.id, campus_id=campus.id)
    other_asset = asset_factory(created_by=field.id, campus_id=campus.id)
    log = _insert_log(asset, field.id, status="blocked", ai_label="blocked", days_ago=1)
    _insert_log(other_asset, field.id, status="clear", ai_label="clear", days_ago=2)
    _insert_ticket(asset, log, field.id)

    summary = client.get("/api/v1/analytics/summary", headers=viewer_headers)
    assert summary.status_code == 200, summary.text
    summary_body = summary.json()
    assert summary_body["active_assets"] == 2
    assert summary_body["assets_logged"] == 2
    assert summary_body["confirmed_logs"] == 2
    assert summary_body["problem_logs"] == 1
    assert summary_body["resolved_tickets"] == 1

    coverage = client.get("/api/v1/analytics/coverage", headers=viewer_headers)
    assert coverage.status_code == 200, coverage.text
    coverage_body = coverage.json()
    assert coverage_body["configuration_required"] is True
    assert coverage_body["coverage"] is None
    assert coverage_body["items"][0]["logged_assets"] == 2

    configured = client.patch(
        f"/api/v1/campuses/{campus.id}",
        headers=admin_headers,
        json={"total_known_assets": 10},
    )
    assert configured.status_code == 200, configured.text
    assert configured.json()["total_known_assets"] == 10

    coverage_after = client.get(
        "/api/v1/analytics/coverage",
        headers=viewer_headers,
        params={"campus_id": campus.id},
    )
    assert coverage_after.status_code == 200
    assert coverage_after.json()["configuration_required"] is False
    assert coverage_after.json()["coverage"] == 0.2

    trends = client.get(
        "/api/v1/analytics/trends",
        headers=viewer_headers,
        params={"campus_id": campus.id, "days": 7},
    )
    assert trends.status_code == 200, trends.text
    assert len(trends.json()["items"]) == 7
    assert sum(item["logs"] for item in trends.json()["items"]) == 2
    assert sum(item["tickets"] for item in trends.json()["items"]) == 1

    distribution = client.get(
        "/api/v1/analytics/class-distribution",
        headers=viewer_headers,
        params={"campus_id": campus.id, "days": 7},
    )
    assert distribution.status_code == 200, distribution.text
    distribution_body = distribution.json()
    assert distribution_body["total"] == 2
    counts = {item["status"]: item["count"] for item in distribution_body["items"]}
    assert counts == {"clear": 1, "partial": 0, "blocked": 1, "overflow": 0}

    response_times = client.get(
        "/api/v1/analytics/response-times",
        headers=viewer_headers,
        params={"campus_id": campus.id, "days": 7},
    )
    assert response_times.status_code == 200, response_times.text
    times_body = response_times.json()
    assert times_body["created_tickets"] == 1
    assert times_body["mean_acknowledge_seconds"] == 600.0
    assert times_body["median_resolve_seconds"] == 3600.0

    speed = client.get(
        "/api/v1/analytics/logging-speed",
        headers=viewer_headers,
        params={"campus_id": campus.id, "days": 7},
    )
    assert speed.status_code == 200, speed.text
    speed_body = speed.json()
    assert speed_body["confirmed_logs"] == 2
    assert speed_body["ai_suggested_logs"] == 2
    assert speed_body["ai_accepted_logs"] == 2
    assert speed_body["ai_acceptance_rate"] == 1.0
    assert speed_body["mean_observation_to_upload_seconds"] == 900.0

    missing = client.get(
        "/api/v1/analytics/summary",
        headers=viewer_headers,
        params={"campus_id": 999999},
    )
    assert missing.status_code == 404
    assert admin.id
