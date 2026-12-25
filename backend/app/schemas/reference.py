from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import GeoPoint

CAMPUS_CODE_PATTERN = r"^[A-Z0-9_-]{1,30}$"
ASSET_TYPE_CODE_PATTERN = r"^[a-z0-9_]{2,40}$"


def _normalise_campus_code(value: str) -> str:
    value = value.strip().upper()
    if not value:
        raise ValueError("Campus code is required")
    return value


class CampusCreate(BaseModel):
    code: str = Field(min_length=1, max_length=30, pattern=CAMPUS_CODE_PATTERN)
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    boundary: dict[str, Any] | None = None
    center: GeoPoint | None = None
    default_zoom: int = Field(default=16, ge=1, le=22)
    is_active: bool = True
    total_known_assets: int | None = Field(default=None, gt=0)

    @field_validator("code")
    @classmethod
    def normalise_code(cls, value: str) -> str:
        return _normalise_campus_code(value)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        return value.strip()


class CampusUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=30, pattern=CAMPUS_CODE_PATTERN)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    boundary: dict[str, Any] | None = None
    center: GeoPoint | None = None
    default_zoom: int | None = Field(default=None, ge=1, le=22)
    is_active: bool | None = None
    total_known_assets: int | None = Field(default=None, gt=0)

    @field_validator("code")
    @classmethod
    def normalise_code(cls, value: str | None) -> str | None:
        return _normalise_campus_code(value) if value is not None else None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def at_least_one_change(self):
        if all(
            value is None
            for value in (
                self.code,
                self.name,
                self.description,
                self.boundary,
                self.center,
                self.default_zoom,
                self.is_active,
                self.total_known_assets,
            )
        ):
            raise ValueError("At least one field must be provided")
        return self


class CampusRead(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    boundary: dict[str, Any] | None
    center: GeoPoint | None
    default_zoom: int
    is_active: bool
    total_known_assets: int | None
    created_at: datetime
    updated_at: datetime


class CampusListResponse(BaseModel):
    items: list[CampusRead]
    page: int
    page_size: int
    total: int
    pages: int


class AssetTypeCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=ASSET_TYPE_CODE_PATTERN)
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool = True

    @field_validator("code")
    @classmethod
    def normalise_code(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        return value.strip()


class AssetTypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def at_least_one_change(self):
        if self.name is None and self.description is None and self.is_active is None:
            raise ValueError("At least one field must be provided")
        return self


class AssetTypeRead(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    is_active: bool


class AssetTypeListResponse(BaseModel):
    items: list[AssetTypeRead]
    page: int
    page_size: int
    total: int
    pages: int
