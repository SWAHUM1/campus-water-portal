from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.system import MetaResponse
from app.services.readiness import model_status

router = APIRouter(tags=["system"])


@router.get("/meta", response_model=MetaResponse, summary="Application metadata")
def meta() -> MetaResponse:
    settings = get_settings()
    ai_status = model_status(settings)
    return MetaResponse(
        name=settings.app_name,
        version=settings.app_version,
        api_version="v1",
        environment=settings.app_env,
        ai=ai_status,
        storage={
            "backend": settings.storage_backend,
            "configured": settings.storage_configured,
        },
        features={
            "authentication": True,
            "assets": True,
            "health_logs": True,
            "photo_upload": True,
            "tickets": True,
            "maintenance": True,
            "notifications": True,
            "audit": True,
            "ai_classification": ai_status["photo_classifier"]["available"],
            "risk_scoring": True,
            "hotspots": True,
            "duplicates": True,
            "analytics": True,
            "weather": True,
            "email_notifications": settings.email_configured,
            "scheduled_jobs": settings.scheduler_enabled,
        },
    )
