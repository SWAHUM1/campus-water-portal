from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.schemas.system import HealthResponse, ReadinessResponse
from app.services.readiness import build_readiness

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness check",
    responses={503: {"description": "A critical dependency is unavailable"}},
)
def readiness():
    settings = get_settings()
    payload, ready = build_readiness(settings)
    if not ready:
        return JSONResponse(status_code=503, content=payload)
    return payload
