from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.api.deps import (
    CurrentPrincipal,
    DbSession,
    Principal,
    StorageDep,
    require_roles,
)
from app.models.enums import HealthStatus, RoleName, TicketPriority, TicketStatus
from app.models.risk import RiskScore
from app.schemas.assets import (
    AssetCreate,
    AssetGeoJSONResponse,
    AssetListResponse,
    AssetRead,
    AssetUpdate,
    RiskScoreListResponse,
    RiskScoreRead,
)
from app.schemas.health import HealthLogListResponse
from app.schemas.tickets import MaintenanceListResponse, TicketListResponse
from app.services.assets import (
    asset_geojson,
    bbox_tuple,
    create_asset,
    deactivate_asset,
    get_asset_or_404,
    get_asset_read,
    list_assets,
    page_count,
    update_asset,
)
from app.services.health_logs import asset_health_history
from app.services.maintenance import list_maintenance
from app.services.tickets import list_tickets

router = APIRouter(prefix="/assets", tags=["assets"])
field_admin_only = require_roles(RoleName.FIELD_USER, RoleName.ADMIN)
FieldAdminPrincipal = Annotated[Principal, Depends(field_admin_only)]
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


@router.get("", response_model=AssetListResponse, summary="List and filter assets")
def get_assets(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    asset_type_id: Annotated[int | None, Query(gt=0)] = None,
    status: Annotated[HealthStatus | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=160)] = None,
    bbox: Annotated[str | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    sort: Annotated[str | None, Query(max_length=40)] = None,
) -> AssetListResponse:
    items, total = list_assets(
        db,
        campus_id=campus_id,
        asset_type_id=asset_type_id,
        status=status,
        q=q,
        bbox=bbox_tuple(bbox),
        is_active=is_active,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return AssetListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )


@router.get("/geojson", response_model=AssetGeoJSONResponse, summary="Assets as GeoJSON")
def get_assets_geojson(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    asset_type_id: Annotated[int | None, Query(gt=0)] = None,
    status: Annotated[HealthStatus | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=160)] = None,
    bbox: Annotated[str | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
) -> AssetGeoJSONResponse:
    return AssetGeoJSONResponse(
        **asset_geojson(
            db,
            campus_id=campus_id,
            asset_type_id=asset_type_id,
            status=status,
            q=q,
            bbox=bbox_tuple(bbox),
            is_active=is_active,
        )
    )


@router.post("", response_model=AssetRead, status_code=201, summary="Register an asset")
def create_new_asset(
    payload: AssetCreate,
    request: Request,
    principal: FieldAdminPrincipal,
    db: DbSession,
) -> AssetRead:
    return create_asset(db, request, principal, payload)


@router.get("/{asset_id}", response_model=AssetRead, summary="Asset detail")
def get_asset_detail(
    asset_id: int,
    db: DbSession,
    _: CurrentPrincipal,
) -> AssetRead:
    get_asset_or_404(db, asset_id)
    return get_asset_read(db, asset_id)


@router.patch("/{asset_id}", response_model=AssetRead, summary="Edit an asset")
def edit_asset(
    asset_id: int,
    payload: AssetUpdate,
    request: Request,
    principal: FieldAdminPrincipal,
    db: DbSession,
) -> AssetRead:
    asset = get_asset_or_404(db, asset_id)
    return update_asset(db, request, principal, asset, payload)


@router.delete("/{asset_id}", response_model=AssetRead, summary="Soft-deactivate an asset")
def remove_asset(
    asset_id: int,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> AssetRead:
    asset = get_asset_or_404(db, asset_id)
    return deactivate_asset(db, request, principal, asset)


@router.get(
    "/{asset_id}/health-logs",
    response_model=HealthLogListResponse,
    summary="Confirmed health history for an asset",
)
def get_asset_health_logs(
    asset_id: int,
    db: DbSession,
    storage: StorageDep,
    _: CurrentPrincipal,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HealthLogListResponse:
    get_asset_or_404(db, asset_id)
    items, total = asset_health_history(
        db,
        storage,
        asset_id=asset_id,
        from_=from_,
        to=to,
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


@router.get(
    "/{asset_id}/tickets",
    response_model=TicketListResponse,
    summary="Tickets for an asset",
)
def get_asset_tickets(
    asset_id: int,
    db: DbSession,
    _: CurrentPrincipal,
    status: Annotated[TicketStatus | None, Query()] = None,
    priority: Annotated[TicketPriority | None, Query()] = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> TicketListResponse:
    get_asset_or_404(db, asset_id)
    items, total = list_tickets(
        db,
        status=status,
        priority=priority,
        assigned_to=None,
        asset_id=asset_id,
        campus_id=None,
        from_=from_,
        to=to,
        page=page,
        page_size=page_size,
        sort="-created_at",
    )
    return TicketListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )


@router.get(
    "/{asset_id}/risk",
    response_model=RiskScoreListResponse,
    summary="Latest and recent risk scores for an asset",
)
def get_asset_risk(
    asset_id: int,
    db: DbSession,
    _: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 30,
) -> RiskScoreListResponse:
    get_asset_or_404(db, asset_id)
    scores = db.scalars(
        select(RiskScore)
        .where(RiskScore.asset_id == asset_id)
        .order_by(RiskScore.scored_at.desc())
        .limit(limit)
    ).all()
    return RiskScoreListResponse(
        items=[
            RiskScoreRead(
                asset_id=score.asset_id,
                scored_at=score.scored_at,
                risk=score.risk,
                top_factors=score.top_factors,
                model_version=score.model_version,
                features=score.features,
            )
            for score in scores
        ]
    )


@router.get(
    "/{asset_id}/maintenance",
    response_model=MaintenanceListResponse,
    summary="Maintenance history for an asset",
)
def get_asset_maintenance(
    asset_id: int,
    db: DbSession,
    _: CurrentPrincipal,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> MaintenanceListResponse:
    get_asset_or_404(db, asset_id)
    items, total = list_maintenance(
        db,
        asset_id=asset_id,
        ticket_id=None,
        performed_by=None,
        from_=None,
        to=None,
        page=page,
        page_size=page_size,
        sort="-performed_at",
    )
    return MaintenanceListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )
