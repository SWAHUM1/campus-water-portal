from datetime import datetime

from pydantic import BaseModel


class HotspotAsset(BaseModel):
    asset_id: int
    asset_code: str
    asset_name: str


class HotspotRead(BaseModel):
    cluster_id: str
    centroid_latitude: float
    centroid_longitude: float
    radius_m: float
    event_count: int
    asset_count: int
    blocked_count: int
    overflow_count: int
    latest_observed_at: datetime
    assets: list[HotspotAsset]


class HotspotResponse(BaseModel):
    items: list[HotspotRead]
    total: int
    days: int
    eps_m: float
    min_samples: int
    event_count: int


class HotspotAssetResponse(BaseModel):
    asset_id: int
    asset_code: str
    asset_name: str
