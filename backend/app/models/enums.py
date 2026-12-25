from enum import StrEnum


class RoleName(StrEnum):
    ADMIN = "admin"
    FIELD_USER = "field_user"
    VIEWER = "viewer"


class HealthStatus(StrEnum):
    CLEAR = "clear"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    OVERFLOW = "overflow"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class TicketStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class TicketPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketEventType(StrEnum):
    CREATED = "created"
    ASSIGNED = "assigned"
    ACKNOWLEDGED = "acknowledged"
    STATUS_CHANGED = "status_changed"
    COMMENT = "comment"
    RESOLVED = "resolved"
    CLOSED = "closed"
    REOPENED = "reopened"
    CANCELLED = "cancelled"


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    TELEGRAM = "telegram"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class DuplicateKind(StrEnum):
    PHOTO = "photo"
    ASSET = "asset"


class DuplicateStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"


class ModelName(StrEnum):
    PHOTO_CLASSIFIER = "photo_classifier"
    RISK_MODEL = "risk_model"


ROLE_NAMES = tuple(item.value for item in RoleName)
HEALTH_STATUSES = tuple(item.value for item in HealthStatus)
REVIEW_STATUSES = tuple(item.value for item in ReviewStatus)
TICKET_STATUSES = tuple(item.value for item in TicketStatus)
TICKET_PRIORITIES = tuple(item.value for item in TicketPriority)
TICKET_EVENT_TYPES = tuple(item.value for item in TicketEventType)
NOTIFICATION_CHANNELS = tuple(item.value for item in NotificationChannel)
NOTIFICATION_STATUSES = tuple(item.value for item in NotificationStatus)
DUPLICATE_KINDS = tuple(item.value for item in DuplicateKind)
DUPLICATE_STATUSES = tuple(item.value for item in DuplicateStatus)
MODEL_NAMES = tuple(item.value for item in ModelName)


def sql_in(column: str, values: tuple[str, ...]) -> str:
    rendered = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({rendered})"
