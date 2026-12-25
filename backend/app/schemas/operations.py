from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models.enums import NotificationChannel, NotificationStatus


class NotificationRead(BaseModel):
    id: int
    channel: NotificationChannel
    event_type: str
    ticket_id: int | None
    health_log_id: int | None
    title: str
    body: str
    status: NotificationStatus
    error: str | None
    attempts: int
    created_at: datetime
    sent_at: datetime | None
    read_at: datetime | None


class NotificationListResponse(BaseModel):
    items: list[NotificationRead]
    page: int
    page_size: int
    total: int
    pages: int


class NotificationReadAllResponse(BaseModel):
    updated: int


class AuditLogRead(BaseModel):
    id: int
    actor_user_id: int | None
    action: str
    entity_type: str
    entity_id: str | None
    request_id: str | None
    ip_address: str | None
    user_agent: str | None
    details: dict[str, Any] | None
    created_at: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogRead]
    page: int
    page_size: int
    total: int
    pages: int
