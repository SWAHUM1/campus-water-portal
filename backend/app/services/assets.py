import math
from typing import Any

from geoalchemy2.shape import from_shape, to_shape
from geoalchemy2.types import Geometry
from shapely.geometry import Point
from sqlalchemy import cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import Principal
from app.core.errors import AppError
from app.models.assets import Asset
from app.models.auth import User
from app.models.enums import HealthStatus, RoleName
from app.models.health import HealthLog
from app.models.reference import AssetType, Campus
from app.models.risk import RiskScore
from app.models.tickets import Ticket
from app.schemas.assets import AssetCreate, AssetRead, AssetUpdate
from app.services.access import ensure_asset_editor
from app.services.audit import write_audit

OPEN_TICKET_STATUSES = ("open", "acknowledged", "in_progress")
ASSET_GEOMETRY = cast(Asset.location, Geometry)


def latest_status_expr():
    return (
        select(HealthLog.status)
        .where(HealthLog.asset_id == Asset.id, HealthLog.review_status == "confirmed")
        .order_by(HealthLog.observed_at.desc(), HealthLog.id.desc())
        .limit(1)
        .correlate(Asset)
        .scalar_subquery()
    )


def latest_status_at_expr():
    return (
        select(HealthLog.observed_at)
        .where(HealthLog.asset_id == Asset.id, HealthLog.review_status == "confirmed")
        .order_by(HealthLog.observed_at.desc(), HealthLog.id.desc())
        .limit(1)
        .correlate(Asset)
        .scalar_subquery()
    )


def latest_risk_expr():
    return (
        select(RiskScore.risk)
        .where(RiskScore.asset_id == Asset.id)
        .order_by(RiskScore.scored_at.desc())
        .limit(1)
        .correlate(Asset)
        .scalar_subquery()
    )


def open_ticket_expr():
    return (
        select(Ticket.id)
        .where(Ticket.asset_id == Asset.id, Ticket.status.in_(OPEN_TICKET_STATUSES))
        .order_by(Ticket.created_at.desc())
        .limit(1)
        .correlate(Asset)
        .scalar_subquery()
    )


def asset_base_select():
    return (
        select(
            Asset,
            AssetType.code.label("asset_type_code"),
            AssetType.name.label("asset_type_name"),
            Campus.name.label("campus_name"),
            User.username.label("created_by_username"),
            latest_status_expr().label("latest_status"),
            latest_status_at_expr().label("latest_status_at"),
            latest_risk_expr().label("risk"),
            open_ticket_expr().label("open_ticket_id"),
        )
        .join(AssetType, Asset.asset_type_id == AssetType.id)
        .join(Campus, Asset.campus_id == Campus.id)
        .join(User, Asset.created_by == User.id)
    )


def _asset_to_read(row) -> AssetRead:
    asset = row.Asset
    point = to_shape(asset.location)
    latest_status = HealthStatus(row.latest_status) if row.latest_status is not None else None
    return AssetRead(
        id=asset.id,
        asset_code=asset.asset_code,
        name=asset.name,
        asset_type_id=asset.asset_type_id,
        asset_type_code=row.asset_type_code,
        asset_type_name=row.asset_type_name,
        campus_id=asset.campus_id,
        campus_name=row.campus_name,
        description=asset.description,
        location={"latitude": point.y, "longitude": point.x},
        location_accuracy_m=asset.location_accuracy_m,
        notes=asset.notes,
        is_active=asset.is_active,
        created_by=asset.created_by,
        created_by_username=row.created_by_username,
        created_at=asset.created_at,
        updated_at=asset.updated_at,
        latest_status=latest_status,
        latest_status_at=row.latest_status_at,
        risk=row.risk,
        open_ticket_id=row.open_ticket_id,
    )


def _asset_conditions(
    *,
    campus_id: int | None,
    asset_type_id: int | None,
    status: HealthStatus | None,
    q: str | None,
    bbox: tuple[float, float, float, float] | None,
    is_active: bool | None,
) -> list[Any]:
    conditions: list[Any] = []
    if campus_id is not None:
        conditions.append(Asset.campus_id == campus_id)
    if asset_type_id is not None:
        conditions.append(Asset.asset_type_id == asset_type_id)
    if is_active is not None:
        conditions.append(Asset.is_active.is_(is_active))
    if status is not None:
        conditions.append(latest_status_expr() == status.value)
    if q:
        needle = q.strip().lower()
        conditions.append(
            or_(
                func.lower(Asset.asset_code).contains(needle),
                func.lower(Asset.name).contains(needle),
            )
        )
    if bbox is not None:
        min_lon, min_lat, max_lon, max_lat = bbox
        conditions.append(func.ST_Y(ASSET_GEOMETRY).between(min_lat, max_lat))
        conditions.append(func.ST_X(ASSET_GEOMETRY).between(min_lon, max_lon))
    return conditions


def _asset_sort(sort: str | None):
    value = sort or "asset_code"
    descending = value.startswith("-")
    field = value.lstrip("-")
    allowed = {
        "asset_code": Asset.asset_code,
        "name": Asset.name,
        "created_at": Asset.created_at,
        "updated_at": Asset.updated_at,
        "location_accuracy_m": Asset.location_accuracy_m,
    }
    column = allowed.get(field)
    if column is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Unsupported sort field",
            {"field": "sort", "allowed": sorted(allowed)},
        )
    return column.desc() if descending else column.asc()


def list_assets(
    db: Session,
    *,
    campus_id: int | None,
    asset_type_id: int | None,
    status: HealthStatus | None,
    q: str | None,
    bbox: tuple[float, float, float, float] | None,
    is_active: bool | None,
    page: int,
    page_size: int,
    sort: str | None,
) -> tuple[list[AssetRead], int]:
    conditions = _asset_conditions(
        campus_id=campus_id,
        asset_type_id=asset_type_id,
        status=status,
        q=q,
        bbox=bbox,
        is_active=is_active,
    )
    total = db.scalar(select(func.count()).select_from(Asset).where(*conditions)) or 0
    rows = db.execute(
        asset_base_select()
        .where(*conditions)
        .order_by(_asset_sort(sort))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [_asset_to_read(row) for row in rows], total


def asset_geojson(
    db: Session,
    *,
    campus_id: int | None,
    asset_type_id: int | None,
    status: HealthStatus | None,
    q: str | None,
    bbox: tuple[float, float, float, float] | None,
    is_active: bool | None,
) -> dict[str, Any]:
    conditions = _asset_conditions(
        campus_id=campus_id,
        asset_type_id=asset_type_id,
        status=status,
        q=q,
        bbox=bbox,
        is_active=is_active,
    )
    rows = db.execute(
        asset_base_select().where(*conditions).order_by(Asset.asset_code).limit(5000)
    ).all()
    features = []
    for row in rows:
        asset = row.Asset
        point = to_shape(asset.location)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [point.x, point.y]},
                "properties": {
                    "asset_id": asset.id,
                    "asset_code": asset.asset_code,
                    "name": asset.name,
                    "asset_type": row.asset_type_code,
                    "latest_status": row.latest_status,
                    "latest_status_at": (
                        row.latest_status_at.isoformat() if row.latest_status_at else None
                    ),
                    "risk": row.risk,
                    "open_ticket_id": row.open_ticket_id,
                    "is_active": asset.is_active,
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def get_asset(db: Session, asset_id: int) -> Asset | None:
    return db.get(Asset, asset_id)


def get_asset_or_404(db: Session, asset_id: int) -> Asset:
    asset = get_asset(db, asset_id)
    if asset is None:
        raise AppError(404, "NOT_FOUND", "Asset not found")
    return asset


def get_asset_read(db: Session, asset_id: int) -> AssetRead:
    row = db.execute(asset_base_select().where(Asset.id == asset_id)).one_or_none()
    if row is None:
        raise AppError(404, "NOT_FOUND", "Asset not found")
    return _asset_to_read(row)


def _validate_reference(db: Session, asset_type_id: int, campus_id: int) -> None:
    asset_type = db.get(AssetType, asset_type_id)
    if asset_type is None or not asset_type.is_active:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Asset type is not active or does not exist",
            {"field": "asset_type_id"},
        )
    campus = db.get(Campus, campus_id)
    if campus is None or not campus.is_active:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Campus is not active or does not exist",
            {"field": "campus_id"},
        )


def _ensure_unique_code(db: Session, asset_code: str, exclude_id: int | None = None) -> None:
    query = select(Asset.id).where(Asset.asset_code == asset_code)
    if exclude_id is not None:
        query = query.where(Asset.id != exclude_id)
    if db.scalar(query) is not None:
        raise AppError(
            409,
            "DUPLICATE_RESOURCE",
            f"An asset with code {asset_code} already exists.",
            [{"field": "asset_code"}],
        )


def create_asset(
    db: Session,
    request,
    principal: Principal,
    payload: AssetCreate,
) -> AssetRead:
    _validate_reference(db, payload.asset_type_id, payload.campus_id)
    _ensure_unique_code(db, payload.asset_code)
    asset = Asset(
        asset_code=payload.asset_code,
        name=payload.name,
        asset_type_id=payload.asset_type_id,
        campus_id=payload.campus_id,
        description=payload.description,
        location=from_shape(Point(payload.longitude, payload.latitude), srid=4326),
        location_accuracy_m=payload.location_accuracy_m,
        notes=payload.notes,
        is_active=True,
        created_by=principal.user.id,
    )
    db.add(asset)
    try:
        db.flush()
        write_audit(
            db,
            request,
            action="assets.create",
            entity_type="asset",
            entity_id=asset.id,
            actor_user_id=principal.user.id,
            details={"asset_code": asset.asset_code, "campus_id": asset.campus_id},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "DUPLICATE_RESOURCE", "Asset code already exists") from exc
    return get_asset_read(db, asset.id)


def update_asset(
    db: Session,
    request,
    principal: Principal,
    asset: Asset,
    payload: AssetUpdate,
) -> AssetRead:
    ensure_asset_editor(principal, asset)
    if payload.asset_type_id is not None or payload.campus_id is not None:
        _validate_reference(
            db,
            payload.asset_type_id or asset.asset_type_id,
            payload.campus_id or asset.campus_id,
        )
    if payload.asset_code is not None:
        _ensure_unique_code(db, payload.asset_code, exclude_id=asset.id)
        asset.asset_code = payload.asset_code
    editable_fields = (
        "name",
        "asset_type_id",
        "campus_id",
        "description",
        "location_accuracy_m",
        "notes",
    )
    for field in editable_fields:
        value = getattr(payload, field)
        if value is not None:
            setattr(asset, field, value)
    if payload.latitude is not None and payload.longitude is not None:
        asset.location = from_shape(Point(payload.longitude, payload.latitude), srid=4326)
    write_audit(
        db,
        request,
        action="assets.update",
        entity_type="asset",
        entity_id=asset.id,
        actor_user_id=principal.user.id,
        details={"asset_code": asset.asset_code},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "DUPLICATE_RESOURCE", "Asset code already exists") from exc
    return get_asset_read(db, asset.id)


def deactivate_asset(db: Session, request, principal: Principal, asset: Asset) -> AssetRead:
    if principal.role != RoleName.ADMIN:
        raise AppError(403, "ROLE_REQUIRED", "Only administrators can deactivate assets")
    asset.is_active = False
    write_audit(
        db,
        request,
        action="assets.deactivate",
        entity_type="asset",
        entity_id=asset.id,
        actor_user_id=principal.user.id,
        details={"asset_code": asset.asset_code},
    )
    db.commit()
    return get_asset_read(db, asset.id)


def page_count(total: int, page_size: int) -> int:
    return math.ceil(total / page_size) if total else 0


def bbox_tuple(value: str | None) -> tuple[float, float, float, float] | None:
    if value is None:
        return None
    parts = value.split(",")
    if len(parts) != 4:
        raise AppError(422, "VALIDATION_ERROR", "bbox must be min_lon,min_lat,max_lon,max_lat")
    try:
        min_lon, min_lat, max_lon, max_lat = (float(part) for part in parts)
    except ValueError as exc:
        raise AppError(422, "VALIDATION_ERROR", "bbox values must be numbers") from exc
    if not (-180 <= min_lon <= 180 and -180 <= max_lon <= 180):
        raise AppError(422, "VALIDATION_ERROR", "bbox longitudes must be between -180 and 180")
    if not (-90 <= min_lat <= 90 and -90 <= max_lat <= 90):
        raise AppError(422, "VALIDATION_ERROR", "bbox latitudes must be between -90 and 90")
    if min_lon > max_lon or min_lat > max_lat:
        raise AppError(422, "VALIDATION_ERROR", "bbox minimums must not exceed maximums")
    return min_lon, min_lat, max_lon, max_lat
