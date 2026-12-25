from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import TicketEventType, TicketPriority, TicketStatus


class TicketSummary(BaseModel):
    id: int
    ticket_number: str
    status: TicketStatus
    priority: TicketPriority
    created_at: datetime


class TicketRead(BaseModel):
    id: int
    ticket_number: str
    health_log_id: int
    asset_id: int
    asset_code: str | None = None
    asset_name: str | None = None
    title: str
    description: str | None
    status: TicketStatus
    priority: TicketPriority
    created_by: int
    assigned_to: int | None
    assigned_to_username: str | None = None
    created_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    due_at: datetime | None
    resolution_notes: str | None
    updated_at: datetime


class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    assigned_to: int | None = Field(default=None, gt=0)
    due_at: datetime | None = None
    description: str | None = Field(default=None, max_length=4000)
    resolution_notes: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def at_least_one_change(self):
        if all(
            value is None
            for value in (
                self.status,
                self.priority,
                self.assigned_to,
                self.due_at,
                self.description,
                self.resolution_notes,
            )
        ):
            raise ValueError("At least one field must be provided")
        return self


class TicketAssignRequest(BaseModel):
    assigned_to: int = Field(gt=0)


class TicketResolveRequest(BaseModel):
    resolution_notes: str | None = Field(default=None, max_length=4000)


class TicketCommentRequest(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


class TicketEventRead(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int
    ticket_id: int
    actor_id: int | None
    event_type: TicketEventType
    from_status: str | None
    to_status: str | None
    note: str | None
    event_metadata: dict[str, Any] | None = Field(
        default=None,
        serialization_alias="metadata",
        validation_alias="metadata",
    )
    created_at: datetime


class TicketListResponse(BaseModel):
    items: list[TicketRead]
    page: int
    page_size: int
    total: int
    pages: int


class TicketTimelineResponse(BaseModel):
    items: list[TicketEventRead]


class MaintenanceCreate(BaseModel):
    asset_id: int = Field(gt=0)
    ticket_id: int | None = Field(default=None, gt=0)
    activity_type: str = Field(min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=4000)
    performed_at: datetime | None = None


class MaintenanceUpdate(BaseModel):
    activity_type: str | None = Field(default=None, min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=4000)
    performed_at: datetime | None = None

    @model_validator(mode="after")
    def at_least_one_change(self):
        if self.activity_type is None and self.description is None and self.performed_at is None:
            raise ValueError("At least one field must be provided")
        return self


class MaintenanceRead(BaseModel):
    id: int
    asset_id: int
    asset_code: str | None = None
    ticket_id: int | None
    performed_by: int
    performed_by_username: str | None = None
    activity_type: str
    description: str | None
    performed_at: datetime
    created_at: datetime


class MaintenanceListResponse(BaseModel):
    items: list[MaintenanceRead]
    page: int
    page_size: int
    total: int
    pages: int
