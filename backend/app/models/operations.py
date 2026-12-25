from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import (
    DUPLICATE_KINDS,
    DUPLICATE_STATUSES,
    NOTIFICATION_CHANNELS,
    NOTIFICATION_STATUSES,
    sql_in,
)


class DuplicateCandidate(Base):
    __tablename__ = "duplicate_candidates"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    photo_a_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("photos.id", ondelete="CASCADE")
    )
    photo_b_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("photos.id", ondelete="CASCADE")
    )
    asset_a_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("assets.id", ondelete="CASCADE")
    )
    asset_b_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("assets.id", ondelete="CASCADE")
    )
    similarity: Mapped[float] = mapped_column(Float, nullable=False)
    details: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    reviewed_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(sql_in("kind", DUPLICATE_KINDS), name="kind_allowed"),
        CheckConstraint(sql_in("status", DUPLICATE_STATUSES), name="status_allowed"),
        CheckConstraint("similarity BETWEEN 0 AND 1", name="similarity_range"),
        CheckConstraint(
            "(kind = 'photo' AND photo_a_id IS NOT NULL AND photo_b_id IS NOT NULL "
            "AND asset_a_id IS NULL AND asset_b_id IS NULL AND photo_a_id < photo_b_id) OR "
            "(kind = 'asset' AND asset_a_id IS NOT NULL AND asset_b_id IS NOT NULL "
            "AND photo_a_id IS NULL AND photo_b_id IS NULL AND asset_a_id < asset_b_id)",
            name="kind_references",
        ),
        Index(
            "uq_duplicate_candidates_photo_pair",
            "photo_a_id",
            "photo_b_id",
            unique=True,
            postgresql_where=text("kind = 'photo'"),
        ),
        Index(
            "uq_duplicate_candidates_asset_pair",
            "asset_a_id",
            "asset_b_id",
            unique=True,
            postgresql_where=text("kind = 'asset'"),
        ),
        Index("ix_duplicate_candidates_status", "status", "created_at"),
    )


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    ticket_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("tickets.id", ondelete="CASCADE")
    )
    health_log_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("health_logs.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(sql_in("channel", NOTIFICATION_CHANNELS), name="channel_allowed"),
        CheckConstraint(sql_in("status", NOTIFICATION_STATUSES), name="status_allowed"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_status_created", "status", "created_at"),
        Index("ix_notifications_ticket_id", "ticket_id"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(64))
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(255))
    details: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_audit_logs_created_at", "created_at"),
        Index("ix_audit_logs_actor_created", "actor_user_id", "created_at"),
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
        Index("ix_audit_logs_action_created", "action", "created_at"),
    )
