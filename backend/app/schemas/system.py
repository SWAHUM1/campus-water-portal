from typing import Any

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


class ReadinessResponse(BaseModel):
    status: str
    checks: dict[str, Any]
    version: str
    environment: str


class MetaResponse(BaseModel):
    name: str
    version: str
    api_version: str
    environment: str
    ai: dict[str, Any]
    storage: dict[str, Any]
    features: dict[str, Any]
