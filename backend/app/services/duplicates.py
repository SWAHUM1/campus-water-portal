import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from typing import Any

from geoalchemy2.types import Geometry
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assets import Asset
from app.models.enums import DuplicateKind
from app.models.health import HealthLog, Photo
from app.models.operations import DuplicateCandidate

logger = logging.getLogger(__name__)

PHOTO_HASH_BITS = 64


@dataclass(frozen=True)
class PhotoPoint:
    id: int
    health_log_id: int
    asset_id: int
    asset_code: str
    asset_name: str
    campus_id: int
    latitude: float
    longitude: float
    phash: str
    created_at: datetime


@dataclass(frozen=True)
class AssetPoint:
    id: int
    asset_code: str
    name: str
    campus_id: int
    asset_type_id: int
    latitude: float
    longitude: float


@dataclass(frozen=True)
class DuplicateScanResult:
    scanned_photos: int
    scanned_assets: int
    photo_candidates: int
    asset_candidates: int


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1, phi2 = radians(lat1), radians(lat2)
    d_phi = radians(lat2 - lat1)
    d_lambda = radians(lon2 - lon1)
    a = sin(d_phi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(d_lambda / 2) ** 2
    return 2 * radius * asin(min(1.0, sqrt(a)))


def _hamming(first: str, second: str) -> int:
    return (int(first, 16) ^ int(second, 16)).bit_count()


def _lat_lon(column):
    point = cast(column, Geometry)
    return func.ST_Y(point).label("latitude"), func.ST_X(point).label("longitude")


def load_photo_points(
    db: Session,
    *,
    campus_id: int | None,
    days: int = 365,
) -> list[PhotoPoint]:
    log_latitude, log_longitude = _lat_lon(HealthLog.location)
    stmt = (
        select(
            Photo.id,
            Photo.health_log_id,
            HealthLog.asset_id,
            Asset.asset_code,
            Asset.name,
            Asset.campus_id,
            log_latitude,
            log_longitude,
            Photo.phash,
            Photo.created_at,
        )
        .join(HealthLog, HealthLog.id == Photo.health_log_id)
        .join(Asset, Asset.id == HealthLog.asset_id)
        .where(
            Photo.phash.is_not(None),
            Photo.created_at >= datetime.now(UTC) - timedelta(days=days),
        )
        .order_by(Photo.id)
    )
    if campus_id is not None:
        stmt = stmt.where(Asset.campus_id == campus_id)
    return [
        PhotoPoint(
            id=row.id,
            health_log_id=row.health_log_id,
            asset_id=row.asset_id,
            asset_code=row.asset_code,
            asset_name=row.name,
            campus_id=row.campus_id,
            latitude=float(row.latitude),
            longitude=float(row.longitude),
            phash=row.phash,
            created_at=row.created_at,
        )
        for row in db.execute(stmt).all()
    ]


def load_asset_points(
    db: Session,
    *,
    campus_id: int | None,
) -> list[AssetPoint]:
    latitude, longitude = _lat_lon(Asset.location)
    stmt = (
        select(
            Asset.id,
            Asset.asset_code,
            Asset.name,
            Asset.campus_id,
            Asset.asset_type_id,
            latitude,
            longitude,
        )
        .where(Asset.is_active.is_(True))
        .order_by(Asset.id)
    )
    if campus_id is not None:
        stmt = stmt.where(Asset.campus_id == campus_id)
    return [
        AssetPoint(
            id=row.id,
            asset_code=row.asset_code,
            name=row.name,
            campus_id=row.campus_id,
            asset_type_id=row.asset_type_id,
            latitude=float(row.latitude),
            longitude=float(row.longitude),
        )
        for row in db.execute(stmt).all()
    ]


def _existing_pairs(
    db: Session,
    *,
    kind: str,
    first_column,
    second_column,
) -> dict[tuple[int, int], DuplicateCandidate]:
    rows = db.scalars(select(DuplicateCandidate).where(DuplicateCandidate.kind == kind)).all()
    return {(getattr(row, first_column), getattr(row, second_column)): row for row in rows}


def _upsert(
    existing: dict[tuple[int, int], DuplicateCandidate],
    *,
    kind: str,
    first_id: int,
    second_id: int,
    similarity: float,
    details: dict[str, Any],
    id_fields: tuple[str, str],
) -> bool:
    pair = (min(first_id, second_id), max(first_id, second_id))
    candidate = existing.get(pair)
    if candidate is None:
        candidate = DuplicateCandidate(
            kind=kind,
            similarity=round(similarity, 4),
            details=details,
            status="pending",
            **{id_fields[0]: pair[0], id_fields[1]: pair[1]},
        )
        existing[pair] = candidate
        return True
    candidate.similarity = round(similarity, 4)
    candidate.details = details
    return False


def scan_photo_duplicates(
    db: Session,
    *,
    campus_id: int | None = None,
) -> tuple[int, int]:
    settings = get_settings()
    points = load_photo_points(db, campus_id=campus_id)
    existing = _existing_pairs(
        db,
        kind=DuplicateKind.PHOTO.value,
        first_column="photo_a_id",
        second_column="photo_b_id",
    )
    created = 0
    for index, first in enumerate(points):
        try:
            int(first.phash, 16)
        except ValueError:
            continue
        for second in points[index + 1 :]:
            if first.health_log_id == second.health_log_id:
                continue
            try:
                distance = _hamming(first.phash, second.phash)
            except ValueError:
                continue
            if distance > settings.duplicate_photo_hamming_threshold:
                continue
            if first.asset_id != second.asset_id:
                metres = _haversine_m(
                    first.latitude,
                    first.longitude,
                    second.latitude,
                    second.longitude,
                )
                if metres > settings.duplicate_asset_distance_m:
                    continue
            else:
                metres = 0.0
            similarity = 1.0 - (distance / PHOTO_HASH_BITS)
            if _upsert(
                existing,
                kind=DuplicateKind.PHOTO.value,
                first_id=first.id,
                second_id=second.id,
                similarity=similarity,
                details={
                    "hamming_distance": distance,
                    "asset_distance_m": round(metres, 2),
                    "asset_a_code": first.asset_code,
                    "asset_b_code": second.asset_code,
                },
                id_fields=("photo_a_id", "photo_b_id"),
            ):
                created += 1
    for candidate in existing.values():
        if candidate.id is None:
            db.add(candidate)
    return len(points), created


def scan_asset_duplicates(
    db: Session,
    *,
    campus_id: int | None = None,
) -> tuple[int, int]:
    settings = get_settings()
    points = load_asset_points(db, campus_id=campus_id)
    existing = _existing_pairs(
        db,
        kind=DuplicateKind.ASSET.value,
        first_column="asset_a_id",
        second_column="asset_b_id",
    )
    created = 0
    for index, first in enumerate(points):
        for second in points[index + 1 :]:
            if first.campus_id != second.campus_id:
                continue
            metres = _haversine_m(
                first.latitude,
                first.longitude,
                second.latitude,
                second.longitude,
            )
            if metres > settings.duplicate_asset_distance_m:
                continue
            similarity = 1.0 - (metres / settings.duplicate_asset_distance_m)
            if _upsert(
                existing,
                kind=DuplicateKind.ASSET.value,
                first_id=first.id,
                second_id=second.id,
                similarity=similarity,
                details={
                    "asset_distance_m": round(metres, 2),
                    "asset_a_code": first.asset_code,
                    "asset_b_code": second.asset_code,
                },
                id_fields=("asset_a_id", "asset_b_id"),
            ):
                created += 1
    for candidate in existing.values():
        if candidate.id is None:
            db.add(candidate)
    return len(points), created


def scan_duplicates(
    db: Session,
    *,
    campus_id: int | None = None,
    include_photos: bool = True,
    include_assets: bool = True,
) -> DuplicateScanResult:
    scanned_photos = photo_candidates = scanned_assets = asset_candidates = 0
    if include_photos:
        scanned_photos, photo_candidates = scan_photo_duplicates(db, campus_id=campus_id)
    if include_assets:
        scanned_assets, asset_candidates = scan_asset_duplicates(db, campus_id=campus_id)
    db.flush()
    return DuplicateScanResult(
        scanned_photos=scanned_photos,
        scanned_assets=scanned_assets,
        photo_candidates=photo_candidates,
        asset_candidates=asset_candidates,
    )


def list_duplicate_candidates(
    db: Session,
    *,
    status: str | None = "pending",
    kind: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[DuplicateCandidate], int]:
    filters = []
    if status is not None:
        filters.append(DuplicateCandidate.status == status)
    if kind is not None:
        filters.append(DuplicateCandidate.kind == kind)
    total = int(
        db.scalar(select(func.count()).select_from(DuplicateCandidate).where(*filters)) or 0
    )
    rows = db.scalars(
        select(DuplicateCandidate)
        .where(*filters)
        .order_by(DuplicateCandidate.created_at.desc(), DuplicateCandidate.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(rows), total
