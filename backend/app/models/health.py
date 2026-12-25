from datetime import datetime

from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.enums import HEALTH_STATUSES, REVIEW_STATUSES, sql_in


class HealthLog(Base, TimestampMixin):
    __tablename__ = "health_logs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    asset_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False
    )
    reported_by: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    location_accuracy_m: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str | None] = mapped_column(String(20))
    notes: Mapped[str | None] = mapped_column(Text)
    ai_label: Mapped[str | None] = mapped_column(String(20))
    ai_conf: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str | None] = mapped_column(String(120))
    label_corrected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    review_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    confirmed_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT")
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "status IS NULL OR " + sql_in("status", HEALTH_STATUSES),
            name="status_allowed",
        ),
        CheckConstraint(
            "ai_label IS NULL OR " + sql_in("ai_label", HEALTH_STATUSES),
            name="ai_label_allowed",
        ),
        CheckConstraint(
            sql_in("review_status", REVIEW_STATUSES),
            name="review_status_allowed",
        ),
        CheckConstraint(
            "location_accuracy_m IS NULL OR location_accuracy_m >= 0",
            name="location_accuracy_non_negative",
        ),
        CheckConstraint(
            "ai_conf IS NULL OR ai_conf BETWEEN 0 AND 1",
            name="ai_conf_range",
        ),
        CheckConstraint(
            "review_status <> 'confirmed' OR "
            "(status IS NOT NULL AND confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL)",
            name="confirmed_fields_required",
        ),
        CheckConstraint(
            "(ai_label IS NULL AND ai_conf IS NULL AND model_version IS NULL) OR "
            "(ai_label IS NOT NULL AND ai_conf IS NOT NULL AND model_version IS NOT NULL)",
            name="ai_fields_together",
        ),
        CheckConstraint(
            "ai_label IS NOT NULL OR label_corrected = FALSE",
            name="correction_requires_ai_label",
        ),
        CheckConstraint(
            "review_status <> 'confirmed' OR ai_label IS NULL OR "
            "label_corrected = (status <> ai_label)",
            name="corrected_flag_consistent",
        ),
        Index("ix_health_logs_asset_observed", "asset_id", "observed_at"),
        Index("ix_health_logs_reported_by", "reported_by", "created_at"),
        Index("ix_health_logs_review_status", "review_status", "created_at"),
        Index("ix_health_logs_location_gist", "location", postgresql_using="gist"),
        Index(
            "ix_health_logs_confirmed_asset_time",
            "asset_id",
            "observed_at",
            postgresql_where=text("review_status = 'confirmed'"),
        ),
        Index(
            "ix_health_logs_corrections",
            "asset_id",
            "observed_at",
            postgresql_where=text("label_corrected = TRUE"),
        ),
        Index(
            "ix_health_logs_confirmed_problem",
            "status",
            postgresql_where=text(
                "review_status = 'confirmed' AND status IN ('blocked', 'overflow')"
            ),
        ),
    )


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    health_log_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("health_logs.id", ondelete="RESTRICT"), nullable=False
    )
    uploaded_by: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    bucket: Mapped[str] = mapped_column(String(80), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    phash: Mapped[str | None] = mapped_column(String(16))
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    privacy_blurred: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    blur_method: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name="content_type_allowed",
        ),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint("width > 0 AND height > 0", name="dimensions_positive"),
        Index("ix_photos_health_log_id", "health_log_id"),
        Index(
            "uq_photos_primary_per_log",
            "health_log_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
        Index("ix_photos_sha256", "sha256"),
        Index("ix_photos_phash", "phash"),
        Index("ix_photos_uploaded_by", "uploaded_by"),
    )
