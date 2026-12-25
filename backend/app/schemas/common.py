from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class GeoPoint(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class UserRef(BaseModel):
    id: int
    username: str


class PageInfo(BaseModel):
    page: int
    page_size: int
    total: int
    pages: int


class TimestampedRead(BaseModel):
    created_at: datetime
    updated_at: datetime | None = None


def geojson_point(latitude: float, longitude: float) -> dict[str, Any]:
    return {
        "type": "Point",
        "coordinates": [longitude, latitude],
    }
