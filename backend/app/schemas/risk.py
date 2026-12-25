from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


def risk_band(risk: float) -> str:
    if risk >= 0.66:
        return "high"
    if risk >= 0.33:
        return "medium"
    return "low"


class RiskScoreRead(BaseModel):
    asset_id: int
    asset_code: str
    asset_name: str
    campus_id: int
    asset_type_id: int
    risk: float
    risk_band: Literal["low", "medium", "high"]
    scored_at: datetime
    model_version: str
    top_factors: dict[str, Any]
    features: dict[str, Any]


class RiskRankingResponse(BaseModel):
    items: list[RiskScoreRead]
    total: int
    scored_at: datetime | None
    model_version: str | None


class RiskModelResponse(BaseModel):
    risk_model: dict[str, Any]
    photo_classifier: dict[str, Any]
    feature_names: list[str]
    fallback_version: str


class RiskRunRequest(BaseModel):
    campus_id: int | None = None
    scored_at: datetime | None = None


class RiskRunResponse(BaseModel):
    scored_at: datetime
    model_version: str
    source: Literal["rules", "lightgbm"]
    scored_assets: int
    campus_id: int | None


class RiskFeatureInspection(BaseModel):
    asset_id: int
    features: dict[str, float] = Field(default_factory=dict)
    missing_weather_data: bool = False
