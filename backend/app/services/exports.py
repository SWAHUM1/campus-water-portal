import csv
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from io import StringIO
from typing import Any, Literal

from geoalchemy2.shape import to_shape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.assets import Asset
from app.models.health import HealthLog
from app.models.reference import Campus
from app.models.risk import RiskScore
from app.models.tickets import Ticket

ExportDataset = Literal["assets", "health_logs", "tickets", "risk_scores", "corrections"]
EXPORT_DATASETS = ("assets", "health_logs", "tickets", "risk_scores", "corrections")


@dataclass(frozen=True)
class ExportResult:
    filename: str
    media_type: str
    content: bytes
    row_count: int
    truncated: bool


def _json_default(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _cell(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, default=_json_default, sort_keys=True)
    return value


def _rows_for(
    db: Session,
    dataset: ExportDataset,
    *,
    from_: datetime | None,
    to: datetime | None,
    campus_id: int | None,
    max_rows: int,
) -> tuple[list[str], list[list[Any]], bool]:
    if dataset == "assets":
        conditions = []
        if campus_id is not None:
            conditions.append(Asset.campus_id == campus_id)
        if from_ is not None:
            conditions.append(Asset.created_at >= from_)
        if to is not None:
            conditions.append(Asset.created_at <= to)
        rows = db.scalars(
            select(Asset).where(*conditions).order_by(Asset.id).limit(max_rows + 1)
        ).all()
        campus_names = {campus.id: campus.name for campus in db.scalars(select(Campus)).all()}
        headers = [
            "id",
            "asset_code",
            "name",
            "asset_type_id",
            "campus_id",
            "campus_name",
            "latitude",
            "longitude",
            "is_active",
            "created_at",
        ]
        values = [
            [
                row.id,
                row.asset_code,
                row.name,
                row.asset_type_id,
                row.campus_id,
                campus_names.get(row.campus_id),
                to_shape(row.location).y,
                to_shape(row.location).x,
                row.is_active,
                row.created_at,
            ]
            for row in rows
        ]
        return headers, values[:max_rows], len(rows) > max_rows

    if dataset in {"health_logs", "corrections"}:
        conditions = []
        if dataset == "corrections":
            conditions.append(HealthLog.label_corrected.is_(True))
        if from_ is not None:
            conditions.append(HealthLog.observed_at >= from_)
        if to is not None:
            conditions.append(HealthLog.observed_at <= to)
        if campus_id is not None:
            conditions.append(Asset.campus_id == campus_id)
        rows = db.scalars(
            select(HealthLog)
            .join(Asset, Asset.id == HealthLog.asset_id)
            .where(*conditions)
            .order_by(HealthLog.observed_at, HealthLog.id)
            .limit(max_rows + 1)
        ).all()
        headers = [
            "id",
            "asset_id",
            "status",
            "review_status",
            "observed_at",
            "reported_by",
            "confirmed_by",
            "confirmed_at",
            "ai_label",
            "ai_conf",
            "model_version",
            "label_corrected",
            "notes",
        ]
        values = [
            [
                row.id,
                row.asset_id,
                row.status,
                row.review_status,
                row.observed_at,
                row.reported_by,
                row.confirmed_by,
                row.confirmed_at,
                row.ai_label,
                row.ai_conf,
                row.model_version,
                row.label_corrected,
                row.notes,
            ]
            for row in rows
        ]
        return headers, values[:max_rows], len(rows) > max_rows

    if dataset == "tickets":
        conditions = []
        if from_ is not None:
            conditions.append(Ticket.created_at >= from_)
        if to is not None:
            conditions.append(Ticket.created_at <= to)
        if campus_id is not None:
            conditions.append(Asset.campus_id == campus_id)
        rows = db.scalars(
            select(Ticket)
            .join(Asset, Asset.id == Ticket.asset_id)
            .where(*conditions)
            .order_by(Ticket.created_at, Ticket.id)
            .limit(max_rows + 1)
        ).all()
        headers = [
            "id",
            "ticket_number",
            "asset_id",
            "title",
            "status",
            "priority",
            "created_by",
            "assigned_to",
            "created_at",
            "acknowledged_at",
            "resolved_at",
            "closed_at",
            "due_at",
        ]
        values = [
            [
                row.id,
                row.ticket_number,
                row.asset_id,
                row.title,
                row.status,
                row.priority,
                row.created_by,
                row.assigned_to,
                row.created_at,
                row.acknowledged_at,
                row.resolved_at,
                row.closed_at,
                row.due_at,
            ]
            for row in rows
        ]
        return headers, values[:max_rows], len(rows) > max_rows

    if dataset == "risk_scores":
        conditions = []
        if from_ is not None:
            conditions.append(RiskScore.scored_at >= from_)
        if to is not None:
            conditions.append(RiskScore.scored_at <= to)
        if campus_id is not None:
            conditions.append(Asset.campus_id == campus_id)
        rows = db.scalars(
            select(RiskScore)
            .join(Asset, Asset.id == RiskScore.asset_id)
            .where(*conditions)
            .order_by(RiskScore.scored_at, RiskScore.asset_id)
            .limit(max_rows + 1)
        ).all()
        headers = [
            "asset_id",
            "scored_at",
            "risk",
            "model_version",
            "top_factors",
            "features",
        ]
        values = [
            [
                row.asset_id,
                row.scored_at,
                row.risk,
                row.model_version,
                row.top_factors,
                row.features,
            ]
            for row in rows
        ]
        return headers, values[:max_rows], len(rows) > max_rows

    raise AppError(422, "VALIDATION_ERROR", "Unsupported export dataset")


def build_export(
    db: Session,
    *,
    dataset: ExportDataset,
    from_: datetime | None,
    to: datetime | None,
    campus_id: int | None,
    fmt: Literal["csv", "json"],
    max_rows: int,
) -> ExportResult:
    if from_ is not None and to is not None and from_ > to:
        raise AppError(422, "VALIDATION_ERROR", "from must be before or equal to to")
    if campus_id is not None and db.get(Campus, campus_id) is None:
        raise AppError(404, "NOT_FOUND", "Campus not found")

    headers, rows, truncated = _rows_for(
        db,
        dataset,
        from_=from_,
        to=to,
        campus_id=campus_id,
        max_rows=max_rows,
    )
    stamp = (to or datetime.now()).strftime("%Y%m%d")
    if fmt == "json":
        payload = [dict(zip(headers, row, strict=True)) for row in rows]
        content = json.dumps(
            {"dataset": dataset, "rows": payload},
            default=_json_default,
            indent=2,
        ).encode()
        media_type = "application/json"
        filename = f"{dataset}-{stamp}.json"
    else:
        buffer = StringIO()
        writer = csv.writer(buffer)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([_cell(value) for value in row])
        content = buffer.getvalue().encode()
        media_type = "text/csv; charset=utf-8"
        filename = f"{dataset}-{stamp}.csv"
    return ExportResult(
        filename=filename,
        media_type=media_type,
        content=content,
        row_count=len(rows),
        truncated=truncated,
    )


def default_export_window(days: int = 365) -> tuple[datetime, datetime]:
    now = datetime.now()
    return now - timedelta(days=days), now


def corrections_rows(db: Session, *, since: datetime, max_rows: int) -> list[list[Any]]:
    _, rows, _ = _rows_for(
        db,
        "corrections",
        from_=since,
        to=None,
        campus_id=None,
        max_rows=max_rows,
    )
    return rows


def corrections_headers() -> list[str]:
    return [
        "id",
        "asset_id",
        "status",
        "review_status",
        "observed_at",
        "reported_by",
        "confirmed_by",
        "confirmed_at",
        "ai_label",
        "ai_conf",
        "model_version",
        "label_corrected",
        "notes",
    ]


def write_corrections_csv(db: Session, *, output_path, since: datetime, max_rows: int) -> int:
    rows = corrections_rows(db, since=since, max_rows=max_rows)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(corrections_headers())
        for row in rows:
            writer.writerow([_cell(value) for value in row])
    return len(rows)
