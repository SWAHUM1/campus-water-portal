import ipaddress
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.api.v1 import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.services.jobs import SchedulerHandle, start_scheduler, stop_scheduler

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


def validate_runtime_settings(settings: Settings) -> None:
    if settings.rate_limit_backend not in {"memory", "redis"}:
        raise RuntimeError("RATE_LIMIT_BACKEND must be 'memory' or 'redis'")
    if settings.rate_limit_backend == "redis" and not settings.redis_url:
        raise RuntimeError("REDIS_URL must be set when RATE_LIMIT_BACKEND=redis")
    if settings.web_concurrency > 1 and not settings.rate_limit_is_shared:
        raise RuntimeError(
            "The in-process rate limiter is not safe for multiple workers. "
            "Set WEB_CONCURRENCY=1 or configure RATE_LIMIT_BACKEND=redis with REDIS_URL "
            "before scaling out."
        )
    for entry in settings.trusted_proxy_list:
        try:
            ipaddress.ip_network(entry, strict=False)
        except ValueError as error:
            raise RuntimeError(
                f"TRUSTED_PROXY_IPS entry is not a valid IP or CIDR: {entry}"
            ) from error


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_runtime_settings(settings)
    _ = settings.jwt_secret_key
    if settings.is_production and not settings.cookie_secure:
        raise RuntimeError("COOKIE_SECURE must be true in production")
    logger.info(
        "Starting %s v%s in %s mode",
        settings.app_name,
        settings.app_version,
        settings.app_env,
    )
    logger.info(
        "AI status: photo=%s risk=%s",
        settings.photo_classifier_available,
        settings.risk_model_available,
    )
    scheduler: SchedulerHandle | None = None
    if settings.scheduler_enabled:
        try:
            scheduler = start_scheduler(settings)
        except Exception:
            logger.exception("Scheduler failed to start")
    yield
    stop_scheduler(scheduler)
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Campus Water Body and Drainage Health Log Portal API. "
            "Phase 8 adds analytics, Open-Meteo weather, notifications, and scheduled jobs."
        ),
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Added innermost first; CORS is added last so it remains outermost.
    app.add_middleware(SecurityHeadersMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health",
        }

    return app


app = create_app()
