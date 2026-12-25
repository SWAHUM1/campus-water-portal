import { latLngBounds } from "leaflet";
import { useEffect, useRef } from "react";
import {
  CircleMarker,
  MapContainer,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import { Link } from "react-router-dom";

import type { AssetFeature, HealthStatus } from "../types/api";
import type { Coordinate, MapBounds } from "../utils/geo";
import { formatDateTime, formatRisk, titleCase } from "../utils/format";

const OSM_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

const statusColors: Record<HealthStatus, string> = {
  clear: "#0f766e",
  partial: "#d97706",
  blocked: "#dc2626",
  overflow: "#7c3aed",
};

function markerColor(status: HealthStatus | null): string {
  return status ? statusColors[status] : "#64748b";
}

function MapController({
  center,
  features,
}: {
  center: Coordinate;
  features: AssetFeature[];
}) {
  const map = useMap();
  const signature = features
    .map((feature) => feature.properties.asset_id)
    .join(",");

  useEffect(() => {
    if (features.length > 0) {
      const bounds = latLngBounds(
        features.map((feature) => [
          feature.geometry.coordinates[1],
          feature.geometry.coordinates[0],
        ]),
      );
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 17 });
      return;
    }
    map.setView([center.latitude, center.longitude], 16);
  }, [center.latitude, center.longitude, features, map, signature]);

  return null;
}

function BoundsWatcher({
  onBoundsChange,
}: {
  onBoundsChange?: (bounds: MapBounds) => void;
}) {
  const callbackRef = useRef(onBoundsChange);
  callbackRef.current = onBoundsChange;

  const map = useMapEvents({
    moveend() {
      const callback = callbackRef.current;
      if (callback) {
        const bounds = map.getBounds();
        callback({
          south: bounds.getSouth(),
          west: bounds.getWest(),
          north: bounds.getNorth(),
          east: bounds.getEast(),
        });
      }
    },
  });

  useEffect(() => {
    const callback = callbackRef.current;
    if (!callback) return;
    const bounds = map.getBounds();
    callback({
      south: bounds.getSouth(),
      west: bounds.getWest(),
      north: bounds.getNorth(),
      east: bounds.getEast(),
    });
  }, [map]);

  return null;
}

export interface AssetMapProps {
  center: Coordinate;
  features: AssetFeature[];
  height?: string;
  zoom?: number;
  onBoundsChange?: (bounds: MapBounds) => void;
  showPopups?: boolean;
}

export function AssetMap({
  center,
  features,
  height = "28rem",
  zoom = 16,
  onBoundsChange,
  showPopups = true,
}: AssetMapProps) {
  return (
    <div className="map-canvas" style={{ height }}>
      <MapContainer
        center={[center.latitude, center.longitude]}
        zoom={zoom}
        scrollWheelZoom
        className="map-leaflet"
      >
        <TileLayer attribution={OSM_ATTRIBUTION} url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <MapController center={center} features={features} />
        <BoundsWatcher onBoundsChange={onBoundsChange} />
        {features.map((feature) => {
          const [longitude, latitude] = feature.geometry.coordinates;
          const properties = feature.properties;
          return (
            <CircleMarker
              key={properties.asset_id}
              center={[latitude, longitude]}
              radius={9}
              pathOptions={{
                color: "#ffffff",
                weight: 2,
                fillColor: markerColor(properties.latest_status),
                fillOpacity: 0.92,
              }}
            >
              {showPopups ? (
                <Popup>
                  <div className="map-popup">
                    <strong>{properties.name}</strong>
                    <span className="mono">{properties.asset_code}</span>
                    <span>
                      {titleCase(properties.asset_type)} ·{" "}
                      {properties.latest_status
                        ? titleCase(properties.latest_status)
                        : "Not logged"}
                    </span>
                    <span>
                      Risk {formatRisk(properties.risk)} · Updated{" "}
                      {formatDateTime(properties.latest_status_at)}
                    </span>
                    <Link to={`/assets/${properties.asset_id}`}>Open asset</Link>
                  </div>
                </Popup>
              ) : null}
            </CircleMarker>
          );
        })}
      </MapContainer>
    </div>
  );
}

export function MapLegend() {
  return (
    <div className="map-legend" aria-label="Map status legend">
      {(["clear", "partial", "blocked", "overflow"] as HealthStatus[]).map(
        (status) => (
          <span key={status}>
            <i style={{ background: statusColors[status] }} />
            {titleCase(status)}
          </span>
        ),
      )}
      <span>
        <i style={{ background: "#64748b" }} />
        Not logged
      </span>
    </div>
  );
}
