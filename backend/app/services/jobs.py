import logging
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select, text
from sqlalchemy.engine import Connection

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal, engine
from app.models.assets import Asset
from app.models.auth import User
from app.models.enums import NotificationChannel, NotificationStatus, RoleName, TicketStatus
from app.models.operations import Notification
from app.models.reference import Role
from app.models.tickets import Ticket
from app.services.audit import write_audit
from app.services.email_delivery import deliver_pending_emails, queue_email_notification
from app.services.exports import write_corrections_csv
from app.services.risk_scoring import run_risk_scoring
from app.services.weather import refresh_all_weather

logger = logging.getLogger(__name__)

SCHEDULER_LOCK_KEY = 8675309
OPEN_STATUSES = (
    TicketStatus.OPEN.value,
    TicketStatus.ACKNOWLEDGED.value,
    TicketStatus.IN_PROGRESS.value,
)


@dataclass
class SchedulerHandle:
    scheduler: BackgroundScheduler
    lock_connection: Connection


def _now() -> datetime:
    return datetime.now(UTC)


def run_daily_risk_job(*, settings: Settings | None = None) -> dict[str, object]:
    settings = settings or get_settings()
    scored_at = datetime.combine(_now().date(), time.min, tzinfo=UTC)
    with SessionLocal() as db:
        result = run_risk_scoring(db, scored_at=scored_at)
        write_audit(
            db,
            None,
            action="jobs.daily_risk",
            entity_type="risk_score",
            details={
                "scored_at": result.scored_at.isoformat(),
                "scored_assets": result.scored_assets,
                "model_version": result.model_version,
                "source": result.source,
            },
        )
        db.commit()
    return {
        "scored_at": result.scored_at,
        "scored_assets": result.scored_assets,
        "model_version": result.model_version,
    }


def run_weather_refresh_job(*, settings: Settings | None = None) -> dict[str, object]:
    settings = settings or get_settings()
    with SessionLocal() as db:
        refreshed, errors = refresh_all_weather(db, settings=settings)
        write_audit(
            db,
            None,
            action="jobs.weather_refresh",
            entity_type="weather_daily",
            details={"refreshed": len(refreshed), "errors": len(errors)},
        )
        db.commit()
    return {"refreshed": len(refreshed), "errors": len(errors)}


def _overdue_recipients(db, ticket: Ticket) -> list[int]:
    if ticket.assigned_to is not None:
        return [ticket.assigned_to]
    return [
        user.id
        for user in db.scalars(
            select(User)
            .join(Role, User.role_id == Role.id)
            .where(Role.name == RoleName.ADMIN.value, User.is_active.is_(True))
        ).all()
    ]


def _already_notified(db, ticket_id: int, user_id: int, since: datetime) -> bool:
    return (
        db.scalar(
            select(Notification.id)
            .where(
                Notification.ticket_id == ticket_id,
                Notification.user_id == user_id,
                Notification.event_type == "ticket.overdue",
                Notification.created_at >= since,
            )
            .limit(1)
        )
        is not None
    )


def run_overdue_ticket_job(*, settings: Settings | None = None) -> dict[str, int]:
    settings = settings or get_settings()
    now = _now()
    since = now - timedelta(hours=24)
    created = 0
    with SessionLocal() as db:
        tickets = db.scalars(
            select(Ticket)
            .where(
                Ticket.status.in_(OPEN_STATUSES),
                Ticket.due_at.is_not(None),
                Ticket.due_at < now,
            )
            .order_by(Ticket.due_at, Ticket.id)
        ).all()
        for ticket in tickets:
            asset = db.get(Asset, ticket.asset_id)
            for user_id in _overdue_recipients(db, ticket):
                if _already_notified(db, ticket.id, user_id, since):
                    continue
                title = f"Ticket {ticket.ticket_number} is overdue"
                body = (
                    f"{asset.asset_code if asset is not None else ticket.asset_id}: "
                    f"{ticket.title} was due {ticket.due_at.isoformat()}."
                )
                db.add(
                    Notification(
                        user_id=user_id,
                        channel=NotificationChannel.IN_APP.value,
                        event_type="ticket.overdue",
                        ticket_id=ticket.id,
                        health_log_id=ticket.health_log_id,
                        title=title[:200],
                        body=body,
                        status=NotificationStatus.SENT.value,
                        sent_at=now,
                    )
                )
                queue_email_notification(
                    db,
                    user_id=user_id,
                    event_type="ticket.overdue",
                    ticket_id=ticket.id,
                    health_log_id=ticket.health_log_id,
                    title=title,
                    body=body,
                    settings=settings,
                )
                created += 1
        write_audit(
            db,
            None,
            action="jobs.overdue_tickets",
            entity_type="ticket",
            details={"overdue_tickets": len(tickets), "notifications": created},
        )
        db.commit()
        if created:
            try:
                deliver_pending_emails(db, settings=settings)
            except Exception:
                logger.exception("Email delivery for overdue tickets failed")
    return {"overdue_tickets": len(tickets), "notifications": created}


def run_email_delivery_job(*, settings: Settings | None = None) -> dict[str, object]:
    settings = settings or get_settings()
    with SessionLocal() as db:
        result = deliver_pending_emails(db, settings=settings)
        if result.attempted:
            write_audit(
                db,
                None,
                action="jobs.email_delivery",
                entity_type="notification",
                details={
                    "attempted": result.attempted,
                    "sent": result.sent,
                    "failed": result.failed,
                },
            )
            db.commit()
    return {
        "attempted": result.attempted,
        "sent": result.sent,
        "failed": result.failed,
        "skipped": result.skipped,
    }


def run_corrections_export_job(*, settings: Settings | None = None) -> dict[str, object]:
    settings = settings or get_settings()
    export_dir = Path(settings.export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)
    output_path = export_dir / f"corrections-{_now().date().isoformat()}.csv"
    since = _now() - timedelta(days=7)
    with SessionLocal() as db:
        rows = write_corrections_csv(
            db,
            output_path=output_path,
            since=since,
            max_rows=settings.export_max_rows,
        )
        write_audit(
            db,
            None,
            action="jobs.corrections_export",
            entity_type="export",
            entity_id=output_path.name,
            details={"rows": rows, "since": since.isoformat()},
        )
        db.commit()
    return {"path": str(output_path), "rows": rows}


def _acquire_scheduler_lock() -> Connection | None:
    connection = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    locked = connection.scalar(
        text("SELECT pg_try_advisory_lock(:key)"),
        {"key": SCHEDULER_LOCK_KEY},
    )
    if not locked:
        connection.close()
        return None
    return connection


def _release_scheduler_lock(connection: Connection) -> None:
    try:
        connection.execute(
            text("SELECT pg_advisory_unlock(:key)"),
            {"key": SCHEDULER_LOCK_KEY},
        )
    finally:
        connection.close()


def start_scheduler(settings: Settings | None = None) -> SchedulerHandle | None:
    settings = settings or get_settings()
    if not settings.scheduler_enabled:
        return None
    lock_connection = _acquire_scheduler_lock()
    if lock_connection is None:
        logger.info("Scheduler lock is held by another process; not starting")
        return None

    scheduler = BackgroundScheduler(timezone=settings.scheduler_timezone)
    scheduler.add_job(
        run_daily_risk_job,
        "cron",
        hour=settings.scheduler_risk_hour,
        minute=0,
        id="daily-risk",
        replace_existing=True,
    )
    scheduler.add_job(
        run_weather_refresh_job,
        "cron",
        hour=settings.scheduler_weather_hour,
        minute=15,
        id="weather-refresh",
        replace_existing=True,
    )
    scheduler.add_job(
        run_email_delivery_job,
        "interval",
        minutes=15,
        id="email-delivery",
        replace_existing=True,
    )
    scheduler.add_job(
        run_overdue_ticket_job,
        "cron",
        hour=settings.scheduler_overdue_hour,
        minute=0,
        id="overdue-tickets",
        replace_existing=True,
    )
    scheduler.add_job(
        run_corrections_export_job,
        "cron",
        day_of_week=settings.scheduler_corrections_weekday,
        hour=settings.scheduler_corrections_hour,
        minute=0,
        id="corrections-export",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler started with %s jobs", len(scheduler.get_jobs()))
    return SchedulerHandle(scheduler=scheduler, lock_connection=lock_connection)


def stop_scheduler(handle: SchedulerHandle | None) -> None:
    if handle is None:
        return
    handle.scheduler.shutdown(wait=False)
    _release_scheduler_lock(handle.lock_connection)
    logger.info("Scheduler stopped")
