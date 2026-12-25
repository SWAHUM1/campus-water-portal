from datetime import date, datetime

from pydantic import BaseModel


class WeatherDayRead(BaseModel):
    weather_date: date
    rain_mm: float | None
    forecast_rain_48h: float | None
    source: str
    fetched_at: datetime


class WeatherCurrentResponse(BaseModel):
    campus_id: int
    status: str
    stale: bool
    latest_date: date | None
    fetched_at: datetime | None
    rain_mm: float | None
    forecast_rain_48h: float | None
    source: str | None
    days_since_update: int | None
    attribution: str


class WeatherHistoryResponse(BaseModel):
    campus_id: int
    days: int
    status: str
    items: list[WeatherDayRead]
    attribution: str


class WeatherRefreshItem(BaseModel):
    campus_id: int
    days_upserted: int
    latest_date: date
    forecast_rain_48h: float | None
    fetched_at: datetime
    source: str


class WeatherRefreshError(BaseModel):
    campus_id: int
    campus_code: str
    code: str
    message: str


class WeatherRefreshRequest(BaseModel):
    campus_id: int | None = None


class WeatherRefreshResponse(BaseModel):
    refreshed: list[WeatherRefreshItem]
    errors: list[WeatherRefreshError]
    attribution: str
