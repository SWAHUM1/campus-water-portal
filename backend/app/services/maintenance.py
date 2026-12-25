import math
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Principal
from app.core.errors import AppError
from app.models.assets import Asset
from app.models.auth import User
from app.models.tickets import MaintenanceRecord, Ticket
from app.schemas.tickets import MaintenanceCreate, MaintenanceRead, MaintenanceUpdate
from app.services.access import is_admin
from app.services.audit import write_audit


def maintenance_to_read(db: Session, record: MaintenanceRecord) -> MaintenanceRead:
    asset = db.get(Asset, record.asset_id)
    performer = db.get(User, record.performed_by)
    return MaintenanceRead(
        id=record.id,
        asset_id=record.asset_id,
        asset_code=asset.asset_code if asset is not None else None,
        ticket_id=record.ticket_id,
        performed_by=record.performed_by,
        performed_by_username=performer.username if performer is not None else None,
        activity_type=record.activity_type,
        description=record.description,
        performed_at=record.performed_at,
        created_at=record.created_at,
    )


def get_maintenance_or_404(db: Session, record_id: int) -> MaintenanceRecord:
    record = db.get(MaintenanceRecord, record_id)
    if record is None:
        raise AppError(404, "NOT_FOUND", "Maintenance record not found")
    return record


def _maintenance_sort(sort: str | None):
    value = sort or "-performed_at"
    descending = value.startswith("-")
    field = value.lstrip("-")
    allowed = {
        "performed_at": MaintenanceRecord.performed_at,
        "created_at": MaintenanceRecord.created_at,
        "activity_type": MaintenanceRecord.activity_type,
    }
    column = allowed.get(field)
    if column is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Unsupported sort field",
            {"field": "sort", "allowed": sorted(allowed)},
        )
    return column.desc() if descending else column.asc()


def list_maintenance(
    db: Session,
    *,
    asset_id: int | None,
    ticket_id: int | None,
    performed_by: int | None,
    from_: datetime | None,
    to: datetime | None,
    page: int,
    page_size: int,
    sort: str | None,
) -> tuple[list[MaintenanceRead], int]:
    conditions = []
    if asset_id is not None:
        conditions.append(MaintenanceRecord.asset_id == asset_id)
    if ticket_id is not None:
        conditions.append(MaintenanceRecord.ticket_id == ticket_id)
    if performed_by is not None:
        conditions.append(MaintenanceRecord.performed_by == performed_by)
    if from_ is not None:
        conditions.append(MaintenanceRecord.performed_at >= from_)
    if to is not None:
        conditions.append(MaintenanceRecord.performed_at <= to)

    total = db.scalar(select(func.count()).select_from(MaintenanceRecord).where(*conditions)) or 0
    records = db.scalars(
        select(MaintenanceRecord)
        .where(*conditions)
        .order_by(_maintenance_sort(sort))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [maintenance_to_read(db, record) for record in records], total


def create_maintenance(
    db: Session,
    request,
    principal: Principal,
    payload: MaintenanceCreate,
) -> MaintenanceRead:
    asset = db.get(Asset, payload.asset_id)
    if asset is None or not asset.is_active:
        raise AppError(422, "VALIDATION_ERROR", "Asset is not active or does not exist")
    if payload.ticket_id is not None:
        ticket = db.get(Ticket, payload.ticket_id)
        if ticket is None or ticket.asset_id != asset.id:
            raise AppError(422, "VALIDATION_ERROR", "Ticket does not belong to this asset")

    record = MaintenanceRecord(
        asset_id=asset.id,
        ticket_id=payload.ticket_id,
        performed_by=principal.user.id,
        activity_type=payload.activity_type.strip(),
        description=payload.description,
        performed_at=payload.performed_at or datetime.now(UTC),
    )
    db.add(record)
    db.flush()
    write_audit(
        db,
        request,
        action="maintenance.create",
        entity_type="maintenance_record",
        entity_id=record.id,
        actor_user_id=principal.user.id,
        details={"asset_id": asset.id, "ticket_id": record.ticket_id},
    )
    db.commit()
    db.refresh(record)
    return maintenance_to_read(db, record)


def update_maintenance(
    db: Session,
    request,
    principal: Principal,
    record: MaintenanceRecord,
    payload: MaintenanceUpdate,
) -> MaintenanceRead:
    if not is_admin(principal) and record.performed_by != principal.user.id:
        raise AppError(403, "FORBIDDEN", "You cannot edit this maintenance record")
    if payload.activity_type is not None:
        record.activity_type = payload.activity_type.strip()
    if payload.description is not None:
        record.description = payload.description
    if payload.performed_at is not None:
        record.performed_at = payload.performed_at
    write_audit(
        db,
        request,
        action="maintenance.update",
        entity_type="maintenance_record",
        entity_id=record.id,
        actor_user_id=principal.user.id,
        details={"asset_id": record.asset_id},
    )
    db.commit()
    db.refresh(record)
    return maintenance_to_read(db, record)


def page_count(total: int, page_size: int) -> int:
    return math.ceil(total / page_size) if total else 0
