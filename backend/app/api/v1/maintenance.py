from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import CurrentPrincipal, DbSession, Principal, require_roles
from app.models.enums import RoleName
from app.schemas.tickets import (
    MaintenanceCreate,
    MaintenanceListResponse,
    MaintenanceRead,
    MaintenanceUpdate,
)
from app.services.maintenance import (
    create_maintenance,
    get_maintenance_or_404,
    list_maintenance,
    maintenance_to_read,
    page_count,
    update_maintenance,
)

router = APIRouter(prefix="/maintenance-records", tags=["maintenance"])
field_admin_only = require_roles(RoleName.FIELD_USER, RoleName.ADMIN)
FieldAdminPrincipal = Annotated[Principal, Depends(field_admin_only)]


@router.get("", response_model=MaintenanceListResponse, summary="List maintenance records")
def get_maintenance_records(
    db: DbSession,
    _: CurrentPrincipal,
    asset_id: Annotated[int | None, Query(gt=0)] = None,
    ticket_id: Annotated[int | None, Query(gt=0)] = None,
    performed_by: Annotated[int | None, Query(gt=0)] = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    sort: Annotated[str | None, Query(max_length=40)] = None,
) -> MaintenanceListResponse:
    items, total = list_maintenance(
        db,
        asset_id=asset_id,
        ticket_id=ticket_id,
        performed_by=performed_by,
        from_=from_,
        to=to,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return MaintenanceListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )


@router.post("", response_model=MaintenanceRead, status_code=201, summary="Record maintenance")
def create_record(
    payload: MaintenanceCreate,
    request: Request,
    db: DbSession,
    principal: FieldAdminPrincipal,
) -> MaintenanceRead:
    return create_maintenance(db, request, principal, payload)


@router.get("/{record_id}", response_model=MaintenanceRead, summary="Maintenance detail")
def get_record(
    record_id: int,
    db: DbSession,
    _: CurrentPrincipal,
) -> MaintenanceRead:
    return maintenance_to_read(db, get_maintenance_or_404(db, record_id))


@router.patch("/{record_id}", response_model=MaintenanceRead, summary="Edit a maintenance record")
def edit_record(
    record_id: int,
    payload: MaintenanceUpdate,
    request: Request,
    db: DbSession,
    principal: CurrentPrincipal,
) -> MaintenanceRead:
    return update_maintenance(
        db,
        request,
        principal,
        get_maintenance_or_404(db, record_id),
        payload,
    )
