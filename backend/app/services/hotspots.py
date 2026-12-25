import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from geoalchemy2.types import Geometry
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assets import Asset
from app.models.enums import HealthStatus, ReviewStatus
from app.models.health import HealthLog


@dataclass(frozen=True)
class HotspotEvent:
    log_id: int
    asset_id: int
    asset_code: str
    asset_name: str
    status: str
    observed_at: datetime
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Hotspot:
    centroid_latitude: float
    centroid_longitude: float
    radius_m: float
    events: tuple[HotspotEvent, ...]

    @property
    def blocked_count(self) -> int:
        return sum(1 for event in self.events if event.status == HealthStatus.BLOCKED.value)

    @property
    def overflow_count(self) -> int:
        return sum(1 for event in self.events if event.status == HealthStatus.OVERFLOW.value)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(a)))


def load_events(
    db: Session,
    *,
    campus_id: int | None,
    days: int,
    now: datetime | None = None,
) -> list[HotspotEvent]:
    since = (now or datetime.now(UTC)) - timedelta(days=days)
    point = cast(HealthLog.location, Geometry)
    lat = func.ST_Y(point)
    lon = func.ST_X(point)
    stmt = (
        select(
            HealthLog.id,
            HealthLog.asset_id,
            Asset.asset_code,
            Asset.name,
            HealthLog.status,
            HealthLog.observed_at,
            lat.label("latitude"),
            lon.label("longitude"),
        )
        .join(Asset, Asset.id == HealthLog.asset_id)
        .where(
            HealthLog.review_status == ReviewStatus.CONFIRMED.value,
            HealthLog.status.in_([HealthStatus.BLOCKED.value, HealthStatus.OVERFLOW.value]),
            HealthLog.observed_at >= since,
        )
        .order_by(HealthLog.id)
    )
    if campus_id is not None:
        stmt = stmt.where(Asset.campus_id == campus_id)
    return [
        HotspotEvent(
            log_id=row.id,
            asset_id=row.asset_id,
            asset_code=row.asset_code,
            asset_name=row.name,
            status=row.status,
            observed_at=row.observed_at,
            latitude=float(row.latitude),
            longitude=float(row.longitude),
        )
        for row in db.execute(stmt).all()
    ]


def find_hotspots(
    db: Session,
    *,
    campus_id: int | None = None,
    days: int = 90,
    eps_m: float | None = None,
    min_samples: int | None = None,
    now: datetime | None = None,
) -> tuple[list[Hotspot], dict[str, float | int]]:
    settings = get_settings()
    eps = eps_m if eps_m is not None else settings.hotspot_eps_m
    minimum = min_samples if min_samples is not None else settings.hotspot_min_samples
    events = load_events(db, campus_id=campus_id, days=days, now=now)
    if len(events) < minimum:
        return [], {"eps_m": eps, "min_samples": minimum, "event_count": len(events)}

    import numpy as np
    from sklearn.cluster import DBSCAN

    coordinates = np.radians(
        np.asarray([[event.latitude, event.longitude] for event in events], dtype=float)
    )
    labels = DBSCAN(
        eps=eps / 6_371_000.0,
        min_samples=minimum,
        metric="haversine",
    ).fit_predict(coordinates)

    grouped: dict[int, list[HotspotEvent]] = {}
    for label, event in zip(labels.tolist(), events, strict=True):
        if label == -1:
            continue
        grouped.setdefault(int(label), []).append(event)

    hotspots: list[Hotspot] = []
    for label in sorted(grouped):
        members = grouped[label]
        centroid_latitude = sum(event.latitude for event in members) / len(members)
        centroid_longitude = sum(event.longitude for event in members) / len(members)
        radius = max(
            haversine_m(
                centroid_latitude,
                centroid_longitude,
                event.latitude,
                event.longitude,
            )
            for event in members
        )
        hotspots.append(
            Hotspot(
                centroid_latitude=centroid_latitude,
                centroid_longitude=centroid_longitude,
                radius_m=radius,
                events=tuple(members),
            )
        )

    hotspots.sort(
        key=lambda item: (
            -len(item.events),
            round(item.centroid_latitude, 6),
            round(item.centroid_longitude, 6),
        )
    )
    return hotspots, {"eps_m": eps, "min_samples": minimum, "event_count": len(events)}
