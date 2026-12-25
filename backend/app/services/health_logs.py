import logging
import math
from datetime import UTC, datetime

from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import Point
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import Principal
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.assets import Asset
from app.models.auth import User
from app.models.enums import HealthStatus, ReviewStatus, RoleName
from app.models.health import HealthLog, Photo
from app.models.tickets import Ticket
from app.schemas.common import UserRef
from app.schemas.health import (
    AiSuggestionRead,
    HealthLogConfirmRequest,
    HealthLogRead,
    HealthLogRejectRequest,
    PhotoRead,
)
from app.services.access import (
    ensure_health_log_owner,
    ensure_health_log_visible,
    is_admin,
)
from app.services.ai import suggest_status
from app.services.audit import write_audit
from app.services.email_delivery import deliver_pending_emails
from app.services.photos import prepare_photo
from app.services.storage import StorageBackend
from app.services.tickets import create_ticket_for_log, ticket_summary

logger = logging.getLogger(__name__)


def _safe_signed_url(storage: StorageBackend, key: str) -> str | None:
    try:
        return storage.signed_url(key)
    except AppError:
        logger.warning("Unable to sign photo URL", exc_info=True)
        return None


def _photo_to_read(db: Session, photo: Photo, storage: StorageBackend) -> PhotoRead:
    uploader = db.get(User, photo.uploaded_by)
    return PhotoRead(
        id=photo.id,
        is_primary=photo.is_primary,
        content_type=photo.content_type,
        size_bytes=photo.size_bytes,
        width=photo.width,
        height=photo.height,
        sha256=photo.sha256,
        phash=photo.phash,
        privacy_blurred=photo.privacy_blurred,
        blur_method=photo.blur_method,
        original_filename=photo.original_filename,
        uploaded_by=photo.uploaded_by,
        uploaded_by_username=uploader.username if uploader is not None else None,
        created_at=photo.created_at,
        url=_safe_signed_url(storage, photo.storage_key),
    )


def _photos_for_log(db: Session, log_id: int, storage: StorageBackend) -> list[PhotoRead]:
    photos = db.scalars(
        select(Photo)
        .where(Photo.health_log_id == log_id)
        .order_by(Photo.is_primary.desc(), Photo.id)
    ).all()
    return [_photo_to_read(db, photo, storage) for photo in photos]


def _ai_from_log(log: HealthLog) -> AiSuggestionRead:
    if log.ai_label is None:
        return AiSuggestionRead(
            status="unavailable",
            label=None,
            confidence=None,
            needs_review=True,
            model_version=None,
        )
    threshold = get_settings().ai_confidence_threshold
    confidence = log.ai_conf
    return AiSuggestionRead(
        status="ok",
        label=HealthStatus(log.ai_label),
        confidence=confidence,
        needs_review=confidence is None or confidence < threshold,
        model_version=log.model_version,
    )


def health_log_to_read(db: Session, log: HealthLog, storage: StorageBackend) -> HealthLogRead:
    asset = db.get(Asset, log.asset_id)
    reporter = db.get(User, log.reported_by)
    point = to_shape(log.location)
    ticket = db.scalar(select(Ticket).where(Ticket.health_log_id == log.id))
    return HealthLogRead(
        id=log.id,
        asset_id=log.asset_id,
        asset_code=asset.asset_code if asset is not None else None,
        asset_name=asset.name if asset is not None else None,
        reported_by=UserRef(
            id=log.reported_by,
            username=reporter.username if reporter is not None else "unknown",
        ),
        observed_at=log.observed_at,
        location={"latitude": point.y, "longitude": point.x},
        location_accuracy_m=log.location_accuracy_m,
        status=HealthStatus(log.status) if log.status is not None else None,
        notes=log.notes,
        ai_label=HealthStatus(log.ai_label) if log.ai_label is not None else None,
        ai_conf=log.ai_conf,
        model_version=log.model_version,
        label_corrected=log.label_corrected,
        review_status=ReviewStatus(log.review_status),
        confirmed_by=log.confirmed_by,
        confirmed_at=log.confirmed_at,
        created_at=log.created_at,
        updated_at=log.updated_at,
        photos=_photos_for_log(db, log.id, storage),
        ai=_ai_from_log(log),
        ticket=ticket_summary(ticket) if ticket is not None else None,
    )


def get_health_log_or_404(db: Session, log_id: int) -> HealthLog:
    log = db.get(HealthLog, log_id)
    if log is None:
        raise AppError(404, "NOT_FOUND", "Health log not found")
    return log


def get_health_log_read(db: Session, log_id: int, storage: StorageBackend) -> HealthLogRead:
    log = get_health_log_or_404(db, log_id)
    return health_log_to_read(db, log, storage)


def _visibility_conditions(principal: Principal):
    if is_admin(principal):
        return []
    if principal.role == RoleName.VIEWER:
        return [HealthLog.review_status == ReviewStatus.CONFIRMED.value]
    return [
        or_(
            HealthLog.review_status == ReviewStatus.CONFIRMED.value,
            HealthLog.reported_by == principal.user.id,
        )
    ]


def list_health_logs(
    db: Session,
    storage: StorageBackend,
    principal: Principal,
    *,
    asset_id: int | None,
    campus_id: int | None,
    status: HealthStatus | None,
    review_status: ReviewStatus | None,
    reported_by: int | None,
    from_: datetime | None,
    to: datetime | None,
    q: str | None,
    page: int,
    page_size: int,
) -> tuple[list[HealthLogRead], int]:
    conditions = _visibility_conditions(principal)
    if asset_id is not None:
        conditions.append(HealthLog.asset_id == asset_id)
    if campus_id is not None:
        conditions.append(Asset.campus_id == campus_id)
    if status is not None:
        conditions.append(HealthLog.status == status.value)
    if review_status is not None:
        conditions.append(HealthLog.review_status == review_status.value)
    if reported_by is not None:
        conditions.append(HealthLog.reported_by == reported_by)
    if from_ is not None:
        conditions.append(HealthLog.observed_at >= from_)
    if to is not None:
        conditions.append(HealthLog.observed_at <= to)
    if q:
        needle = q.strip().lower()
        conditions.append(
            or_(
                func.lower(Asset.asset_code).contains(needle),
                func.lower(Asset.name).contains(needle),
                func.lower(HealthLog.notes).contains(needle),
            )
        )

    total = (
        db.scalar(
            select(func.count())
            .select_from(HealthLog)
            .join(Asset, HealthLog.asset_id == Asset.id)
            .where(*conditions)
        )
        or 0
    )
    logs = db.scalars(
        select(HealthLog)
        .join(Asset, HealthLog.asset_id == Asset.id)
        .where(*conditions)
        .order_by(HealthLog.observed_at.desc(), HealthLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [health_log_to_read(db, log, storage) for log in logs], total


def asset_health_history(
    db: Session,
    storage: StorageBackend,
    *,
    asset_id: int,
    from_: datetime | None,
    to: datetime | None,
    page: int,
    page_size: int,
) -> tuple[list[HealthLogRead], int]:
    conditions = [
        HealthLog.asset_id == asset_id,
        HealthLog.review_status == ReviewStatus.CONFIRMED.value,
    ]
    if from_ is not None:
        conditions.append(HealthLog.observed_at >= from_)
    if to is not None:
        conditions.append(HealthLog.observed_at <= to)
    total = db.scalar(select(func.count()).select_from(HealthLog).where(*conditions)) or 0
    logs = db.scalars(
        select(HealthLog)
        .where(*conditions)
        .order_by(HealthLog.observed_at.desc(), HealthLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [health_log_to_read(db, log, storage) for log in logs], total


def _location_for_log(
    asset: Asset,
    latitude: float | None,
    longitude: float | None,
) -> tuple[float, float]:
    if (latitude is None) != (longitude is None):
        raise AppError(422, "VALIDATION_ERROR", "latitude and longitude must be provided together")
    if latitude is not None and longitude is not None:
        return latitude, longitude
    point = to_shape(asset.location)
    return point.y, point.x


async def create_health_log(
    db: Session,
    request,
    principal: Principal,
    storage: StorageBackend,
    *,
    asset_id: int,
    observed_at: datetime | None,
    latitude: float | None,
    longitude: float | None,
    location_accuracy_m: float | None,
    notes: str | None,
    photos,
) -> HealthLogRead:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise AppError(404, "NOT_FOUND", "Asset not found")
    if not asset.is_active:
        raise AppError(400, "INVALID_STATE", "Asset is inactive")
    if not photos:
        raise AppError(422, "VALIDATION_ERROR", "At least one photo is required")
    if len(photos) > 5:
        raise AppError(422, "VALIDATION_ERROR", "At most five photos are allowed")
    if location_accuracy_m is not None and location_accuracy_m < 0:
        raise AppError(422, "VALIDATION_ERROR", "location_accuracy_m must be non-negative")

    prepared = [await prepare_photo(photo) for photo in photos]
    lat, lon = _location_for_log(asset, latitude, longitude)
    ai = suggest_status(prepared[0].data if prepared else None)
    stored_keys: list[str] = []
    try:
        for photo in prepared:
            storage.put_bytes(photo.storage_key, photo.data, photo.content_type)
            stored_keys.append(photo.storage_key)

        log = HealthLog(
            asset_id=asset.id,
            reported_by=principal.user.id,
            observed_at=observed_at or datetime.now(UTC),
            location=from_shape(Point(lon, lat), srid=4326),
            location_accuracy_m=location_accuracy_m,
            status=None,
            notes=notes,
            ai_label=ai.label,
            ai_conf=ai.confidence,
            model_version=ai.model_version,
            label_corrected=False,
            review_status=ReviewStatus.PENDING.value,
        )
        db.add(log)
        db.flush()
        for index, photo in enumerate(prepared):
            db.add(
                Photo(
                    health_log_id=log.id,
                    uploaded_by=principal.user.id,
                    bucket=storage.bucket,
                    storage_key=photo.storage_key,
                    original_filename=photo.original_filename,
                    content_type=photo.content_type,
                    size_bytes=photo.size_bytes,
                    sha256=photo.sha256,
                    phash=photo.phash,
                    width=photo.width,
                    height=photo.height,
                    is_primary=index == 0,
                    privacy_blurred=photo.privacy_blurred,
                    blur_method=photo.blur_method,
                )
            )
        write_audit(
            db,
            request,
            action="health_logs.create",
            entity_type="health_log",
            entity_id=log.id,
            actor_user_id=principal.user.id,
            details={"asset_id": asset.id, "photo_count": len(prepared)},
        )
        db.commit()
    except Exception:
        db.rollback()
        for key in stored_keys:
            try:
                storage.delete_object(key)
            except Exception:
                logger.exception("Failed to clean up uploaded photo %s", key)
        raise

    db.refresh(log)
    return health_log_to_read(db, log, storage)


def confirm_health_log(
    db: Session,
    request,
    principal: Principal,
    storage: StorageBackend,
    log: HealthLog,
    payload: HealthLogConfirmRequest,
) -> HealthLogRead:
    ensure_health_log_owner(principal, log)
    if log.review_status == ReviewStatus.CONFIRMED.value:
        raise AppError(409, "ALREADY_CONFIRMED", "This health log is already confirmed.")
    if log.review_status != ReviewStatus.PENDING.value:
        raise AppError(409, "INVALID_STATE", "This health log is not pending")

    settings = get_settings()
    if (
        log.ai_label is not None
        and log.ai_conf is not None
        and log.ai_conf < settings.ai_confidence_threshold
        and not payload.confirm_anyway
    ):
        raise AppError(
            400,
            "CONFIRMATION_REQUIRED",
            "Low-confidence AI suggestion requires confirm_anyway=true",
        )

    now = datetime.now(UTC)
    log.status = payload.final_status.value
    log.review_status = ReviewStatus.CONFIRMED.value
    log.confirmed_by = principal.user.id
    log.confirmed_at = now
    log.label_corrected = log.ai_label is not None and payload.final_status.value != log.ai_label
    if payload.notes is not None:
        log.notes = payload.notes

    asset = db.get(Asset, log.asset_id)
    ticket = None
    if log.status in {HealthStatus.BLOCKED.value, HealthStatus.OVERFLOW.value}:
        if asset is None:
            raise AppError(500, "INTERNAL_ERROR", "Asset for health log is missing")
        ticket = create_ticket_for_log(db, log, asset, principal.user.id)

    write_audit(
        db,
        request,
        action="health_logs.confirm",
        entity_type="health_log",
        entity_id=log.id,
        actor_user_id=principal.user.id,
        details={
            "status": log.status,
            "ticket_id": ticket.id if ticket is not None else None,
            "label_corrected": log.label_corrected,
        },
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "ALREADY_CONFIRMED", "This health log is already confirmed.") from exc
    if ticket is not None:
        try:
            deliver_pending_emails(db)
        except Exception:
            logger.exception("Email delivery after health-log confirmation failed")
    db.refresh(log)
    return health_log_to_read(db, log, storage)


def reject_health_log(
    db: Session,
    request,
    principal: Principal,
    storage: StorageBackend,
    log: HealthLog,
    payload: HealthLogRejectRequest,
) -> HealthLogRead:
    ensure_health_log_owner(principal, log)
    if log.review_status != ReviewStatus.PENDING.value:
        raise AppError(409, "INVALID_STATE", "Only pending health logs can be rejected")
    log.review_status = ReviewStatus.REJECTED.value
    if payload.notes is not None:
        log.notes = payload.notes
    write_audit(
        db,
        request,
        action="health_logs.reject",
        entity_type="health_log",
        entity_id=log.id,
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(log)
    return health_log_to_read(db, log, storage)


async def add_photo(
    db: Session,
    request,
    principal: Principal,
    storage: StorageBackend,
    log: HealthLog,
    upload,
) -> PhotoRead:
    ensure_health_log_owner(principal, log)
    if log.review_status != ReviewStatus.PENDING.value:
        raise AppError(409, "INVALID_STATE", "Photos can only be added to pending health logs")
    existing = db.scalar(
        select(func.count()).select_from(Photo).where(Photo.health_log_id == log.id)
    )
    if (existing or 0) >= 5:
        raise AppError(422, "VALIDATION_ERROR", "At most five photos are allowed")
    has_primary = bool(
        db.scalar(
            select(func.count())
            .select_from(Photo)
            .where(Photo.health_log_id == log.id, Photo.is_primary.is_(True))
        )
    )

    prepared = await prepare_photo(upload)
    try:
        storage.put_bytes(prepared.storage_key, prepared.data, prepared.content_type)
        photo = Photo(
            health_log_id=log.id,
            uploaded_by=principal.user.id,
            bucket=storage.bucket,
            storage_key=prepared.storage_key,
            original_filename=prepared.original_filename,
            content_type=prepared.content_type,
            size_bytes=prepared.size_bytes,
            sha256=prepared.sha256,
            phash=prepared.phash,
            width=prepared.width,
            height=prepared.height,
            is_primary=not has_primary,
            privacy_blurred=prepared.privacy_blurred,
            blur_method=prepared.blur_method,
        )
        db.add(photo)
        db.flush()
        write_audit(
            db,
            request,
            action="health_logs.photo_add",
            entity_type="health_log",
            entity_id=log.id,
            actor_user_id=principal.user.id,
            details={"photo_id": photo.id},
        )
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete_object(prepared.storage_key)
        except Exception:
            logger.exception("Failed to clean up uploaded photo %s", prepared.storage_key)
        raise
    db.refresh(photo)
    return _photo_to_read(db, photo, storage)


def get_photo_or_404(db: Session, photo_id: int) -> Photo:
    photo = db.get(Photo, photo_id)
    if photo is None:
        raise AppError(404, "NOT_FOUND", "Photo not found")
    return photo


def ensure_photo_visible(db: Session, principal: Principal, photo: Photo) -> None:
    log = db.get(HealthLog, photo.health_log_id)
    if log is None:
        raise AppError(404, "NOT_FOUND", "Photo not found")
    ensure_health_log_visible(principal, log)


def get_photo_read(db: Session, photo: Photo, storage: StorageBackend) -> PhotoRead:
    return _photo_to_read(db, photo, storage)


def photos_for_log(
    db: Session,
    storage: StorageBackend,
    log_id: int,
) -> list[PhotoRead]:
    get_health_log_or_404(db, log_id)
    return _photos_for_log(db, log_id, storage)


def page_count(total: int, page_size: int) -> int:
    return math.ceil(total / page_size) if total else 0
