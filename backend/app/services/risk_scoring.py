import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ml.contracts import (
    FEATURE_NAMES,
    NO_INSPECTION_SENTINEL_DAYS,
    asset_type_code,
    status_code,
)
from app.ml.risk import RiskPrediction, get_risk_model
from app.models.assets import Asset
from app.models.enums import HealthStatus, ReviewStatus
from app.models.health import HealthLog
from app.models.reference import AssetType
from app.models.risk import RiskScore, WeatherDaily
from app.services.audit import write_audit

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RiskRun:
    scored_at: datetime
    model_version: str
    source: str
    scored_assets: int
    campus_id: int | None


def _day_end(as_of: date) -> datetime:
    return datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=UTC)


def weather_days_available(db: Session, campus_id: int, as_of: date, days: int) -> int:
    count = db.scalar(
        select(func.count(func.distinct(WeatherDaily.weather_date))).where(
            WeatherDaily.campus_id == campus_id,
            WeatherDaily.weather_date > as_of - timedelta(days=days),
            WeatherDaily.weather_date <= as_of,
            WeatherDaily.rain_mm.is_not(None),
        )
    )
    return int(count or 0)


def _weather_total(db: Session, campus_id: int, as_of: date, days: int) -> float:
    total = db.scalar(
        select(func.coalesce(func.sum(WeatherDaily.rain_mm), 0.0)).where(
            WeatherDaily.campus_id == campus_id,
            WeatherDaily.weather_date > as_of - timedelta(days=days),
            WeatherDaily.weather_date <= as_of,
        )
    )
    return float(total or 0.0)


def build_asset_features(
    db: Session,
    asset: Asset,
    *,
    as_of: date,
    asset_type_codes: dict[int, str] | None = None,
) -> dict[str, float]:
    end = _day_end(as_of)
    latest = db.scalar(
        select(HealthLog)
        .where(
            HealthLog.asset_id == asset.id,
            HealthLog.review_status == ReviewStatus.CONFIRMED.value,
            HealthLog.observed_at < end,
        )
        .order_by(HealthLog.observed_at.desc(), HealthLog.id.desc())
        .limit(1)
    )
    if latest is None:
        days_since_inspect = float(NO_INSPECTION_SENTINEL_DAYS)
        last_code = float(status_code(None))
    else:
        days_since_inspect = float(max(0, (as_of - latest.observed_at.date()).days))
        last_code = float(status_code(latest.status))

    blocked_count = db.scalar(
        select(func.count())
        .select_from(HealthLog)
        .where(
            HealthLog.asset_id == asset.id,
            HealthLog.review_status == ReviewStatus.CONFIRMED.value,
            HealthLog.status == HealthStatus.BLOCKED.value,
            HealthLog.observed_at >= end - timedelta(days=90),
            HealthLog.observed_at < end,
        )
    )
    if asset_type_codes is None:
        type_code = db.scalar(select(AssetType.code).where(AssetType.id == asset.asset_type_id))
    else:
        type_code = asset_type_codes.get(asset.asset_type_id)
    if type_code is None:
        raise ValueError(f"Asset type {asset.asset_type_id} is missing")

    features = {
        "days_since_inspect": days_since_inspect,
        "blocked_count_90d": float(blocked_count or 0),
        "last_status_code": last_code,
        "rain_3d_mm": _weather_total(db, asset.campus_id, as_of, 3),
        "rain_7d_mm": _weather_total(db, asset.campus_id, as_of, 7),
        "asset_type_code": float(asset_type_code(type_code)),
    }
    return {name: float(features[name]) for name in FEATURE_NAMES}


def run_risk_scoring(
    db: Session,
    *,
    campus_id: int | None = None,
    scored_at: datetime | None = None,
    request=None,
    actor_user_id: int | None = None,
) -> RiskRun:
    timestamp = scored_at or datetime.now(UTC)
    as_of = timestamp.date()
    type_rows = db.execute(select(AssetType.id, AssetType.code)).all()
    type_codes = {row.id: row.code for row in type_rows}

    asset_query = select(Asset).where(Asset.is_active.is_(True))
    if campus_id is not None:
        asset_query = asset_query.where(Asset.campus_id == campus_id)
    assets = db.scalars(asset_query.order_by(Asset.id)).all()

    model = get_risk_model()
    weather_cache: dict[int, dict[str, int]] = {}
    predictions: list[tuple[Asset, RiskPrediction]] = []
    for asset in assets:
        features = build_asset_features(
            db,
            asset,
            as_of=as_of,
            asset_type_codes=type_codes,
        )
        coverage = weather_cache.get(asset.campus_id)
        if coverage is None:
            coverage = {
                "rain_3d_days_available": weather_days_available(db, asset.campus_id, as_of, 3),
                "rain_7d_days_available": weather_days_available(db, asset.campus_id, as_of, 7),
            }
            weather_cache[asset.campus_id] = coverage
        prediction = model.score(features)
        predictions.append((asset, prediction))

    existing = {
        score.asset_id: score
        for score in db.scalars(select(RiskScore).where(RiskScore.scored_at == timestamp)).all()
    }
    for asset, prediction in predictions:
        coverage = weather_cache.get(asset.campus_id, {})
        features = {
            **prediction.features,
            "provenance": {
                "source": prediction.source,
                "scored_as_of": as_of.isoformat(),
                "data_quality": {
                    **coverage,
                    "missing_weather_data": coverage.get("rain_3d_days_available", 0) < 3
                    or coverage.get("rain_7d_days_available", 0) < 7,
                },
            },
        }
        score = existing.get(asset.id)
        if score is None:
            db.add(
                RiskScore(
                    asset_id=asset.id,
                    scored_at=timestamp,
                    risk=prediction.risk,
                    top_factors=prediction.top_factors,
                    model_version=prediction.model_version,
                    features=features,
                )
            )
        else:
            score.risk = prediction.risk
            score.top_factors = prediction.top_factors
            score.model_version = prediction.model_version
            score.features = features

    model_version = predictions[-1][1].model_version if predictions else "rules-v1"
    source = predictions[-1][1].source if predictions else "rules"
    write_audit(
        db,
        request,
        action="risk.run",
        entity_type="risk_score",
        actor_user_id=actor_user_id,
        details={
            "campus_id": campus_id,
            "scored_at": timestamp.isoformat(),
            "scored_assets": len(predictions),
            "model_version": model_version,
            "source": source,
        },
    )
    db.commit()
    return RiskRun(
        scored_at=timestamp,
        model_version=model_version,
        source=source,
        scored_assets=len(predictions),
        campus_id=campus_id,
    )


def _latest_subquery():
    return (
        select(
            RiskScore.asset_id.label("asset_id"),
            func.max(RiskScore.scored_at).label("scored_at"),
        )
        .group_by(RiskScore.asset_id)
        .subquery()
    )


def latest_scores_query():
    latest = _latest_subquery()
    return (
        select(RiskScore, Asset)
        .join(
            latest,
            (RiskScore.asset_id == latest.c.asset_id) & (RiskScore.scored_at == latest.c.scored_at),
        )
        .join(Asset, Asset.id == RiskScore.asset_id)
    )


def list_latest_scores(
    db: Session,
    *,
    campus_id: int | None = None,
    min_risk: float | None = None,
    page: int = 1,
    page_size: int = 20,
    limit: int | None = None,
) -> tuple[list[tuple[RiskScore, Asset]], int]:
    latest = _latest_subquery()
    query = (
        select(RiskScore, Asset)
        .join(
            latest,
            (RiskScore.asset_id == latest.c.asset_id) & (RiskScore.scored_at == latest.c.scored_at),
        )
        .join(Asset, Asset.id == RiskScore.asset_id)
        .where(Asset.is_active.is_(True))
    )
    count_query = (
        select(func.count())
        .select_from(RiskScore)
        .join(
            latest,
            (RiskScore.asset_id == latest.c.asset_id) & (RiskScore.scored_at == latest.c.scored_at),
        )
        .join(Asset, Asset.id == RiskScore.asset_id)
        .where(Asset.is_active.is_(True))
    )
    if campus_id is not None:
        query = query.where(Asset.campus_id == campus_id)
        count_query = count_query.where(Asset.campus_id == campus_id)
    if min_risk is not None:
        query = query.where(RiskScore.risk >= min_risk)
        count_query = count_query.where(RiskScore.risk >= min_risk)
    total = int(db.scalar(count_query) or 0)
    query = query.order_by(RiskScore.risk.desc(), Asset.id)
    if limit is not None:
        rows = db.execute(query.limit(limit)).all()
    else:
        rows = db.execute(query.offset((page - 1) * page_size).limit(page_size)).all()
    return [(row[0], row[1]) for row in rows], total
