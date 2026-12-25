from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import HealthStatus, ReviewStatus
from app.schemas.common import GeoPoint, UserRef
from app.schemas.tickets import TicketSummary


class AiSuggestionRead(BaseModel):
    status: Literal["ok", "unavailable"]
    label: HealthStatus | None
    confidence: float | None
    needs_review: bool
    model_version: str | None


class PhotoRead(BaseModel):
    id: int
    is_primary: bool
    content_type: str
    size_bytes: int
    width: int
    height: int
    sha256: str
    phash: str | None
    privacy_blurred: bool
    blur_method: str | None
    original_filename: str | None
    uploaded_by: int
    uploaded_by_username: str | None = None
    created_at: datetime
    url: str | None


class HealthLogRead(BaseModel):
    id: int
    asset_id: int
    asset_code: str | None = None
    asset_name: str | None = None
    reported_by: UserRef
    observed_at: datetime
    location: GeoPoint
    location_accuracy_m: float | None
    status: HealthStatus | None
    notes: str | None
    ai_label: HealthStatus | None
    ai_conf: float | None
    model_version: str | None
    label_corrected: bool
    review_status: ReviewStatus
    confirmed_by: int | None
    confirmed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    photos: list[PhotoRead]
    ai: AiSuggestionRead
    ticket: TicketSummary | None


class HealthLogListResponse(BaseModel):
    items: list[HealthLogRead]
    page: int
    page_size: int
    total: int
    pages: int


class HealthLogConfirmRequest(BaseModel):
    final_status: HealthStatus
    notes: str | None = Field(default=None, max_length=4000)
    confirm_anyway: bool = False


class HealthLogRejectRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=4000)


class PhotoListResponse(BaseModel):
    items: list[PhotoRead]
