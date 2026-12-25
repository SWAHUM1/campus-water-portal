import math
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentPrincipal, DbSession, Principal, require_roles
from app.core.errors import AppError
from app.models.enums import RoleName
from app.models.reference import Campus
from app.schemas.reference import (
    CampusCreate,
    CampusListResponse,
    CampusRead,
    CampusUpdate,
)
from app.services.audit import write_audit
from app.services.reference import campus_to_read, point_wkt, polygon_wkt

router = APIRouter(prefix="/campuses", tags=["campuses"])
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


def _get_campus(db: Session, campus_id: int) -> Campus:
    campus = db.get(Campus, campus_id)
    if campus is None:
        raise AppError(404, "NOT_FOUND", "Campus not found")
    return campus


@router.get("", response_model=CampusListResponse, summary="List campuses")
def list_campuses(
    db: DbSession,
    _: CurrentPrincipal,
    is_active: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> CampusListResponse:
    conditions = []
    if is_active is not None:
        conditions.append(Campus.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(Campus).where(*conditions)) or 0
    rows = db.scalars(
        select(Campus)
        .where(*conditions)
        .order_by(Campus.name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return CampusListResponse(
        items=[CampusRead(**campus_to_read(row)) for row in rows],
        page=page,
        page_size=page_size,
        total=total,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.post("", response_model=CampusRead, status_code=201, summary="Create a campus")
def create_campus(
    payload: CampusCreate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> CampusRead:
    if db.scalar(select(Campus.id).where(Campus.code == payload.code)) is not None:
        raise AppError(409, "DUPLICATE_RESOURCE", "Campus code already exists")
    campus = Campus(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        boundary=polygon_wkt(payload.boundary) if payload.boundary else None,
        center=point_wkt(payload.center.latitude, payload.center.longitude)
        if payload.center
        else None,
        default_zoom=payload.default_zoom,
        is_active=payload.is_active,
        total_known_assets=payload.total_known_assets,
    )
    db.add(campus)
    try:
        db.flush()
        write_audit(
            db,
            request,
            action="campuses.create",
            entity_type="campus",
            entity_id=campus.id,
            actor_user_id=principal.user.id,
            details={"code": campus.code},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "DUPLICATE_RESOURCE", "Campus code already exists") from exc
    db.refresh(campus)
    return CampusRead(**campus_to_read(campus))


@router.get("/{campus_id}", response_model=CampusRead, summary="Campus detail")
def get_campus(
    campus_id: int,
    db: DbSession,
    _: CurrentPrincipal,
) -> CampusRead:
    return CampusRead(**campus_to_read(_get_campus(db, campus_id)))


@router.patch("/{campus_id}", response_model=CampusRead, summary="Update a campus")
def update_campus(
    campus_id: int,
    payload: CampusUpdate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> CampusRead:
    campus = _get_campus(db, campus_id)
    if payload.code is not None and payload.code != campus.code:
        if db.scalar(select(Campus.id).where(Campus.code == payload.code)) is not None:
            raise AppError(409, "DUPLICATE_RESOURCE", "Campus code already exists")
        campus.code = payload.code
    if payload.name is not None:
        campus.name = payload.name
    if "description" in payload.model_fields_set:
        campus.description = payload.description
    if "boundary" in payload.model_fields_set:
        campus.boundary = polygon_wkt(payload.boundary) if payload.boundary else None
    if "center" in payload.model_fields_set:
        campus.center = (
            point_wkt(payload.center.latitude, payload.center.longitude) if payload.center else None
        )
    if payload.default_zoom is not None:
        campus.default_zoom = payload.default_zoom
    if payload.is_active is not None:
        campus.is_active = payload.is_active
    if "total_known_assets" in payload.model_fields_set:
        campus.total_known_assets = payload.total_known_assets
    write_audit(
        db,
        request,
        action="campuses.update",
        entity_type="campus",
        entity_id=campus.id,
        actor_user_id=principal.user.id,
        details={"code": campus.code},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "DUPLICATE_RESOURCE", "Campus code already exists") from exc
    db.refresh(campus)
    return CampusRead(**campus_to_read(campus))
