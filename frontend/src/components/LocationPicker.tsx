import { useEffect } from "react";
import {
  CircleMarker,
  MapContainer,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";

import type { Coordinate } from "../utils/geo";

const OSM_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

function ClickHandler({ onPick }: { onPick: (value: Coordinate) => void }) {
  useMapEvents({
    click(event) {
      onPick({
        latitude: event.latlng.lat,
        longitude: event.latlng.lng,
      });
    },
  });
  return null;
}

function CenterController({ center }: { center: Coordinate }) {
  const map = useMap();
  useEffect(() => {
    map.setView([center.latitude, center.longitude], map.getZoom(), {
      animate: true,
    });
  }, [center.latitude, center.longitude, map]);
  return null;
}

interface LocationPickerProps {
  center: Coordinate;
  value: Coordinate | null;
  onPick: (value: Coordinate) => void;
  height?: string;
}

export function LocationPicker({
  center,
  value,
  onPick,
  height = "18rem",
}: LocationPickerProps) {
  return (
    <div className="map-canvas" style={{ height }}>
      <MapContainer
        center={[center.latitude, center.longitude]}
        zoom={17}
        scrollWheelZoom={false}
        className="map-leaflet"
      >
        <TileLayer attribution={OSM_ATTRIBUTION} url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <CenterController center={center} />
        <ClickHandler onPick={onPick} />
        {value ? (
          <CircleMarker
            center={[value.latitude, value.longitude]}
            radius={10}
            pathOptions={{
              color: "#ffffff",
              weight: 3,
              fillColor: "#0f766e",
              fillOpacity: 0.95,
            }}
          />
        ) : null}
      </MapContainer>
    </div>
  );
}
