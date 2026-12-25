export interface Coordinate {
  latitude: number;
  longitude: number;
}

export interface MapBounds {
  south: number;
  west: number;
  north: number;
  east: number;
}

export function boundsToBbox(bounds: MapBounds): string {
  return [bounds.west, bounds.south, bounds.east, bounds.north]
    .map((value) => value.toFixed(6))
    .join(",");
}

export function isValidCoordinate(value: Coordinate | null): value is Coordinate {
  return (
    value !== null &&
    Number.isFinite(value.latitude) &&
    Number.isFinite(value.longitude) &&
    value.latitude >= -90 &&
    value.latitude <= 90 &&
    value.longitude >= -180 &&
    value.longitude <= 180
  );
}
