import math
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.operations import Notification
from app.schemas.operations import NotificationRead


def notification_to_read(notification: Notification) -> NotificationRead:
    return NotificationRead(
        id=notification.id,
        channel=notification.channel,
        event_type=notification.event_type,
        ticket_id=notification.ticket_id,
        health_log_id=notification.health_log_id,
        title=notification.title,
        body=notification.body,
        status=notification.status,
        error=notification.error,
        attempts=notification.attempts,
        created_at=notification.created_at,
        sent_at=notification.sent_at,
        read_at=notification.read_at,
    )


def list_notifications(
    db: Session,
    user_id: int,
    *,
    unread_only: bool,
    page: int,
    page_size: int,
) -> tuple[list[NotificationRead], int]:
    conditions = [Notification.user_id == user_id]
    if unread_only:
        conditions.append(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(Notification).where(*conditions)) or 0
    rows = db.scalars(
        select(Notification)
        .where(*conditions)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [notification_to_read(row) for row in rows], total


def mark_read(db: Session, user_id: int, notification_id: int) -> NotificationRead:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user_id:
        raise AppError(404, "NOT_FOUND", "Notification not found")
    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        db.commit()
        db.refresh(notification)
    return notification_to_read(notification)


def mark_all_read(db: Session, user_id: int) -> int:
    result = db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    db.commit()
    return result.rowcount or 0


def page_count(total: int, page_size: int) -> int:
    return math.ceil(total / page_size) if total else 0
