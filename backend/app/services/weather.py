import logging
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
from geoalchemy2.shape import to_shape
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.reference import Campus
from app.models.risk import WeatherDaily

logger = logging.getLogger(__name__)

WEATHER_ATTRIBUTION = "Weather data by Open-Meteo.com"
WEATHER_SOURCE = "open-meteo"


@dataclass(frozen=True)
class WeatherRefresh:
    campus_id: int
    days_upserted: int
    latest_date: date
    forecast_rain_48h: float | None
    fetched_at: datetime
    source: str


@dataclass(frozen=True)
class WeatherSnapshot:
    campus_id: int
    status: str
    stale: bool
    latest_date: date | None
    fetched_at: datetime | None
    rain_mm: float | None
    forecast_rain_48h: float | None
    source: str | None
    days_since_update: int | None


def _campus_point(campus: Campus) -> tuple[float, float]:
    if campus.center is None:
        raise AppError(
            422,
            "CAMPUS_LOCATION_REQUIRED",
            "Campus centre is required before weather can be fetched",
        )
    point = to_shape(campus.center)
    return point.y, point.x


def _request_forecast(
    latitude: float,
    longitude: float,
    settings: Settings,
    *,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "precipitation_sum",
        "past_days": settings.weather_past_days,
        "forecast_days": settings.weather_forecast_days,
        "timezone": "UTC",
    }
    url = f"{settings.open_meteo_base_url.rstrip('/')}/forecast"
    owns_client = client is None
    http_client = client or httpx.Client(timeout=settings.weather_timeout_seconds)
    try:
        last_error: Exception | None = None
        for attempt in range(settings.weather_max_attempts):
            try:
                response = http_client.get(url, params=params)
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt + 1 < settings.weather_max_attempts:
                    time.sleep(0.25 * (attempt + 1))
        raise AppError(
            502,
            "WEATHER_UPSTREAM_ERROR",
            "Open-Meteo weather data could not be fetched",
        ) from last_error
    finally:
        if owns_client:
            http_client.close()


def _parse_daily(payload: dict[str, Any]) -> list[tuple[date, float | None]]:
    daily = payload.get("daily")
    if not isinstance(daily, dict):
        raise AppError(502, "WEATHER_UPSTREAM_ERROR", "Open-Meteo response is missing daily data")
    dates = daily.get("time")
    values = daily.get("precipitation_sum")
    if not isinstance(dates, list) or not isinstance(values, list) or len(dates) != len(values):
        raise AppError(
            502,
            "WEATHER_UPSTREAM_ERROR",
            "Open-Meteo response has mismatched daily data",
        )
    parsed: list[tuple[date, float | None]] = []
    for raw_date, raw_value in zip(dates, values, strict=True):
        try:
            parsed.append((date.fromisoformat(str(raw_date)), _optional_mm(raw_value)))
        except ValueError as exc:
            raise AppError(
                502,
                "WEATHER_UPSTREAM_ERROR",
                "Open-Meteo response contains an invalid date",
            ) from exc
    if not parsed:
        raise AppError(502, "WEATHER_UPSTREAM_ERROR", "Open-Meteo returned no weather days")
    return parsed


def _optional_mm(value: Any) -> float | None:
    if value is None:
        return None
    try:
        amount = float(value)
    except (TypeError, ValueError) as exc:
        raise AppError(
            502,
            "WEATHER_UPSTREAM_ERROR",
            "Open-Meteo response contains an invalid rainfall value",
        ) from exc
    if amount < 0:
        raise AppError(
            502,
            "WEATHER_UPSTREAM_ERROR",
            "Open-Meteo response contains negative rainfall",
        )
    return round(amount, 3)


def _forecast_48h(days: list[tuple[date, float | None]], current: date) -> float | None:
    window = [(day, value) for day, value in days if current <= day <= current + timedelta(days=1)]
    if not window or any(value is None for _, value in window):
        return None
    return round(sum(float(value) for _, value in window), 3)


def refresh_campus_weather(
    db: Session,
    campus: Campus,
    *,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
) -> WeatherRefresh:
    settings = settings or get_settings()
    latitude, longitude = _campus_point(campus)
    payload = _request_forecast(latitude, longitude, settings, client=client)
    days = _parse_daily(payload)
    fetched_at = datetime.now(UTC)
    today = fetched_at.date()
    forecast_48h = _forecast_48h(days, today)
    rows = [
        {
            "campus_id": campus.id,
            "weather_date": weather_date,
            "rain_mm": rain_mm,
            "forecast_rain_48h": forecast_48h,
            "source": WEATHER_SOURCE,
            "fetched_at": fetched_at,
            "raw": payload,
        }
        for weather_date, rain_mm in days
    ]
    statement = insert(WeatherDaily).values(rows)
    statement = statement.on_conflict_do_update(
        index_elements=[WeatherDaily.campus_id, WeatherDaily.weather_date],
        set_={
            "rain_mm": statement.excluded.rain_mm,
            "forecast_rain_48h": statement.excluded.forecast_rain_48h,
            "source": statement.excluded.source,
            "fetched_at": statement.excluded.fetched_at,
            "raw": statement.excluded.raw,
        },
    )
    db.execute(statement)
    db.commit()
    return WeatherRefresh(
        campus_id=campus.id,
        days_upserted=len(rows),
        latest_date=days[-1][0],
        forecast_rain_48h=forecast_48h,
        fetched_at=fetched_at,
        source=WEATHER_SOURCE,
    )


def refresh_all_weather(
    db: Session,
    *,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
) -> tuple[list[WeatherRefresh], list[dict[str, Any]]]:
    settings = settings or get_settings()
    campuses = db.scalars(
        select(Campus).where(Campus.is_active.is_(True)).order_by(Campus.id)
    ).all()
    refreshed: list[WeatherRefresh] = []
    errors: list[dict[str, Any]] = []
    for campus in campuses:
        try:
            refreshed.append(refresh_campus_weather(db, campus, settings=settings, client=client))
        except AppError as exc:
            db.rollback()
            errors.append(
                {
                    "campus_id": campus.id,
                    "campus_code": campus.code,
                    "code": exc.code,
                    "message": exc.message,
                }
            )
        except Exception:
            db.rollback()
            logger.exception("Weather refresh failed for campus %s", campus.id)
            errors.append(
                {
                    "campus_id": campus.id,
                    "campus_code": campus.code,
                    "code": "WEATHER_REFRESH_FAILED",
                    "message": "Weather refresh failed",
                }
            )
    return refreshed, errors


def weather_snapshot(
    db: Session, campus_id: int, *, settings: Settings | None = None
) -> WeatherSnapshot:
    settings = settings or get_settings()
    latest = db.scalar(
        select(WeatherDaily)
        .where(WeatherDaily.campus_id == campus_id)
        .order_by(WeatherDaily.weather_date.desc(), WeatherDaily.id.desc())
        .limit(1)
    )
    if latest is None:
        return WeatherSnapshot(
            campus_id=campus_id,
            status="missing",
            stale=True,
            latest_date=None,
            fetched_at=None,
            rain_mm=None,
            forecast_rain_48h=None,
            source=None,
            days_since_update=None,
        )
    age = datetime.now(UTC) - latest.fetched_at
    stale = age > timedelta(hours=settings.weather_stale_hours)
    return WeatherSnapshot(
        campus_id=campus_id,
        status="stale" if stale else "ok",
        stale=stale,
        latest_date=latest.weather_date,
        fetched_at=latest.fetched_at,
        rain_mm=latest.rain_mm,
        forecast_rain_48h=latest.forecast_rain_48h,
        source=latest.source,
        days_since_update=max(0, age.days),
    )


def weather_history(db: Session, campus_id: int, *, days: int) -> list[WeatherDaily]:
    cutoff = datetime.now(UTC).date() - timedelta(days=days - 1)
    return list(
        db.scalars(
            select(WeatherDaily)
            .where(
                WeatherDaily.campus_id == campus_id,
                WeatherDaily.weather_date >= cutoff,
            )
            .order_by(WeatherDaily.weather_date)
        ).all()
    )
