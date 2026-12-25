import logging
import smtplib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.enums import NotificationChannel, NotificationStatus
from app.models.operations import Notification

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailDeliverySummary:
    attempted: int
    sent: int
    failed: int
    skipped: bool


def queue_email_notification(
    db: Session,
    *,
    user_id: int | None,
    event_type: str,
    ticket_id: int | None,
    health_log_id: int | None,
    title: str,
    body: str,
    settings: Settings | None = None,
) -> bool:
    settings = settings or get_settings()
    if user_id is None or not settings.email_configured:
        return False
    db.add(
        Notification(
            user_id=user_id,
            channel=NotificationChannel.EMAIL.value,
            event_type=event_type,
            ticket_id=ticket_id,
            health_log_id=health_log_id,
            title=title[:200],
            body=body,
            status=NotificationStatus.PENDING.value,
            attempts=0,
        )
    )
    return True


def _send_email(settings: Settings, *, subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject[:200]
    message["From"] = settings.smtp_from or settings.smtp_user or settings.smtp_to
    message["To"] = settings.smtp_to
    message.set_content(body)

    with smtplib.SMTP(
        settings.smtp_host,
        settings.smtp_port,
        timeout=settings.smtp_timeout_seconds,
    ) as smtp:
        smtp.ehlo()
        if settings.smtp_use_tls:
            smtp.starttls()
            smtp.ehlo()
        if settings.smtp_user and settings.smtp_password:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)


def deliver_pending_emails(
    db: Session,
    *,
    settings: Settings | None = None,
    limit: int = 50,
) -> EmailDeliverySummary:
    settings = settings or get_settings()
    if not settings.email_configured:
        return EmailDeliverySummary(attempted=0, sent=0, failed=0, skipped=True)

    rows = db.scalars(
        select(Notification)
        .where(
            Notification.channel == NotificationChannel.EMAIL.value,
            Notification.status.in_(
                (NotificationStatus.PENDING.value, NotificationStatus.FAILED.value)
            ),
            Notification.attempts < settings.notification_email_max_attempts,
        )
        .order_by(Notification.created_at, Notification.id)
        .limit(limit)
    ).all()

    sent = 0
    failed = 0
    for notification in rows:
        notification.attempts = (notification.attempts or 0) + 1
        try:
            _send_email(
                settings,
                subject=notification.title,
                body=notification.body,
            )
        except Exception as exc:
            logger.warning(
                "Email notification %s failed on attempt %s",
                notification.id,
                notification.attempts,
                exc_info=True,
            )
            notification.error = f"{type(exc).__name__}: {exc}"[:1000]
            if notification.attempts >= settings.notification_email_max_attempts:
                notification.status = NotificationStatus.FAILED.value
                failed += 1
            else:
                notification.status = NotificationStatus.PENDING.value
        else:
            notification.status = NotificationStatus.SENT.value
            notification.sent_at = datetime.now(UTC)
            notification.error = None
            sent += 1

    db.commit()
    return EmailDeliverySummary(
        attempted=len(rows),
        sent=sent,
        failed=failed,
        skipped=False,
    )
