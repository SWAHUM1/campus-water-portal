from datetime import UTC, datetime, timedelta

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.enums import ReviewStatus
from app.models.health import HealthLog
from app.models.operations import Notification
from app.models.risk import RiskScore
from app.models.tickets import Ticket

PASSWORD = "correct-horse-battery-staple"


def _confirmed_log(asset, user_id, *, status="blocked", ai_label=None):
    now = datetime.now(UTC)
    with SessionLocal() as db:
        log = HealthLog(
            asset_id=asset.id,
            reported_by=user_id,
            observed_at=now - timedelta(hours=1),
            created_at=now - timedelta(minutes=45),
            location=from_shape(Point(77.5946, 12.9716), srid=4326),
            location_accuracy_m=3.0,
            status=status,
            notes="Phase 8 fixture",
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


def _confirmed_ticket(client, headers, asset_id, image_bytes):
    draft = client.post(
        "/api/v1/health-logs",
        headers=headers,
        data={"asset_id": str(asset_id), "notes": "Email fixture"},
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


def test_email_notifications_are_queued_sent_and_retried(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    image_bytes,
    monkeypatch,
):
    reporter = user_factory("EmailReporter", password=PASSWORD, role_name="field_user")
    user_factory("EmailAdmin", password=PASSWORD, role_name="admin")
    reporter_headers = login_headers("EmailReporter", PASSWORD)
    admin_headers = login_headers("EmailAdmin", PASSWORD)
    asset = asset_factory(created_by=reporter.id)
    email_settings = get_settings().model_copy(
        update={
            "smtp_host": "smtp.test",
            "smtp_to": "ops@example.test",
            "smtp_from": "portal@example.test",
            "smtp_use_tls": False,
        }
    )
    monkeypatch.setattr("app.services.email_delivery.get_settings", lambda: email_settings)
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "app.services.email_delivery._send_email",
        lambda settings, *, subject, body: sent.append((subject, body)),
    )

    ticket = _confirmed_ticket(client, reporter_headers, asset.id, image_bytes)
    assert ticket["id"]

    notifications = client.get("/api/v1/notifications", headers=admin_headers)
    assert notifications.status_code == 200
    email_items = [item for item in notifications.json()["items"] if item["channel"] == "email"]
    assert email_items
    assert all(item["status"] == "sent" for item in email_items)
    assert all(item["attempts"] == 1 for item in email_items)
    assert sent

    monkeypatch.setattr(
        "app.services.email_delivery._send_email",
        lambda settings, *, subject, body: (_ for _ in ()).throw(RuntimeError("smtp down")),
    )
    second = _confirmed_ticket(client, reporter_headers, asset.id, image_bytes)
    assert second["id"]

    with SessionLocal() as db:
        pending = db.scalars(
            select(Notification).where(
                Notification.channel == "email",
                Notification.status == "pending",
            )
        ).all()
        assert pending
        assert all(item.attempts == 1 for item in pending)

    monkeypatch.setattr(
        "app.services.email_delivery._send_email",
        lambda settings, *, subject, body: sent.append((subject, body)),
    )
    from app.services.email_delivery import deliver_pending_emails

    with SessionLocal() as db:
        result = deliver_pending_emails(db, settings=email_settings)
        assert result.sent >= 1
        assert result.failed == 0


def test_analytics_exports_are_bounded_and_admin_only(
    client,
    user_factory,
    login_headers,
    asset_factory,
):
    admin = user_factory("ExportAdmin", password=PASSWORD, role_name="admin")
    field = user_factory("ExportField", password=PASSWORD, role_name="field_user")
    admin_headers = login_headers("ExportAdmin", PASSWORD)
    field_headers = login_headers("ExportField", PASSWORD)
    asset = asset_factory(created_by=field.id)
    _confirmed_log(asset, field.id, status="blocked", ai_label="clear")

    forbidden = client.get(
        "/api/v1/analytics/exports",
        headers=field_headers,
        params={"dataset": "health_logs"},
    )
    assert forbidden.status_code == 403

    exported = client.get(
        "/api/v1/analytics/exports",
        headers=admin_headers,
        params={"dataset": "health_logs", "format": "csv"},
    )
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"].startswith("text/csv")
    assert exported.headers["x-export-rows"] == "1"
    assert "review_status" in exported.text
    assert "blocked" in exported.text

    corrections = client.get(
        "/api/v1/analytics/exports",
        headers=admin_headers,
        params={"dataset": "corrections", "format": "json"},
    )
    assert corrections.status_code == 200, corrections.text
    assert corrections.json()["dataset"] == "corrections"
    assert len(corrections.json()["rows"]) == 1

    audits = client.get(
        "/api/v1/audit-logs",
        headers=admin_headers,
        params={"action": "analytics.export"},
    )
    assert audits.status_code == 200
    assert audits.json()["total"] >= 2
    assert admin.id


def test_overdue_job_is_idempotent_and_daily_risk_job_upserts(
    user_factory,
    asset_factory,
):
    field = user_factory("JobField", password=PASSWORD, role_name="field_user")
    admin = user_factory("JobAdmin", password=PASSWORD, role_name="admin")
    asset = asset_factory(created_by=field.id)
    log = _confirmed_log(asset, field.id, status="blocked")
    now = datetime.now(UTC)
    with SessionLocal() as db:
        db.add(
            Ticket(
                ticket_number="CWP-OVERDUE-1",
                health_log_id=log.id,
                asset_id=asset.id,
                title="Overdue drain",
                status="open",
                priority="high",
                created_by=field.id,
                created_at=now - timedelta(days=2),
                due_at=now - timedelta(days=1),
            )
        )
        db.commit()

    settings = get_settings().model_copy(update={"smtp_host": None, "smtp_to": None})
    from app.services.jobs import run_daily_risk_job, run_overdue_ticket_job

    first = run_overdue_ticket_job(settings=settings)
    second = run_overdue_ticket_job(settings=settings)
    assert first["notifications"] == 1
    assert second["notifications"] == 0
    with SessionLocal() as db:
        overdue = db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.event_type == "ticket.overdue")
        )
        assert overdue == 1

    run_daily_risk_job()
    run_daily_risk_job()
    with SessionLocal() as db:
        scores = db.scalar(
            select(func.count()).select_from(RiskScore).where(RiskScore.asset_id == asset.id)
        )
        assert scores == 1
    assert admin.id


def test_corrections_export_job_writes_bounded_csv(
    user_factory,
    asset_factory,
    tmp_path,
):
    field = user_factory("CorrectionField", password=PASSWORD, role_name="field_user")
    asset = asset_factory(created_by=field.id)
    _confirmed_log(asset, field.id, status="blocked", ai_label="clear")
    settings = get_settings().model_copy(update={"export_dir": str(tmp_path)})
    from app.services.jobs import run_corrections_export_job

    result = run_corrections_export_job(settings=settings)
    assert result["rows"] == 1
    output = tmp_path / f"corrections-{datetime.now(UTC).date().isoformat()}.csv"
    assert output.exists()
    content = output.read_text()
    assert "label_corrected" in content
    assert "blocked" in content
