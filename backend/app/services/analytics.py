from datetime import UTC, date, datetime, time, timedelta
from statistics import mean, median
from typing import Literal

from sqlalchemy import Date, func, select
from sqlalchemy.orm import Session

from app.models.assets import Asset
from app.models.enums import HealthStatus, ReviewStatus, TicketStatus
from app.models.health import HealthLog
from app.models.reference import Campus
from app.models.tickets import Ticket
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    ClassDistributionItem,
    ClassDistributionResponse,
    CoverageCampusRead,
    CoverageResponse,
    LoggingSpeedResponse,
    ResponseTimesResponse,
    TrendPoint,
    TrendsResponse,
)
from app.services.weather import weather_snapshot

OPEN_TICKET_STATUSES = (
    TicketStatus.OPEN.value,
    TicketStatus.ACKNOWLEDGED.value,
    TicketStatus.IN_PROGRESS.value,
)
PROBLEM_STATUSES = (HealthStatus.BLOCKED.value, HealthStatus.OVERFLOW.value)


def _range(days: int) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    return today - timedelta(days=days - 1), today


def _bounds(from_date: date, to_date: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(from_date, time.min, tzinfo=UTC),
        datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=UTC),
    )


def _log_conditions(campus_id: int | None, start: datetime, end: datetime):
    conditions = [
        HealthLog.review_status == ReviewStatus.CONFIRMED.value,
        HealthLog.observed_at >= start,
        HealthLog.observed_at < end,
    ]
    if campus_id is not None:
        conditions.append(Asset.campus_id == campus_id)
    return conditions


def summary(db: Session, *, campus_id: int | None, days: int) -> AnalyticsSummaryResponse:
    from_date, to_date = _range(days)
    start, end = _bounds(from_date, to_date)
    asset_conditions = [Asset.is_active.is_(True)]
    if campus_id is not None:
        asset_conditions.append(Asset.campus_id == campus_id)
    active_assets = db.scalar(select(func.count()).select_from(Asset).where(*asset_conditions)) or 0

    log_conditions = _log_conditions(campus_id, start, end)
    joined = select(func.count()).select_from(HealthLog).join(Asset, Asset.id == HealthLog.asset_id)
    confirmed_logs = db.scalar(joined.where(*log_conditions)) or 0
    problem_logs = (
        db.scalar(joined.where(*log_conditions, HealthLog.status.in_(PROBLEM_STATUSES))) or 0
    )
    assets_logged = (
        db.scalar(
            select(func.count(func.distinct(HealthLog.asset_id)))
            .select_from(HealthLog)
            .join(Asset, Asset.id == HealthLog.asset_id)
            .where(*log_conditions)
        )
        or 0
    )
    pending_conditions = [HealthLog.review_status == ReviewStatus.PENDING.value]
    if campus_id is not None:
        pending_conditions.append(Asset.campus_id == campus_id)
    pending_logs = (
        db.scalar(
            select(func.count())
            .select_from(HealthLog)
            .join(Asset, Asset.id == HealthLog.asset_id)
            .where(*pending_conditions)
        )
        or 0
    )

    ticket_conditions = [Ticket.created_at >= start, Ticket.created_at < end]
    if campus_id is not None:
        ticket_conditions.append(Asset.campus_id == campus_id)
    ticket_join = select(func.count()).select_from(Ticket).join(Asset, Asset.id == Ticket.asset_id)
    open_tickets = db.scalar(ticket_join.where(Ticket.status.in_(OPEN_TICKET_STATUSES))) or 0
    resolved_tickets = (
        db.scalar(
            ticket_join.where(
                *ticket_conditions,
                Ticket.status.in_((TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value)),
            )
        )
        or 0
    )
    weather_status = weather_snapshot(db, campus_id).status if campus_id is not None else None
    return AnalyticsSummaryResponse(
        campus_id=campus_id,
        from_date=from_date,
        to_date=to_date,
        active_assets=active_assets,
        assets_logged=assets_logged,
        confirmed_logs=confirmed_logs,
        pending_logs=pending_logs,
        problem_logs=problem_logs,
        open_tickets=open_tickets,
        resolved_tickets=resolved_tickets,
        weather_status=weather_status,
        generated_at=datetime.now(UTC),
    )


def coverage(db: Session, *, campus_id: int | None) -> CoverageResponse:
    campus_conditions = [Campus.is_active.is_(True)]
    if campus_id is not None:
        campus_conditions.append(Campus.id == campus_id)
    campuses = db.scalars(select(Campus).where(*campus_conditions).order_by(Campus.name)).all()
    items: list[CoverageCampusRead] = []
    for campus in campuses:
        registered = (
            db.scalar(
                select(func.count())
                .select_from(Asset)
                .where(Asset.campus_id == campus.id, Asset.is_active.is_(True))
            )
            or 0
        )
        logged = (
            db.scalar(
                select(func.count(func.distinct(HealthLog.asset_id)))
                .select_from(HealthLog)
                .join(Asset, Asset.id == HealthLog.asset_id)
                .where(
                    Asset.campus_id == campus.id,
                    HealthLog.review_status == ReviewStatus.CONFIRMED.value,
                )
            )
            or 0
        )
        ratio = None
        if campus.total_known_assets is not None and campus.total_known_assets > 0:
            ratio = round(min(1.0, logged / campus.total_known_assets), 4)
        items.append(
            CoverageCampusRead(
                campus_id=campus.id,
                campus_code=campus.code,
                campus_name=campus.name,
                total_known_assets=campus.total_known_assets,
                registered_assets=registered,
                logged_assets=logged,
                coverage=ratio,
                configuration_required=campus.total_known_assets is None,
            )
        )
    configured = [item for item in items if item.total_known_assets is not None]
    total_known = sum(item.total_known_assets or 0 for item in configured) if configured else None
    logged_assets = sum(item.logged_assets for item in items)
    registered_assets = sum(item.registered_assets for item in items)
    configuration_required = any(item.configuration_required for item in items)
    overall = None
    if total_known and not configuration_required:
        overall = round(min(1.0, logged_assets / total_known), 4)
    return CoverageResponse(
        items=items,
        registered_assets=registered_assets,
        logged_assets=logged_assets,
        total_known_assets=total_known,
        coverage=overall,
        configuration_required=configuration_required,
    )


def trends(
    db: Session,
    *,
    campus_id: int | None,
    days: int,
    granularity: Literal["day", "week"],
) -> TrendsResponse:
    from_date, to_date = _range(days)
    start, end = _bounds(from_date, to_date)
    period = func.date_trunc(granularity, HealthLog.observed_at).cast(Date)
    log_conditions = _log_conditions(campus_id, start, end)
    log_rows = db.execute(
        select(period.label("period"), func.count().label("count"))
        .select_from(HealthLog)
        .join(Asset, Asset.id == HealthLog.asset_id)
        .where(*log_conditions)
        .group_by(period)
        .order_by(period)
    ).all()
    ticket_period = func.date_trunc(granularity, Ticket.created_at).cast(Date)
    ticket_conditions = [Ticket.created_at >= start, Ticket.created_at < end]
    if campus_id is not None:
        ticket_conditions.append(Asset.campus_id == campus_id)
    ticket_rows = db.execute(
        select(ticket_period.label("period"), func.count().label("count"))
        .select_from(Ticket)
        .join(Asset, Asset.id == Ticket.asset_id)
        .where(*ticket_conditions)
        .group_by(ticket_period)
        .order_by(ticket_period)
    ).all()
    logs = {row.period: row.count for row in log_rows}
    tickets = {row.period: row.count for row in ticket_rows}
    periods: list[date] = []
    cursor = from_date
    while cursor <= to_date:
        if granularity == "week":
            cursor = cursor - timedelta(days=cursor.weekday())
        periods.append(cursor)
        cursor = cursor + timedelta(days=7 if granularity == "week" else 1)
    periods = sorted(set(periods))
    return TrendsResponse(
        campus_id=campus_id,
        from_date=from_date,
        to_date=to_date,
        granularity=granularity,
        items=[
            TrendPoint(period=item, logs=logs.get(item, 0), tickets=tickets.get(item, 0))
            for item in periods
        ],
    )


def class_distribution(
    db: Session, *, campus_id: int | None, days: int
) -> ClassDistributionResponse:
    from_date, to_date = _range(days)
    start, end = _bounds(from_date, to_date)
    conditions = _log_conditions(campus_id, start, end)
    rows = db.execute(
        select(HealthLog.status, func.count().label("count"))
        .select_from(HealthLog)
        .join(Asset, Asset.id == HealthLog.asset_id)
        .where(*conditions)
        .group_by(HealthLog.status)
    ).all()
    counts = {row.status: int(row.count) for row in rows if row.status is not None}
    total = sum(counts.values())
    items = [
        ClassDistributionItem(
            status=status.value,
            count=counts.get(status.value, 0),
            share=round(counts.get(status.value, 0) / total, 4) if total else 0.0,
        )
        for status in HealthStatus
    ]
    return ClassDistributionResponse(
        campus_id=campus_id,
        from_date=from_date,
        to_date=to_date,
        total=total,
        items=items,
    )


def _seconds(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    return round(mean(values), 1), round(median(values), 1)


def response_times(db: Session, *, campus_id: int | None, days: int) -> ResponseTimesResponse:
    from_date, to_date = _range(days)
    start, end = _bounds(from_date, to_date)
    conditions = [Ticket.created_at >= start, Ticket.created_at < end]
    if campus_id is not None:
        conditions.append(Asset.campus_id == campus_id)
    tickets = db.scalars(
        select(Ticket)
        .join(Asset, Asset.id == Ticket.asset_id)
        .where(*conditions)
        .order_by(Ticket.created_at)
    ).all()
    acknowledged = [
        (ticket.acknowledged_at - ticket.created_at).total_seconds()
        for ticket in tickets
        if ticket.acknowledged_at is not None
    ]
    resolved = [
        (ticket.resolved_at - ticket.created_at).total_seconds()
        for ticket in tickets
        if ticket.resolved_at is not None
    ]
    ack_mean, ack_median = _seconds(acknowledged)
    resolve_mean, resolve_median = _seconds(resolved)
    return ResponseTimesResponse(
        campus_id=campus_id,
        from_date=from_date,
        to_date=to_date,
        created_tickets=len(tickets),
        acknowledged_tickets=len(acknowledged),
        resolved_tickets=len(resolved),
        mean_acknowledge_seconds=ack_mean,
        median_acknowledge_seconds=ack_median,
        mean_resolve_seconds=resolve_mean,
        median_resolve_seconds=resolve_median,
    )


def logging_speed(db: Session, *, campus_id: int | None, days: int) -> LoggingSpeedResponse:
    from_date, to_date = _range(days)
    start, end = _bounds(from_date, to_date)
    conditions = _log_conditions(campus_id, start, end)
    logs = db.scalars(
        select(HealthLog)
        .join(Asset, Asset.id == HealthLog.asset_id)
        .where(*conditions)
        .order_by(HealthLog.observed_at)
    ).all()
    latencies = [
        (log.created_at - log.observed_at).total_seconds()
        for log in logs
        if log.created_at is not None and log.observed_at is not None
    ]
    latencies = [value for value in latencies if value >= 0]
    suggested = [log for log in logs if log.ai_label is not None]
    accepted = [log for log in suggested if log.status == log.ai_label]
    latency_mean, latency_median = _seconds(latencies)
    rate = round(len(accepted) / len(suggested), 4) if suggested else None
    return LoggingSpeedResponse(
        campus_id=campus_id,
        from_date=from_date,
        to_date=to_date,
        confirmed_logs=len(logs),
        ai_suggested_logs=len(suggested),
        ai_accepted_logs=len(accepted),
        ai_acceptance_rate=rate,
        mean_observation_to_upload_seconds=latency_mean,
        median_observation_to_upload_seconds=latency_median,
        available=bool(logs),
    )
