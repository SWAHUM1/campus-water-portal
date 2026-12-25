from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import CurrentPrincipal, DbSession, Principal, require_roles
from app.core.errors import AppError
from app.models.assets import Asset
from app.models.enums import RoleName
from app.models.reference import Campus
from app.schemas.risk import (
    RiskModelResponse,
    RiskRankingResponse,
    RiskRunRequest,
    RiskRunResponse,
    RiskScoreRead,
    risk_band,
)
from app.services.readiness import model_status
from app.services.risk_scoring import list_latest_scores, run_risk_scoring

router = APIRouter(prefix="/risk", tags=["risk"])
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


def _score_read(score, asset: Asset) -> RiskScoreRead:
    return RiskScoreRead(
        asset_id=asset.id,
        asset_code=asset.asset_code,
        asset_name=asset.name,
        campus_id=asset.campus_id,
        asset_type_id=asset.asset_type_id,
        risk=score.risk,
        risk_band=risk_band(score.risk),
        scored_at=score.scored_at,
        model_version=score.model_version,
        top_factors=score.top_factors or {},
        features=score.features or {},
    )


@router.get(
    "/ranking",
    response_model=RiskRankingResponse,
    summary="Latest risk ranking by predicted blockage probability",
)
def ranking(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: int | None = None,
    min_risk: float | None = Query(default=None, ge=0.0, le=1.0),
    limit: int = Query(default=20, ge=1, le=200),
) -> RiskRankingResponse:
    rows, total = list_latest_scores(
        db,
        campus_id=campus_id,
        min_risk=min_risk,
        limit=limit,
    )
    items = [_score_read(score, asset) for score, asset in rows]
    return RiskRankingResponse(
        items=items,
        total=total,
        scored_at=items[0].scored_at if items else None,
        model_version=items[0].model_version if items else None,
    )


@router.get(
    "/scores/latest",
    response_model=RiskRankingResponse,
    summary="Latest stored risk score per active asset",
)
def latest_scores(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: int | None = None,
    min_risk: float | None = Query(default=None, ge=0.0, le=1.0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> RiskRankingResponse:
    rows, total = list_latest_scores(
        db,
        campus_id=campus_id,
        min_risk=min_risk,
        page=page,
        page_size=page_size,
    )
    items = [_score_read(score, asset) for score, asset in rows]
    return RiskRankingResponse(
        items=items,
        total=total,
        scored_at=items[0].scored_at if items else None,
        model_version=items[0].model_version if items else None,
    )


@router.get(
    "/model",
    response_model=RiskModelResponse,
    summary="Risk model availability, provenance, and feature contract",
)
def get_risk_model_info(_: CurrentPrincipal) -> RiskModelResponse:
    from app.core.config import get_settings
    from app.ml.contracts import FEATURE_NAMES
    from app.ml.risk import RULES_MODEL_VERSION

    status = model_status(get_settings())
    return RiskModelResponse(
        risk_model=status["risk_model"],
        photo_classifier=status["photo_classifier"],
        feature_names=list(FEATURE_NAMES),
        fallback_version=RULES_MODEL_VERSION,
    )


@router.post(
    "/run",
    response_model=RiskRunResponse,
    summary="Score all active assets (admin)",
)
def run(
    payload: RiskRunRequest,
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> RiskRunResponse:
    if payload.campus_id is not None and db.get(Campus, payload.campus_id) is None:
        raise AppError(404, "NOT_FOUND", "Campus not found")
    result = run_risk_scoring(
        db,
        campus_id=payload.campus_id,
        scored_at=payload.scored_at,
        request=request,
        actor_user_id=principal.user.id,
    )
    return RiskRunResponse(
        scored_at=result.scored_at,
        model_version=result.model_version,
        source=result.source,
        scored_assets=result.scored_assets,
        campus_id=result.campus_id,
    )
