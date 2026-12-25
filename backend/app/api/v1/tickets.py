from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import CurrentPrincipal, DbSession
from app.models.enums import TicketPriority, TicketStatus
from app.schemas.tickets import (
    TicketAssignRequest,
    TicketCommentRequest,
    TicketEventRead,
    TicketListResponse,
    TicketRead,
    TicketResolveRequest,
    TicketTimelineResponse,
    TicketUpdate,
)
from app.services.tickets import (
    acknowledge_ticket,
    assign_ticket,
    close_ticket,
    comment_ticket,
    get_ticket_or_404,
    list_tickets,
    page_count,
    resolve_ticket,
    ticket_timeline,
    ticket_to_read,
    update_ticket,
)

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("", response_model=TicketListResponse, summary="List and filter tickets")
def get_tickets(
    db: DbSession,
    _: CurrentPrincipal,
    status: Annotated[TicketStatus | None, Query()] = None,
    priority: Annotated[TicketPriority | None, Query()] = None,
    assigned_to: Annotated[int | None, Query(gt=0)] = None,
    asset_id: Annotated[int | None, Query(gt=0)] = None,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    sort: Annotated[str | None, Query(max_length=40)] = None,
) -> TicketListResponse:
    items, total = list_tickets(
        db,
        status=status,
        priority=priority,
        assigned_to=assigned_to,
        asset_id=asset_id,
        campus_id=campus_id,
        from_=from_,
        to=to,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return TicketListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=page_count(total, page_size),
    )


@router.get("/{ticket_id}", response_model=TicketRead, summary="Ticket detail")
def get_ticket(
    ticket_id: int,
    db: DbSession,
    _: CurrentPrincipal,
) -> TicketRead:
    return ticket_to_read(db, get_ticket_or_404(db, ticket_id))


@router.patch("/{ticket_id}", response_model=TicketRead, summary="Update a ticket")
def edit_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    request: Request,
    db: DbSession,
    principal: CurrentPrincipal,
) -> TicketRead:
    return update_ticket(
        db,
        request,
        principal,
        get_ticket_or_404(db, ticket_id),
        payload,
    )


@router.post(
    "/{ticket_id}/acknowledge",
    response_model=TicketRead,
    summary="Acknowledge a ticket",
)
def acknowledge(
    ticket_id: int,
    request: Request,
    db: DbSession,
    principal: CurrentPrincipal,
) -> TicketRead:
    return acknowledge_ticket(
        db,
        request,
        principal,
        get_ticket_or_404(db, ticket_id),
    )


@router.post("/{ticket_id}/assign", response_model=TicketRead, summary="Assign a ticket")
def assign(
    ticket_id: int,
    payload: TicketAssignRequest,
    request: Request,
    db: DbSession,
    principal: CurrentPrincipal,
) -> TicketRead:
    return assign_ticket(
        db,
        request,
        principal,
        get_ticket_or_404(db, ticket_id),
        payload,
    )


@router.post("/{ticket_id}/resolve", response_model=TicketRead, summary="Resolve a ticket")
def resolve(
    ticket_id: int,
    payload: TicketResolveRequest,
    request: Request,
    db: DbSession,
    principal: CurrentPrincipal,
) -> TicketRead:
    return resolve_ticket(
        db,
        request,
        principal,
        get_ticket_or_404(db, ticket_id),
        payload,
    )


@router.post("/{ticket_id}/close", response_model=TicketRead, summary="Close a resolved ticket")
def close(
    ticket_id: int,
    request: Request,
    db: DbSession,
    principal: CurrentPrincipal,
) -> TicketRead:
    return close_ticket(
        db,
        request,
        principal,
        get_ticket_or_404(db, ticket_id),
    )


@router.post(
    "/{ticket_id}/comments",
    response_model=TicketEventRead,
    status_code=201,
    summary="Add a timeline comment",
)
def comment(
    ticket_id: int,
    payload: TicketCommentRequest,
    request: Request,
    db: DbSession,
    principal: CurrentPrincipal,
) -> TicketEventRead:
    return comment_ticket(
        db,
        request,
        principal,
        get_ticket_or_404(db, ticket_id),
        payload,
    )


@router.get(
    "/{ticket_id}/timeline",
    response_model=TicketTimelineResponse,
    summary="Ordered ticket timeline",
)
def timeline(
    ticket_id: int,
    db: DbSession,
    _: CurrentPrincipal,
) -> TicketTimelineResponse:
    return TicketTimelineResponse(items=ticket_timeline(db, ticket_id))
