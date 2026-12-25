from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import DuplicateKind, DuplicateStatus


class DuplicatePhotoSummary(BaseModel):
    id: int
    health_log_id: int
    asset_id: int
    asset_code: str
    asset_name: str
    is_primary: bool
    created_at: datetime
    preview_url: str | None = None


class DuplicateAssetSummary(BaseModel):
    id: int
    asset_code: str
    name: str
    campus_id: int
    asset_type_id: int


class DuplicateCandidateRead(BaseModel):
    id: int
    kind: DuplicateKind
    status: DuplicateStatus
    similarity: float
    details: dict[str, Any]
    created_at: datetime
    reviewed_by: int | None
    reviewed_at: datetime | None
    photo_a: DuplicatePhotoSummary | None = None
    photo_b: DuplicatePhotoSummary | None = None
    asset_a: DuplicateAssetSummary | None = None
    asset_b: DuplicateAssetSummary | None = None


class DuplicateListResponse(BaseModel):
    items: list[DuplicateCandidateRead]
    total: int
    page: int
    page_size: int


class DuplicateScanRequest(BaseModel):
    campus_id: int | None = None
    include_photos: bool = True
    include_assets: bool = True


class DuplicateScanResponse(BaseModel):
    scanned_photos: int
    scanned_assets: int
    new_photo_candidates: int
    new_asset_candidates: int


class DuplicateReviewRequest(BaseModel):
    status: Literal["confirmed", "dismissed"]
    note: str | None = Field(default=None, max_length=500)
