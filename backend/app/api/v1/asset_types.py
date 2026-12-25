import math
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentPrincipal, DbSession, Principal, require_roles
from app.core.errors import AppError
from app.models.enums import RoleName
from app.models.reference import AssetType
from app.schemas.reference import (
    AssetTypeCreate,
    AssetTypeListResponse,
    AssetTypeRead,
    AssetTypeUpdate,
)
from app.services.audit import write_audit

router = APIRouter(prefix="/asset-types", tags=["asset-types"])
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


def _asset_type_read(asset_type: AssetType) -> AssetTypeRead:
    return AssetTypeRead(
        id=asset_type.id,
        code=asset_type.code,
        name=asset_type.name,
        description=asset_type.description,
        is_active=asset_type.is_active,
    )


def _get_asset_type(db: Session, asset_type_id: int) -> AssetType:
    asset_type = db.get(AssetType, asset_type_id)
    if asset_type is None:
        raise AppError(404, "NOT_FOUND", "Asset type not found")
    return asset_type


@router.get("", response_model=AssetTypeListResponse, summary="List asset types")
def list_asset_types(
    db: DbSession,
    _: CurrentPrincipal,
    is_active: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AssetTypeListResponse:
    conditions = []
    if is_active is not None:
        conditions.append(AssetType.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(AssetType).where(*conditions)) or 0
    rows = db.scalars(
        select(AssetType)
        .where(*conditions)
        .order_by(AssetType.name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AssetTypeListResponse(
        items=[_asset_type_read(row) for row in rows],
        page=page,
        page_size=page_size,
        total=total,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.post("", response_model=AssetTypeRead, status_code=201, summary="Create an asset type")
def create_asset_type(
    payload: AssetTypeCreate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> AssetTypeRead:
    if db.scalar(select(AssetType.id).where(AssetType.code == payload.code)) is not None:
        raise AppError(409, "DUPLICATE_RESOURCE", "Asset type code already exists")
    asset_type = AssetType(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        is_active=payload.is_active,
    )
    db.add(asset_type)
    try:
        db.flush()
        write_audit(
            db,
            request,
            action="asset_types.create",
            entity_type="asset_type",
            entity_id=asset_type.id,
            actor_user_id=principal.user.id,
            details={"code": asset_type.code},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "DUPLICATE_RESOURCE", "Asset type code already exists") from exc
    db.refresh(asset_type)
    return _asset_type_read(asset_type)


@router.patch("/{asset_type_id}", response_model=AssetTypeRead, summary="Update an asset type")
def update_asset_type(
    asset_type_id: int,
    payload: AssetTypeUpdate,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> AssetTypeRead:
    asset_type = _get_asset_type(db, asset_type_id)
    if payload.name is not None:
        asset_type.name = payload.name
    if "description" in payload.model_fields_set:
        asset_type.description = payload.description
    if payload.is_active is not None:
        asset_type.is_active = payload.is_active
    write_audit(
        db,
        request,
        action="asset_types.update",
        entity_type="asset_type",
        entity_id=asset_type.id,
        actor_user_id=principal.user.id,
        details={"code": asset_type.code, "is_active": asset_type.is_active},
    )
    db.commit()
    db.refresh(asset_type)
    return _asset_type_read(asset_type)
