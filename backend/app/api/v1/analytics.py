from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import CurrentPrincipal, DbSession, Principal, require_roles
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit, export_limiter
from app.models.enums import RoleName
from app.models.reference import Campus
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    ClassDistributionResponse,
    CoverageResponse,
    LoggingSpeedResponse,
    ResponseTimesResponse,
    TrendsResponse,
)
from app.services import analytics as service
from app.services.audit import write_audit
from app.services.exports import ExportDataset, build_export

router = APIRouter(prefix="/analytics", tags=["analytics"])
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


def _validate_campus(db: DbSession, campus_id: int | None) -> None:
    if campus_id is not None and db.get(Campus, campus_id) is None:
        raise AppError(404, "NOT_FOUND", "Campus not found")


@router.get("/summary", response_model=AnalyticsSummaryResponse, summary="Analytics summary")
def summary(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> AnalyticsSummaryResponse:
    _validate_campus(db, campus_id)
    return service.summary(db, campus_id=campus_id, days=days)


@router.get("/coverage", response_model=CoverageResponse, summary="Asset logging coverage")
def coverage(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
) -> CoverageResponse:
    _validate_campus(db, campus_id)
    return service.coverage(db, campus_id=campus_id)


@router.get("/trends", response_model=TrendsResponse, summary="Logs and tickets over time")
def trends(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    granularity: Annotated[Literal["day", "week"], Query()] = "day",
) -> TrendsResponse:
    _validate_campus(db, campus_id)
    return service.trends(db, campus_id=campus_id, days=days, granularity=granularity)


@router.get(
    "/class-distribution",
    response_model=ClassDistributionResponse,
    summary="Confirmed label distribution",
)
def class_distribution(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> ClassDistributionResponse:
    _validate_campus(db, campus_id)
    return service.class_distribution(db, campus_id=campus_id, days=days)


@router.get(
    "/response-times",
    response_model=ResponseTimesResponse,
    summary="Ticket acknowledgement and resolution times",
)
def response_times(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> ResponseTimesResponse:
    _validate_campus(db, campus_id)
    return service.response_times(db, campus_id=campus_id, days=days)


@router.get(
    "/logging-speed",
    response_model=LoggingSpeedResponse,
    summary="Logging latency and AI acceptance rate",
)
def logging_speed(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> LoggingSpeedResponse:
    _validate_campus(db, campus_id)
    return service.logging_speed(db, campus_id=campus_id, days=days)


@router.get("/exports", summary="Bounded CSV or JSON export (admin)")
def export_data(
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
    dataset: Annotated[ExportDataset, Query()],
    fmt: Annotated[Literal["csv", "json"], Query(alias="format")] = "csv",
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query()] = None,
    campus_id: Annotated[int | None, Query(gt=0)] = None,
) -> Response:
    settings = get_settings()
    enforce_rate_limit(
        export_limiter,
        str(principal.user.id),
        "Too many export requests",
    )
    export_limiter.hit(str(principal.user.id))
    result = build_export(
        db,
        dataset=dataset,
        from_=from_,
        to=to,
        campus_id=campus_id,
        fmt=fmt,
        max_rows=settings.export_max_rows,
    )
    write_audit(
        db,
        request,
        action="analytics.export",
        entity_type="export",
        entity_id=dataset,
        actor_user_id=principal.user.id,
        details={
            "dataset": dataset,
            "format": fmt,
            "campus_id": campus_id,
            "row_count": result.row_count,
            "truncated": result.truncated,
        },
    )
    db.commit()
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{result.filename}"',
            "X-Export-Rows": str(result.row_count),
            "X-Export-Truncated": "true" if result.truncated else "false",
        },
    )
