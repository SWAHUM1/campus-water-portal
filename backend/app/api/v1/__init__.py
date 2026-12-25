from fastapi import APIRouter

from app.api.v1 import (
    ai,
    analytics,
    asset_types,
    assets,
    audit,
    auth,
    campuses,
    duplicates,
    health_logs,
    hotspots,
    maintenance,
    notifications,
    photos,
    risk,
    system,
    tickets,
    users,
    weather,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(campuses.router)
api_router.include_router(asset_types.router)
api_router.include_router(assets.router)
api_router.include_router(health_logs.router)
api_router.include_router(photos.router)
api_router.include_router(ai.router)
api_router.include_router(risk.router)
api_router.include_router(analytics.router)
api_router.include_router(hotspots.router)
api_router.include_router(duplicates.router)
api_router.include_router(tickets.router)
api_router.include_router(maintenance.router)
api_router.include_router(notifications.router)
api_router.include_router(audit.router)
api_router.include_router(weather.router)
