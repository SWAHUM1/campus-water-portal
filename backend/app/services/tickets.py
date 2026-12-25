import math
from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Principal
from app.core.errors import AppError
from app.models.assets import Asset
from app.models.auth import User
from app.models.enums import RoleName, TicketPriority, TicketStatus
from app.models.health import HealthLog
from app.models.operations import Notification
from app.models.reference import Role
from app.models.tickets import Ticket, TicketEvent
from app.schemas.tickets import (
    TicketAssignRequest,
    TicketCommentRequest,
    TicketEventRead,
    TicketRead,
    TicketResolveRequest,
    TicketSummary,
    TicketUpdate,
)
from app.services.access import ensure_ticket_operator, is_admin
from app.services.audit import write_audit
from app.services.email_delivery import queue_email_notification

OPEN_STATUSES = (
    TicketStatus.OPEN.value,
    TicketStatus.ACKNOWLEDGED.value,
    TicketStatus.IN_PROGRESS.value,
)


def _now(db: Session) -> datetime:
    return db.scalar(select(func.now()))


def _temp_ticket_number() -> str:
    return f"CWP-TMP-{uuid4().hex[:12]}"


def ticket_summary(ticket: Ticket) -> TicketSummary:
    return TicketSummary(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        status=TicketStatus(ticket.status),
        priority=TicketPriority(ticket.priority),
        created_at=ticket.created_at,
    )


def ticket_to_read(db: Session, ticket: Ticket) -> TicketRead:
    asset = db.get(Asset, ticket.asset_id)
    assignee = db.get(User, ticket.assigned_to) if ticket.assigned_to is not None else None
    return TicketRead(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        health_log_id=ticket.health_log_id,
        asset_id=ticket.asset_id,
        asset_code=asset.asset_code if asset is not None else None,
        asset_name=asset.name if asset is not None else None,
        title=ticket.title,
        description=ticket.description,
        status=TicketStatus(ticket.status),
        priority=TicketPriority(ticket.priority),
        created_by=ticket.created_by,
        assigned_to=ticket.assigned_to,
        assigned_to_username=assignee.username if assignee is not None else None,
        created_at=ticket.created_at,
        acknowledged_at=ticket.acknowledged_at,
        resolved_at=ticket.resolved_at,
        closed_at=ticket.closed_at,
        due_at=ticket.due_at,
        resolution_notes=ticket.resolution_notes,
        updated_at=ticket.updated_at,
    )


def get_ticket_or_404(db: Session, ticket_id: int) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise AppError(404, "NOT_FOUND", "Ticket not found")
    return ticket


def _event(
    db: Session,
    ticket: Ticket,
    *,
    actor_id: int | None,
    event_type: str,
    from_status: str | None = None,
    to_status: str | None = None,
    note: str | None = None,
    event_metadata: dict[str, Any] | None = None,
) -> TicketEvent:
    entry = TicketEvent(
        ticket_id=ticket.id,
        actor_id=actor_id,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        note=note,
        event_metadata=event_metadata,
    )
    db.add(entry)
    return entry


def _add_notification(
    db: Session,
    *,
    user_id: int | None,
    event_type: str,
    ticket: Ticket,
    health_log_id: int | None,
    title: str,
    body: str,
) -> None:
    if user_id is None:
        return
    db.add(
        Notification(
            user_id=user_id,
            channel="in_app",
            event_type=event_type,
            ticket_id=ticket.id,
            health_log_id=health_log_id,
            title=title[:200],
            body=body,
            status="sent",
            sent_at=_now(db),
        )
    )
    queue_email_notification(
        db,
        user_id=user_id,
        event_type=event_type,
        ticket_id=ticket.id,
        health_log_id=health_log_id,
        title=title,
        body=body,
    )


def notify_ticket_created(db: Session, ticket: Ticket, log: HealthLog, asset: Asset) -> None:
    admins = list(
        db.scalars(
            select(User)
            .join(Role, User.role_id == Role.id)
            .where(Role.name == RoleName.ADMIN.value, User.is_active.is_(True))
        ).all()
    )
    recipients = {user.id for user in admins}
    recipients.add(log.reported_by)
    for user_id in sorted(recipients):
        _add_notification(
            db,
            user_id=user_id,
            event_type="ticket.created",
            ticket=ticket,
            health_log_id=log.id,
            title=f"New {log.status} ticket for {asset.asset_code}",
            body=f"{asset.name}: {log.status} reported and confirmed.",
        )


def _notify_ticket_event(db: Session, ticket: Ticket, user_id: int | None, title: str) -> None:
    _add_notification(
        db,
        user_id=user_id,
        event_type=f"ticket.{ticket.status}",
        ticket=ticket,
        health_log_id=ticket.health_log_id,
        title=title,
        body=f"Ticket {ticket.ticket_number} is now {ticket.status}.",
    )


def create_ticket_for_log(db: Session, log: HealthLog, asset: Asset, actor_id: int) -> Ticket:
    priority = TicketPriority.CRITICAL if log.status == "overflow" else TicketPriority.HIGH
    ticket = Ticket(
        ticket_number=_temp_ticket_number(),
        health_log_id=log.id,
        asset_id=asset.id,
        title=f"{asset.asset_code}: {log.status}",
        description=log.notes,
        status=TicketStatus.OPEN.value,
        priority=priority.value,
        created_by=actor_id,
    )
    db.add(ticket)
    db.flush()
    ticket.ticket_number = f"CWP-{ticket.id:06d}"
    _event(
        db,
        ticket,
        actor_id=actor_id,
        event_type="created",
        to_status=TicketStatus.OPEN.value,
        note="Ticket created from confirmed health log.",
    )
    notify_ticket_created(db, ticket, log, asset)
    db.flush()
    return ticket


def _ticket_sort(sort: str | None):
    value = sort or "-created_at"
    descending = value.startswith("-")
    field = value.lstrip("-")
    allowed = {
        "created_at": Ticket.created_at,
        "updated_at": Ticket.updated_at,
        "priority": Ticket.priority,
        "status": Ticket.status,
        "due_at": Ticket.due_at,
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


def list_tickets(
    db: Session,
    *,
    status: TicketStatus | None,
    priority: TicketPriority | None,
    assigned_to: int | None,
    asset_id: int | None,
    campus_id: int | None,
    from_: datetime | None,
    to: datetime | None,
    page: int,
    page_size: int,
    sort: str | None,
) -> tuple[list[TicketRead], int]:
    conditions = []
    if status is not None:
        conditions.append(Ticket.status == status.value)
    if priority is not None:
        conditions.append(Ticket.priority == priority.value)
    if assigned_to is not None:
        conditions.append(Ticket.assigned_to == assigned_to)
    if asset_id is not None:
        conditions.append(Ticket.asset_id == asset_id)
    if from_ is not None:
        conditions.append(Ticket.created_at >= from_)
    if to is not None:
        conditions.append(Ticket.created_at <= to)

    count_stmt = select(func.count()).select_from(Ticket)
    rows_stmt = select(Ticket)
    if campus_id is not None:
        count_stmt = count_stmt.join(Asset, Ticket.asset_id == Asset.id)
        rows_stmt = rows_stmt.join(Asset, Ticket.asset_id == Asset.id)
        conditions.append(Asset.campus_id == campus_id)

    total = db.scalar(count_stmt.where(*conditions)) or 0
    tickets = db.scalars(
        rows_stmt.where(*conditions)
        .order_by(_ticket_sort(sort))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [ticket_to_read(db, ticket) for ticket in tickets], total


def ticket_timeline(db: Session, ticket_id: int) -> list[TicketEventRead]:
    get_ticket_or_404(db, ticket_id)
    events = db.scalars(
        select(TicketEvent)
        .where(TicketEvent.ticket_id == ticket_id)
        .order_by(TicketEvent.created_at, TicketEvent.id)
    ).all()
    return [
        TicketEventRead(
            id=event.id,
            ticket_id=event.ticket_id,
            actor_id=event.actor_id,
            event_type=event.event_type,
            from_status=event.from_status,
            to_status=event.to_status,
            note=event.note,
            event_metadata=event.event_metadata,
            created_at=event.created_at,
        )
        for event in events
    ]


def _state_conflict(message: str) -> AppError:
    return AppError(409, "TICKET_STATE_CONFLICT", message)


def _apply_status_change(
    db: Session,
    ticket: Ticket,
    *,
    actor_id: int,
    new_status: TicketStatus,
    note: str | None,
) -> None:
    current = ticket.status
    if current in {TicketStatus.CLOSED.value, TicketStatus.CANCELLED.value}:
        raise _state_conflict("Closed or cancelled tickets cannot be changed")
    if new_status.value == current:
        return

    now = _now(db)
    ticket.status = new_status.value
    if new_status == TicketStatus.ACKNOWLEDGED and ticket.acknowledged_at is None:
        ticket.acknowledged_at = now
    elif new_status == TicketStatus.RESOLVED:
        ticket.resolved_at = now
    elif new_status == TicketStatus.CLOSED:
        ticket.closed_at = now

    event_type = {
        TicketStatus.ACKNOWLEDGED: "acknowledged",
        TicketStatus.RESOLVED: "resolved",
        TicketStatus.CLOSED: "closed",
        TicketStatus.CANCELLED: "cancelled",
    }.get(new_status, "status_changed")
    _event(
        db,
        ticket,
        actor_id=actor_id,
        event_type=event_type,
        from_status=current,
        to_status=new_status.value,
        note=note,
    )


def update_ticket(
    db: Session,
    request,
    principal: Principal,
    ticket: Ticket,
    payload: TicketUpdate,
) -> TicketRead:
    ensure_ticket_operator(principal, ticket)
    if not is_admin(principal):
        forbidden = any(
            value is not None
            for value in (
                payload.priority,
                payload.assigned_to,
                payload.due_at,
                payload.description,
            )
        )
        if forbidden:
            raise AppError(403, "FORBIDDEN", "Field users cannot change these ticket fields")
        if payload.status is not None and payload.status in {
            TicketStatus.CLOSED,
            TicketStatus.CANCELLED,
        }:
            raise AppError(403, "FORBIDDEN", "Only administrators can close or cancel tickets")

    if payload.priority is not None:
        ticket.priority = payload.priority.value
    if payload.assigned_to is not None:
        assignee = db.get(User, payload.assigned_to)
        if assignee is None or not assignee.is_active:
            raise AppError(422, "VALIDATION_ERROR", "Assignee must be an active user")
        ticket.assigned_to = assignee.id
        _event(
            db,
            ticket,
            actor_id=principal.user.id,
            event_type="assigned",
            event_metadata={"assigned_to": assignee.id},
        )
        _notify_ticket_event(db, ticket, assignee.id, f"Ticket {ticket.ticket_number} assigned")
    if payload.due_at is not None:
        ticket.due_at = payload.due_at
    if payload.description is not None:
        ticket.description = payload.description
    if payload.resolution_notes is not None:
        ticket.resolution_notes = payload.resolution_notes
    if payload.status is not None:
        _apply_status_change(
            db,
            ticket,
            actor_id=principal.user.id,
            new_status=payload.status,
            note=payload.resolution_notes,
        )

    write_audit(
        db,
        request,
        action="tickets.update",
        entity_type="ticket",
        entity_id=ticket.id,
        actor_user_id=principal.user.id,
        details={"ticket_number": ticket.ticket_number, "status": ticket.status},
    )
    db.commit()
    return ticket_to_read(db, ticket)


def acknowledge_ticket(
    db: Session,
    request,
    principal: Principal,
    ticket: Ticket,
) -> TicketRead:
    ensure_ticket_operator(principal, ticket)
    if ticket.status != TicketStatus.OPEN.value:
        raise _state_conflict("Only open tickets can be acknowledged")
    _apply_status_change(
        db,
        ticket,
        actor_id=principal.user.id,
        new_status=TicketStatus.ACKNOWLEDGED,
        note=None,
    )
    write_audit(
        db,
        request,
        action="tickets.acknowledge",
        entity_type="ticket",
        entity_id=ticket.id,
        actor_user_id=principal.user.id,
        details={"ticket_number": ticket.ticket_number},
    )
    db.commit()
    return ticket_to_read(db, ticket)


def assign_ticket(
    db: Session,
    request,
    principal: Principal,
    ticket: Ticket,
    payload: TicketAssignRequest,
) -> TicketRead:
    if not is_admin(principal):
        raise AppError(403, "ROLE_REQUIRED", "Only administrators can assign tickets")
    assignee = db.get(User, payload.assigned_to)
    if assignee is None or not assignee.is_active:
        raise AppError(422, "VALIDATION_ERROR", "Assignee must be an active user")
    ticket.assigned_to = assignee.id
    _event(
        db,
        ticket,
        actor_id=principal.user.id,
        event_type="assigned",
        event_metadata={"assigned_to": assignee.id},
    )
    _notify_ticket_event(db, ticket, assignee.id, f"Ticket {ticket.ticket_number} assigned")
    write_audit(
        db,
        request,
        action="tickets.assign",
        entity_type="ticket",
        entity_id=ticket.id,
        actor_user_id=principal.user.id,
        details={"ticket_number": ticket.ticket_number, "assigned_to": assignee.id},
    )
    db.commit()
    return ticket_to_read(db, ticket)


def resolve_ticket(
    db: Session,
    request,
    principal: Principal,
    ticket: Ticket,
    payload: TicketResolveRequest,
) -> TicketRead:
    ensure_ticket_operator(principal, ticket)
    if ticket.status not in OPEN_STATUSES:
        raise _state_conflict("Only open, acknowledged, or in-progress tickets can be resolved")
    if payload.resolution_notes is not None:
        ticket.resolution_notes = payload.resolution_notes
    _apply_status_change(
        db,
        ticket,
        actor_id=principal.user.id,
        new_status=TicketStatus.RESOLVED,
        note=payload.resolution_notes,
    )
    log = db.get(HealthLog, ticket.health_log_id)
    if log is not None:
        _notify_ticket_event(
            db,
            ticket,
            log.reported_by,
            f"Ticket {ticket.ticket_number} resolved",
        )
    write_audit(
        db,
        request,
        action="tickets.resolve",
        entity_type="ticket",
        entity_id=ticket.id,
        actor_user_id=principal.user.id,
        details={"ticket_number": ticket.ticket_number},
    )
    db.commit()
    return ticket_to_read(db, ticket)


def close_ticket(db: Session, request, principal: Principal, ticket: Ticket) -> TicketRead:
    if not is_admin(principal):
        raise AppError(403, "ROLE_REQUIRED", "Only administrators can close tickets")
    if ticket.status != TicketStatus.RESOLVED.value:
        raise _state_conflict("Only resolved tickets can be closed")
    _apply_status_change(
        db,
        ticket,
        actor_id=principal.user.id,
        new_status=TicketStatus.CLOSED,
        note=None,
    )
    write_audit(
        db,
        request,
        action="tickets.close",
        entity_type="ticket",
        entity_id=ticket.id,
        actor_user_id=principal.user.id,
        details={"ticket_number": ticket.ticket_number},
    )
    db.commit()
    return ticket_to_read(db, ticket)


def comment_ticket(
    db: Session,
    request,
    principal: Principal,
    ticket: Ticket,
    payload: TicketCommentRequest,
) -> TicketEventRead:
    ensure_ticket_operator(principal, ticket)
    event = _event(
        db,
        ticket,
        actor_id=principal.user.id,
        event_type="comment",
        note=payload.note,
    )
    write_audit(
        db,
        request,
        action="tickets.comment",
        entity_type="ticket",
        entity_id=ticket.id,
        actor_user_id=principal.user.id,
        details={"ticket_number": ticket.ticket_number},
    )
    db.commit()
    db.refresh(event)
    return TicketEventRead(
        id=event.id,
        ticket_id=event.ticket_id,
        actor_id=event.actor_id,
        event_type=event.event_type,
        from_status=event.from_status,
        to_status=event.to_status,
        note=event.note,
        event_metadata=event.event_metadata,
        created_at=event.created_at,
    )


def page_count(total: int, page_size: int) -> int:
    return math.ceil(total / page_size) if total else 0
