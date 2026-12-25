from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentPrincipal, DbSession
from app.core.errors import AppError
from app.models.reference import Campus
from app.schemas.hotspots import HotspotAsset, HotspotRead, HotspotResponse
from app.services.hotspots import Hotspot, find_hotspots

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _asset_rows(hotspot: Hotspot) -> list[HotspotAsset]:
    seen: dict[int, HotspotAsset] = {}
    for event in hotspot.events:
        seen.setdefault(
            event.asset_id,
            HotspotAsset(
                asset_id=event.asset_id,
                asset_code=event.asset_code,
                asset_name=event.asset_name,
            ),
        )
    return [seen[key] for key in sorted(seen)]


@router.get(
    "/hotspots",
    response_model=HotspotResponse,
    summary="Confirmed blocked/overflow clusters (DBSCAN, haversine)",
)
def hotspots(
    db: DbSession,
    _: CurrentPrincipal,
    campus_id: Annotated[int | None, Query()] = None,
    days: Annotated[int, Query(ge=7, le=365)] = 90,
    eps_m: Annotated[float | None, Query(ge=5, le=500)] = None,
    min_samples: Annotated[int | None, Query(ge=2, le=50)] = None,
) -> HotspotResponse:
    if campus_id is not None and db.get(Campus, campus_id) is None:
        raise AppError(404, "NOT_FOUND", "Campus not found")
    items, meta = find_hotspots(
        db,
        campus_id=campus_id,
        days=days,
        eps_m=eps_m,
        min_samples=min_samples,
    )
    rendered = []
    for index, hotspot in enumerate(items, start=1):
        latest = max(event.observed_at for event in hotspot.events)
        assets = _asset_rows(hotspot)
        rendered.append(
            HotspotRead(
                cluster_id=f"hotspot-{index}",
                centroid_latitude=hotspot.centroid_latitude,
                centroid_longitude=hotspot.centroid_longitude,
                radius_m=hotspot.radius_m,
                event_count=len(hotspot.events),
                asset_count=len(assets),
                blocked_count=hotspot.blocked_count,
                overflow_count=hotspot.overflow_count,
                latest_observed_at=latest,
                assets=assets,
            )
        )
    return HotspotResponse(
        items=rendered,
        total=len(rendered),
        days=days,
        eps_m=float(meta["eps_m"]),
        min_samples=int(meta["min_samples"]),
        event_count=int(meta["event_count"]),
    )
