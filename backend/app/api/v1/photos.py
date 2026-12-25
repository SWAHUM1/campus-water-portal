from fastapi import APIRouter, Response

from app.api.deps import CurrentPrincipal, DbSession, StorageDep
from app.schemas.health import PhotoRead
from app.services.health_logs import (
    ensure_photo_visible,
    get_photo_or_404,
    get_photo_read,
)

router = APIRouter(prefix="/photos", tags=["photos"])


@router.get("/{photo_id}", response_model=PhotoRead, summary="Photo metadata and signed URL")
def get_photo(
    photo_id: int,
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
) -> PhotoRead:
    photo = get_photo_or_404(db, photo_id)
    ensure_photo_visible(db, principal, photo)
    return get_photo_read(db, photo, storage)


@router.get("/{photo_id}/content", summary="Authenticated photo stream fallback")
def get_photo_content(
    photo_id: int,
    db: DbSession,
    storage: StorageDep,
    principal: CurrentPrincipal,
) -> Response:
    photo = get_photo_or_404(db, photo_id)
    ensure_photo_visible(db, principal, photo)
    return Response(
        content=storage.get_bytes(photo.storage_key),
        media_type=photo.content_type,
        headers={"Cache-Control": "private, no-store"},
    )
