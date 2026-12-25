from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile

from app.api.deps import (
    CurrentPrincipal,
    DbSession,
    Principal,
    require_roles,
)
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import ai_limiter, enforce_rate_limit
from app.ml.classifier import decode_image, get_classifier
from app.ml.contracts import CLASS_NAMES
from app.ml.risk import get_risk_model
from app.models.enums import RoleName
from app.schemas.ai import AiClassifyResponse, AiModelStatusResponse, AiReloadResponse
from app.services.audit import write_audit
from app.services.readiness import model_status

router = APIRouter(prefix="/ai", tags=["ai"])
field_admin_only = require_roles(RoleName.FIELD_USER, RoleName.ADMIN)
FieldAdminPrincipal = Annotated[Principal, Depends(field_admin_only)]
admin_only = require_roles(RoleName.ADMIN)
AdminPrincipal = Annotated[Principal, Depends(admin_only)]


@router.get(
    "/models",
    response_model=AiModelStatusResponse,
    summary="Classifier and risk model availability and provenance",
)
def get_models(_: CurrentPrincipal) -> AiModelStatusResponse:
    settings = get_settings()
    status = model_status(settings)
    return AiModelStatusResponse(
        status=status["status"],
        photo_classifier=status["photo_classifier"],
        risk_model=status["risk_model"],
        classes=list(CLASS_NAMES),
        confidence_threshold=settings.ai_confidence_threshold,
    )


@router.post(
    "/classify",
    response_model=AiClassifyResponse,
    summary="Classify one image without persisting it",
)
async def classify(
    request: Request,
    principal: FieldAdminPrincipal,
    file: Annotated[UploadFile, File()],
) -> AiClassifyResponse:
    key = str(principal.user.id)
    enforce_rate_limit(ai_limiter, key, "Too many classification requests")
    ai_limiter.hit(key)

    settings = get_settings()
    raw = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    image = decode_image(raw, settings)
    result = get_classifier().classify_image(image, settings=settings)
    return AiClassifyResponse(
        service_status="ok",
        label=result.label,
        confidence=result.confidence,
        needs_review=result.needs_review,
        model_version=result.model_version,
        classes=list(CLASS_NAMES),
        probabilities=result.probabilities,
        demo=result.demo,
    )


@router.post(
    "/reload",
    response_model=AiReloadResponse,
    summary="Reload configured model artifacts",
)
def reload_models(
    request: Request,
    principal: AdminPrincipal,
    db: DbSession,
) -> AiReloadResponse:
    settings = get_settings()
    if not settings.photo_classifier_onnx_path and not settings.risk_model_path:
        raise AppError(
            503,
            "AI_UNAVAILABLE",
            "No model paths are configured; manual labelling and rules-v1 remain active.",
        )
    classifier = get_classifier().reload()
    risk = get_risk_model().reload()
    write_audit(
        db,
        request,
        action="ai.models.reload",
        entity_type="model",
        actor_user_id=principal.user.id,
        details={
            "photo_classifier_available": classifier["available"],
            "risk_model_available": risk["available"],
        },
    )
    db.commit()
    return AiReloadResponse(photo_classifier=classifier, risk_model=risk)
