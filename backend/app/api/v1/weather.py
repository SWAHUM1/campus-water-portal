from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import CurrentPrincipal, DbSession, Principal, require_roles
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.enums import RoleName
from app.models.reference import Campus
from app.schemas.weather import (
    WeatherCurrentResponse,
    WeatherDayRead,
    WeatherHistoryResponse,
    WeatherRefreshError,
    WeatherRefreshItem,
    WeatherRefreshRequest,
    WeatherRefreshResponse,
)
from app.services.audit import write_audit
from app.services.weather import (
    WEATHER_ATTRIBUTION,
    refresh_all_weather,
    refresh_campus_weather,
    weather_history,
    weather_snapshot,
)

router = APIRouter(prefix="/weather", tags=["weather"])
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


def _campus_or_404(db: DbSession, campus_id: int) -> Campus:
    campus = db.get(Campus, campus_id)
    if campus is None:
        raise AppError(404, "NOT_FOUND", "Campus not found")
    return campus


@router.get(
    "/current",
    response_model=WeatherCurrentResponse,
    summary="Latest cached weather for a campus",
)
def current_weather(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int, Query(gt=0)],
) -> WeatherCurrentResponse:
    _campus_or_404(db, campus_id)
    snapshot = weather_snapshot(db, campus_id, settings=get_settings())
    return WeatherCurrentResponse(
        campus_id=snapshot.campus_id,
        status=snapshot.status,
        stale=snapshot.stale,
        latest_date=snapshot.latest_date,
        fetched_at=snapshot.fetched_at,
        rain_mm=snapshot.rain_mm,
        forecast_rain_48h=snapshot.forecast_rain_48h,
        source=snapshot.source,
        days_since_update=snapshot.days_since_update,
        attribution=WEATHER_ATTRIBUTION,
    )


@router.get(
    "/history",
    response_model=WeatherHistoryResponse,
    summary="Cached observed rainfall history",
)
def history(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int, Query(gt=0)],
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> WeatherHistoryResponse:
    _campus_or_404(db, campus_id)
    snapshot = weather_snapshot(db, campus_id, settings=get_settings())
    rows = weather_history(db, campus_id, days=days)
    return WeatherHistoryResponse(
        campus_id=campus_id,
        days=days,
        status=snapshot.status,
        items=[
            WeatherDayRead(
                weather_date=row.weather_date,
                rain_mm=row.rain_mm,
                forecast_rain_48h=row.forecast_rain_48h,
                source=row.source,
                fetched_at=row.fetched_at,
            )
            for row in rows
        ],
        attribution=WEATHER_ATTRIBUTION,
    )


@router.post(
    "/refresh",
    response_model=WeatherRefreshResponse,
    summary="Fetch Open-Meteo weather now (admin)",
)
def refresh(
    payload: WeatherRefreshRequest,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> WeatherRefreshResponse:
    settings = get_settings()
    if payload.campus_id is not None:
        campus = _campus_or_404(db, payload.campus_id)
        refreshed = [refresh_campus_weather(db, campus, settings=settings)]
        errors: list[dict] = []
    else:
        refreshed, errors = refresh_all_weather(db, settings=settings)

    write_audit(
        db,
        request,
        action="weather.refresh",
        entity_type="weather_daily",
        actor_user_id=principal.user.id,
        details={
            "campus_id": payload.campus_id,
            "refreshed": len(refreshed),
            "errors": len(errors),
        },
    )
    db.commit()
    return WeatherRefreshResponse(
        refreshed=[
            WeatherRefreshItem(
                campus_id=item.campus_id,
                days_upserted=item.days_upserted,
                latest_date=item.latest_date,
                forecast_rain_48h=item.forecast_rain_48h,
                fetched_at=item.fetched_at,
                source=item.source,
            )
            for item in refreshed
        ],
        errors=[WeatherRefreshError(**error) for error in errors],
        attribution=WEATHER_ATTRIBUTION,
    )
