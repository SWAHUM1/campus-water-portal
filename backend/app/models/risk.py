from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RiskScore(Base):
    __tablename__ = "risk_scores"

    asset_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("assets.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        primary_key=True,
        nullable=False,
        server_default=func.now(),
    )
    risk: Mapped[float] = mapped_column(Float, nullable=False)
    top_factors: Mapped[dict] = mapped_column(JSONB, nullable=False)
    model_version: Mapped[str] = mapped_column(String(120), nullable=False)
    features: Mapped[dict | None] = mapped_column(JSONB)

    __table_args__ = (
        CheckConstraint("risk BETWEEN 0 AND 1", name="risk_range"),
        Index("ix_risk_scores_scored_at", "scored_at"),
        Index("ix_risk_scores_asset_scored", "asset_id", "scored_at"),
    )


class WeatherDaily(Base):
    __tablename__ = "weather_daily"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    campus_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("campuses.id", ondelete="CASCADE"), nullable=False
    )
    weather_date: Mapped[date] = mapped_column(Date, nullable=False)
    rain_mm: Mapped[float | None] = mapped_column(Float)
    forecast_rain_48h: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(
        String(40), nullable=False, server_default=text("'open-meteo'")
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    raw: Mapped[dict | None] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("campus_id", "weather_date", name="uq_weather_daily_campus_date"),
        CheckConstraint("rain_mm IS NULL OR rain_mm >= 0", name="rain_mm_non_negative"),
        CheckConstraint(
            "forecast_rain_48h IS NULL OR forecast_rain_48h >= 0",
            name="forecast_rain_non_negative",
        ),
        Index("ix_weather_daily_campus_date", "campus_id", "weather_date"),
    )
