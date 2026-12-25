from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class AnalyticsSummaryResponse(BaseModel):
    campus_id: int | None
    from_date: date
    to_date: date
    active_assets: int
    assets_logged: int
    confirmed_logs: int
    pending_logs: int
    problem_logs: int
    open_tickets: int
    resolved_tickets: int
    weather_status: str | None
    generated_at: datetime


class CoverageCampusRead(BaseModel):
    campus_id: int
    campus_code: str
    campus_name: str
    total_known_assets: int | None
    registered_assets: int
    logged_assets: int
    coverage: float | None
    configuration_required: bool


class CoverageResponse(BaseModel):
    items: list[CoverageCampusRead]
    registered_assets: int
    logged_assets: int
    total_known_assets: int | None
    coverage: float | None
    configuration_required: bool


class TrendPoint(BaseModel):
    period: date
    logs: int
    tickets: int


class TrendsResponse(BaseModel):
    campus_id: int | None
    from_date: date
    to_date: date
    granularity: Literal["day", "week"]
    items: list[TrendPoint]


class ClassDistributionItem(BaseModel):
    status: str
    count: int
    share: float


class ClassDistributionResponse(BaseModel):
    campus_id: int | None
    from_date: date
    to_date: date
    total: int
    items: list[ClassDistributionItem]


class ResponseTimesResponse(BaseModel):
    campus_id: int | None
    from_date: date
    to_date: date
    created_tickets: int
    acknowledged_tickets: int
    resolved_tickets: int
    mean_acknowledge_seconds: float | None
    median_acknowledge_seconds: float | None
    mean_resolve_seconds: float | None
    median_resolve_seconds: float | None


class LoggingSpeedResponse(BaseModel):
    campus_id: int | None
    from_date: date
    to_date: date
    confirmed_logs: int
    ai_suggested_logs: int
    ai_accepted_logs: int
    ai_acceptance_rate: float | None
    mean_observation_to_upload_seconds: float | None
    median_observation_to_upload_seconds: float | None
    available: bool
