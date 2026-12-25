from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import DbSession, Principal, require_roles
from app.models.enums import RoleName
from app.models.operations import AuditLog
from app.schemas.operations import AuditLogListResponse, AuditLogRead
from app.services.assets import page_count

router = APIRouter(prefix="/audit-logs", tags=["audit"])
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


@router.get("", response_model=AuditLogListResponse, summary="Search audit logs")
def get_audit_logs(
    db: DbSession,
    _: AdminPrincipal,
    actor_user_id: Annotated[int | None, Query(gt=0)] = None,
    action: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
    entity_type: Annotated[str | None, Query(min_length=1, max_length=60)] = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AuditLogListResponse:
    conditions = []
    if actor_user_id is not None:
        conditions.append(AuditLog.actor_user_id == actor_user_id)
    if action is not None:
        conditions.append(AuditLog.action == action)
    if entity_type is not None:
        conditions.append(AuditLog.entity_type == entity_type)
    if from_ is not None:
        conditions.append(AuditLog.created_at >= from_)
    if to is not None:
        conditions.append(AuditLog.created_at <= to)

    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions)) or 0
    rows = db.scalars(
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AuditLogListResponse(
        items=[
            AuditLogRead(
                id=row.id,
                actor_user_id=row.actor_user_id,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                request_id=row.request_id,
                ip_address=str(row.ip_address) if row.ip_address is not None else None,
                user_agent=row.user_agent,
                details=row.details,
                created_at=row.created_at,
            )
            for row in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )
