from typing import Any, Literal

from pydantic import BaseModel

from app.models.enums import HealthStatus


class AiClassifyResponse(BaseModel):
    service_status: Literal["ok"]
    label: HealthStatus
    confidence: float
    needs_review: bool
    model_version: str
    classes: list[HealthStatus]
    probabilities: dict[str, float]
    demo: bool


class AiModelStatusResponse(BaseModel):
    status: str
    photo_classifier: dict[str, Any]
    risk_model: dict[str, Any]
    classes: list[HealthStatus]
    confidence_threshold: float


class AiReloadResponse(BaseModel):
    photo_classifier: dict[str, Any]
    risk_model: dict[str, Any]
