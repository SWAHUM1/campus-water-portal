from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import HealthStatus
from app.schemas.common import GeoPoint

ASSET_CODE_PATTERN = r"^[A-Za-z0-9_-]{1,40}$"


def _normalise_asset_code(value: str) -> str:
    value = value.strip().upper()
    if not value:
        raise ValueError("Asset code is required")
    return value


class AssetCreate(BaseModel):
    asset_code: str = Field(min_length=1, max_length=40, pattern=ASSET_CODE_PATTERN)
    name: str = Field(min_length=1, max_length=160)
    asset_type_id: int = Field(gt=0)
    campus_id: int = Field(gt=0)
    description: str | None = Field(default=None, max_length=4000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    location_accuracy_m: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("asset_code")
    @classmethod
    def normalise_code(cls, value: str) -> str:
        return _normalise_asset_code(value)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        return value.strip()


class AssetUpdate(BaseModel):
    asset_code: str | None = Field(
        default=None, min_length=1, max_length=40, pattern=ASSET_CODE_PATTERN
    )
    name: str | None = Field(default=None, min_length=1, max_length=160)
    asset_type_id: int | None = Field(default=None, gt=0)
    campus_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=4000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_accuracy_m: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("asset_code")
    @classmethod
    def normalise_code(cls, value: str | None) -> str | None:
        return _normalise_asset_code(value) if value is not None else None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def validate_changes(self):
        if all(
            value is None
            for value in (
                self.asset_code,
                self.name,
                self.asset_type_id,
                self.campus_id,
                self.description,
                self.latitude,
                self.longitude,
                self.location_accuracy_m,
                self.notes,
            )
        ):
            raise ValueError("At least one field must be provided")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class AssetRead(BaseModel):
    id: int
    asset_code: str
    name: str
    asset_type_id: int
    asset_type_code: str
    asset_type_name: str
    campus_id: int
    campus_name: str
    description: str | None
    location: GeoPoint
    location_accuracy_m: float | None
    notes: str | None
    is_active: bool
    created_by: int
    created_by_username: str
    created_at: datetime
    updated_at: datetime
    latest_status: HealthStatus | None
    latest_status_at: datetime | None
    risk: float | None
    open_ticket_id: int | None


class AssetListResponse(BaseModel):
    items: list[AssetRead]
    page: int
    page_size: int
    total: int
    pages: int


class AssetGeoJSONResponse(BaseModel):
    type: str = "FeatureCollection"
    features: list[dict[str, Any]]


class RiskScoreRead(BaseModel):
    asset_id: int
    scored_at: datetime
    risk: float
    top_factors: dict[str, Any]
    model_version: str
    features: dict[str, Any] | None


class RiskScoreListResponse(BaseModel):
    items: list[RiskScoreRead]
