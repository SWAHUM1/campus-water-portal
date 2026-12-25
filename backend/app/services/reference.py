from typing import Any

from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import Point, mapping, shape

from app.core.errors import AppError
from app.models.reference import Campus


def point_wkt(latitude: float, longitude: float):
    return from_shape(Point(longitude, latitude), srid=4326)


def polygon_wkt(boundary: dict[str, Any]):
    try:
        geometry = shape(boundary)
    except Exception as exc:
        raise AppError(422, "VALIDATION_ERROR", "Boundary is not a valid GeoJSON geometry") from exc
    if geometry.geom_type != "Polygon":
        raise AppError(422, "VALIDATION_ERROR", "Campus boundary must be a GeoJSON Polygon")
    if geometry.is_empty:
        raise AppError(422, "VALIDATION_ERROR", "Campus boundary must not be empty")
    if not geometry.is_valid:
        raise AppError(422, "VALIDATION_ERROR", "Campus boundary polygon is invalid")
    return from_shape(geometry, srid=4326)


def geography_to_geojson(value) -> dict[str, Any] | None:
    if value is None:
        return None
    geometry = to_shape(value)
    return mapping(geometry)


def geography_to_point(value) -> tuple[float, float] | None:
    if value is None:
        return None
    point = to_shape(value)
    return point.y, point.x


def campus_to_read(campus: Campus) -> dict[str, Any]:
    center = geography_to_point(campus.center)
    return {
        "id": campus.id,
        "code": campus.code,
        "name": campus.name,
        "description": campus.description,
        "boundary": geography_to_geojson(campus.boundary),
        "center": ({"latitude": center[0], "longitude": center[1]} if center is not None else None),
        "default_zoom": campus.default_zoom,
        "is_active": campus.is_active,
        "total_known_assets": campus.total_known_assets,
        "created_at": campus.created_at,
        "updated_at": campus.updated_at,
    }
