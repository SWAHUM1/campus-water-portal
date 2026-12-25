from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentPrincipal, DbSession
from app.schemas.operations import (
    NotificationListResponse,
    NotificationRead,
    NotificationReadAllResponse,
)
from app.services.notifications import (
    list_notifications,
    mark_all_read,
    mark_read,
    page_count,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse, summary="Own notifications")
def get_notifications(
    db: DbSession,
    principal: CurrentPrincipal,
    unread_only: Annotated[bool, Query()] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> NotificationListResponse:
    items, total = list_notifications(
        db,
        principal.user.id,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )
    return NotificationListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )


@router.patch("/read-all", response_model=NotificationReadAllResponse, summary="Mark all read")
def read_all(
    db: DbSession,
    principal: CurrentPrincipal,
) -> NotificationReadAllResponse:
    return NotificationReadAllResponse(updated=mark_all_read(db, principal.user.id))


@router.patch("/{notification_id}/read", response_model=NotificationRead, summary="Mark one read")
def read_one(
    notification_id: int,
    db: DbSession,
    principal: CurrentPrincipal,
) -> NotificationRead:
    return mark_read(db, principal.user.id, notification_id)
