from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.api.deps import DbSession, Principal, require_roles
from app.core.errors import AppError
from app.models.assets import Asset
from app.models.enums import DuplicateKind, DuplicateStatus, RoleName
from app.models.health import HealthLog, Photo
from app.models.operations import DuplicateCandidate
from app.models.reference import Campus
from app.schemas.duplicates import (
    DuplicateAssetSummary,
    DuplicateCandidateRead,
    DuplicateListResponse,
    DuplicatePhotoSummary,
    DuplicateReviewRequest,
    DuplicateScanRequest,
    DuplicateScanResponse,
)
from app.services.audit import write_audit
from app.services.duplicates import list_duplicate_candidates, scan_duplicates
from app.services.storage import get_storage

router = APIRouter(prefix="/duplicates", tags=["duplicates"])
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


def _preview_url(photo: Photo) -> str | None:
    storage = get_storage()
    if not storage.settings.storage_configured:
        return None
    try:
        return storage.signed_url(photo.storage_key)
    except AppError:
        return None


def _render(
    db: DbSession,
    candidates: list[DuplicateCandidate],
) -> list[DuplicateCandidateRead]:
    photo_ids = {
        value
        for item in candidates
        for value in (item.photo_a_id, item.photo_b_id)
        if value is not None
    }
    asset_ids = {
        value
        for item in candidates
        for value in (item.asset_a_id, item.asset_b_id)
        if value is not None
    }
    photos = {
        photo.id: photo
        for photo in (
            db.scalars(select(Photo).where(Photo.id.in_(photo_ids))).all() if photo_ids else []
        )
    }
    health_log_ids = {photo.health_log_id for photo in photos.values()}
    health_logs = {
        log.id: log
        for log in (
            db.scalars(select(HealthLog).where(HealthLog.id.in_(health_log_ids))).all()
            if health_log_ids
            else []
        )
    }
    asset_ids.update(log.asset_id for log in health_logs.values())
    assets = {
        asset.id: asset
        for asset in (
            db.scalars(select(Asset).where(Asset.id.in_(asset_ids))).all() if asset_ids else []
        )
    }

    def photo_summary(photo_id: int | None) -> DuplicatePhotoSummary | None:
        if photo_id is None:
            return None
        photo = photos.get(photo_id)
        if photo is None:
            return None
        health_log = health_logs.get(photo.health_log_id)
        if health_log is None:
            return None
        asset = assets.get(health_log.asset_id)
        if asset is None:
            return None
        return DuplicatePhotoSummary(
            id=photo.id,
            health_log_id=photo.health_log_id,
            asset_id=asset.id,
            asset_code=asset.asset_code,
            asset_name=asset.name,
            is_primary=photo.is_primary,
            created_at=photo.created_at,
            preview_url=_preview_url(photo),
        )

    def asset_summary(asset_id: int | None) -> DuplicateAssetSummary | None:
        if asset_id is None:
            return None
        asset = assets.get(asset_id)
        if asset is None:
            return None
        return DuplicateAssetSummary(
            id=asset.id,
            asset_code=asset.asset_code,
            name=asset.name,
            campus_id=asset.campus_id,
            asset_type_id=asset.asset_type_id,
        )

    return [
        DuplicateCandidateRead(
            id=item.id,
            kind=item.kind,
            status=item.status,
            similarity=item.similarity,
            details=item.details or {},
            created_at=item.created_at,
            reviewed_by=item.reviewed_by,
            reviewed_at=item.reviewed_at,
            photo_a=photo_summary(item.photo_a_id),
            photo_b=photo_summary(item.photo_b_id),
            asset_a=asset_summary(item.asset_a_id),
            asset_b=asset_summary(item.asset_b_id),
        )
        for item in candidates
    ]


@router.get(
    "",
    response_model=DuplicateListResponse,
    summary="List duplicate candidates for review (admin)",
)
def list_candidates(
    db: DbSession,
    _: AdminPrincipal,
    status: Annotated[
        Literal["pending", "confirmed", "dismissed", "all"],
        Query(),
    ] = "pending",
    kind: Annotated[DuplicateKind | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DuplicateListResponse:
    resolved_status = None if status == "all" else status
    candidates, total = list_duplicate_candidates(
        db,
        status=resolved_status,
        kind=kind.value if kind else None,
        page=page,
        page_size=page_size,
    )
    return DuplicateListResponse(
        items=_render(db, candidates),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/scan",
    response_model=DuplicateScanResponse,
    summary="Scan for duplicate photos and nearby assets (admin)",
)
def scan(
    payload: DuplicateScanRequest,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> DuplicateScanResponse:
    if payload.campus_id is not None and db.get(Campus, payload.campus_id) is None:
        raise AppError(404, "NOT_FOUND", "Campus not found")
    result = scan_duplicates(
        db,
        campus_id=payload.campus_id,
        include_photos=payload.include_photos,
        include_assets=payload.include_assets,
    )
    write_audit(
        db,
        request,
        action="duplicates.scan",
        entity_type="duplicate_candidate",
        actor_user_id=principal.user.id,
        details={
            "campus_id": payload.campus_id,
            "include_photos": payload.include_photos,
            "include_assets": payload.include_assets,
            "scanned_photos": result.scanned_photos,
            "scanned_assets": result.scanned_assets,
            "new_photo_candidates": result.photo_candidates,
            "new_asset_candidates": result.asset_candidates,
        },
    )
    db.commit()
    return DuplicateScanResponse(
        scanned_photos=result.scanned_photos,
        scanned_assets=result.scanned_assets,
        new_photo_candidates=result.photo_candidates,
        new_asset_candidates=result.asset_candidates,
    )


@router.patch(
    "/{candidate_id}",
    response_model=DuplicateCandidateRead,
    summary="Confirm or dismiss a duplicate candidate (admin)",
)
def review_candidate(
    candidate_id: int,
    payload: DuplicateReviewRequest,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> DuplicateCandidateRead:
    candidate = db.get(DuplicateCandidate, candidate_id)
    if candidate is None:
        raise AppError(404, "NOT_FOUND", "Duplicate candidate not found")
    if candidate.status != DuplicateStatus.PENDING.value:
        raise AppError(
            409,
            "ALREADY_REVIEWED",
            "Duplicate candidate has already been reviewed",
        )
    candidate.status = payload.status
    candidate.reviewed_by = principal.user.id
    candidate.reviewed_at = datetime.now(UTC)
    if payload.note:
        candidate.details = {**(candidate.details or {}), "review_note": payload.note}
    write_audit(
        db,
        request,
        action="duplicates.review",
        entity_type="duplicate_candidate",
        entity_id=candidate.id,
        actor_user_id=principal.user.id,
        details={"status": payload.status, "kind": candidate.kind},
    )
    db.commit()
    db.refresh(candidate)
    return _render(db, [candidate])[0]
