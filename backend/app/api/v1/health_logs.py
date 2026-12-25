from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile

from app.api.deps import (
    CurrentPrincipal,
    DbSession,
    Principal,
    StorageDep,
    require_roles,
)
from app.core.rate_limit import enforce_rate_limit, health_log_limiter
from app.models.enums import HealthStatus, ReviewStatus, RoleName
from app.schemas.health import (
    HealthLogConfirmRequest,
    HealthLogListResponse,
    HealthLogRead,
    HealthLogRejectRequest,
    PhotoListResponse,
    PhotoRead,
)
from app.services.access import ensure_health_log_visible
from app.services.health_logs import (
    add_photo,
    confirm_health_log,
    create_health_log,
    get_health_log_or_404,
    health_log_to_read,
    list_health_logs,
    page_count,
    photos_for_log,
    reject_health_log,
)

router = APIRouter(prefix="/health-logs", tags=["health-logs"])
field_admin_only = require_roles(RoleName.FIELD_USER, RoleName.ADMIN)
FieldAdminPrincipal = Annotated[Principal, Depends(field_admin_only)]


@router.get("", response_model=HealthLogListResponse, summary="List and filter health logs")
def get_health_logs(
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
    asset_id: Annotated[int | None, Query(gt=0)] = None,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    status: Annotated[HealthStatus | None, Query()] = None,
    review_status: Annotated[ReviewStatus | None, Query()] = None,
    reported_by: Annotated[int | None, Query(gt=0)] = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=160)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HealthLogListResponse:
    items, total = list_health_logs(
        db,
        storage,
        principal,
        asset_id=asset_id,
        campus_id=campus_id,
        status=status,
        review_status=review_status,
        reported_by=reported_by,
        from_=from_,
        to=to,
        q=q,
        page=page,
        page_size=page_size,
    )
    return HealthLogListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )


@router.post("", response_model=HealthLogRead, status_code=201, summary="Create a draft health log")
async def create_new_health_log(
    request: Request,
    principal: FieldAdminPrincipal,
    db: DbSession,
    storage: StorageDep,
    asset_id: Annotated[int, Form(gt=0)],
    photos: Annotated[list[UploadFile], File()],
    observed_at: Annotated[datetime | None, Form()] = None,
    latitude: Annotated[float | None, Form(ge=-90, le=90)] = None,
    longitude: Annotated[float | None, Form(ge=-180, le=180)] = None,
    location_accuracy_m: Annotated[float | None, Form(ge=0)] = None,
    notes: Annotated[str | None, Form(max_length=4000)] = None,
) -> HealthLogRead:
    key = str(principal.user.id)
    enforce_rate_limit(health_log_limiter, key, "Too many health-log submissions")
    health_log_limiter.hit(key)
    return await create_health_log(
        db,
        request,
        principal,
        storage,
        asset_id=asset_id,
        observed_at=observed_at,
        latitude=latitude,
        longitude=longitude,
        location_accuracy_m=location_accuracy_m,
        notes=notes,
        photos=photos,
    )


@router.get("/{log_id}", response_model=HealthLogRead, summary="Health log detail")
def get_health_log(
    log_id: int,
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
) -> HealthLogRead:
    log = get_health_log_or_404(db, log_id)
    ensure_health_log_visible(principal, log)
    return health_log_to_read(db, log, storage)


@router.patch(
    "/{log_id}/confirm",
    response_model=HealthLogRead,
    summary="Human-confirm a pending health log",
)
def confirm_log(
    log_id: int,
    payload: HealthLogConfirmRequest,
    request: Request,
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
) -> HealthLogRead:
    log = get_health_log_or_404(db, log_id)
    return confirm_health_log(db, request, principal, storage, log, payload)


@router.patch(
    "/{log_id}/reject",
    response_model=HealthLogRead,
    summary="Reject a pending health log",
)
def reject_log(
    log_id: int,
    payload: HealthLogRejectRequest,
    request: Request,
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
) -> HealthLogRead:
    log = get_health_log_or_404(db, log_id)
    return reject_health_log(db, request, principal, storage, log, payload)


@router.post(
    "/{log_id}/photos",
    response_model=PhotoRead,
    status_code=201,
    summary="Add a photo to a pending health log",
)
async def add_log_photo(
    log_id: int,
    request: Request,
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
    photo: Annotated[UploadFile, File()],
) -> PhotoRead:
    log = get_health_log_or_404(db, log_id)
    return await add_photo(db, request, principal, storage, log, photo)


@router.get(
    "/{log_id}/photos",
    response_model=PhotoListResponse,
    summary="Photo metadata and signed URLs for a health log",
)
def get_log_photos(
    log_id: int,
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
) -> PhotoListResponse:
    log = get_health_log_or_404(db, log_id)
    ensure_health_log_visible(principal, log)
    return PhotoListResponse(items=photos_for_log(db, storage, log_id))
