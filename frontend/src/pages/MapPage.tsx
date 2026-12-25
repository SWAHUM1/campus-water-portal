import { useState } from "react";
import { Link } from "react-router-dom";

import { Alert } from "../components/Alert";
import { AssetMap, MapLegend } from "../components/AssetMap";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import {
  fetchAssetGeoJSON,
  fetchAssetTypes,
  fetchAssets,
  fetchCampuses,
} from "../services/resources";
import type { HealthStatus } from "../types/api";
import { boundsToBbox, type Coordinate, type MapBounds } from "../utils/geo";
import { titleCase } from "../utils/format";

const statusOptions: HealthStatus[] = ["clear", "partial", "blocked", "overflow"];

export function MapPage() {
  const { user } = useAuth();
  const canRegister = user?.role !== "viewer";
  const [campusId, setCampusId] = useState("");
  const [assetTypeId, setAssetTypeId] = useState("");
  const [status, setStatus] = useState("");
  const [bbox, setBbox] = useState<string | null>(null);
  const [mapBounds, setMapBounds] = useState<MapBounds | null>(null);

  const { data, error, loading, reload } = useApiData(async () => {
    const campusFilter = campusId ? Number(campusId) : undefined;
    const [campuses, assetTypes, geo, firstAsset] = await Promise.all([
      fetchCampuses(),
      fetchAssetTypes(),
      fetchAssetGeoJSON({
        campus_id: campusFilter,
        asset_type_id: assetTypeId ? Number(assetTypeId) : undefined,
        status: status || undefined,
        bbox: bbox ?? undefined,
        is_active: true,
      }),
      fetchAssets({
        page_size: 1,
        campus_id: campusFilter,
        is_active: true,
      }),
    ]);
    return {
      campuses: campuses.items.filter((campus) => campus.is_active),
      assetTypes: assetTypes.items.filter((type) => type.is_active),
      geo,
      firstAsset: firstAsset.items[0] ?? null,
    };
  }, [campusId, assetTypeId, status, bbox]);

  const selectedCampus = data?.campuses.find(
    (campus) => String(campus.id) === campusId,
  );
  const firstFeature = data?.geo.features[0];
  const center: Coordinate | null =
    selectedCampus?.center ??
    (firstFeature
      ? {
          latitude: firstFeature.geometry.coordinates[1],
          longitude: firstFeature.geometry.coordinates[0],
        }
      : data?.firstAsset?.location ?? null);

  return (
    <>
      <PageHeader
        title="Asset map"
        description="OpenStreetMap view of registered water assets, latest confirmed status, and open tickets."
        actions={
          canRegister ? (
            <Link className="button button-primary" to="/assets/new">
              Register asset
            </Link>
          ) : null
        }
      />

      <form className="filter-bar" onSubmit={(event) => event.preventDefault()}>
        <div className="form-field">
          <label className="form-label" htmlFor="map-campus">
            Campus
          </label>
          <select
            className="select"
            id="map-campus"
            value={campusId}
            onChange={(event) => setCampusId(event.target.value)}
          >
            <option value="">All campuses</option>
            {data?.campuses.map((campus) => (
              <option key={campus.id} value={campus.id}>
                {campus.name}
              </option>
            ))}
          </select>
        </div>
        <div className="form-field">
          <label className="form-label" htmlFor="map-type">
            Asset type
          </label>
          <select
            className="select"
            id="map-type"
            value={assetTypeId}
            onChange={(event) => setAssetTypeId(event.target.value)}
          >
            <option value="">All types</option>
            {data?.assetTypes.map((type) => (
              <option key={type.id} value={type.id}>
                {type.name}
              </option>
            ))}
          </select>
        </div>
        <div className="form-field">
          <label className="form-label" htmlFor="map-status">
            Latest status
          </label>
          <select
            className="select"
            id="map-status"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
          >
            <option value="">Any status</option>
            {statusOptions.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </select>
        </div>
        <button
          className="button button-secondary"
          type="button"
          disabled={!mapBounds}
          onClick={() => {
            if (mapBounds) setBbox(boundsToBbox(mapBounds));
          }}
        >
          Filter to map area
        </button>
        {bbox ? (
          <button
            className="button button-ghost"
            type="button"
            onClick={() => setBbox(null)}
          >
            Clear area filter
          </button>
        ) : null}
      </form>

      {loading ? <LoadingPanel label="Loading map assets" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Map assets are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Campus map</h2>
              <p className="card-subtitle">
                {data.geo.features.length} asset
                {data.geo.features.length === 1 ? "" : "s"} in this view. Map data ©
                OpenStreetMap contributors.
              </p>
            </div>
            <MapLegend />
          </div>
          <div className="card-body stack">
            {bbox ? (
              <Alert tone="info">
                Showing assets inside the selected map area. Use “Clear area filter” to
                return to the campus-wide view.
              </Alert>
            ) : null}
            {data.geo.features.length === 0 ? (
              <Alert tone="info">
                No assets match the current filters. The map remains available for panning
                and area filtering.
              </Alert>
            ) : null}
            {center ? (
              <AssetMap
                center={center}
                features={data.geo.features}
                height="32rem"
                onBoundsChange={setMapBounds}
              />
            ) : (
              <EmptyState
                mark="⌖"
                title="No mappable assets yet"
                description="Register an asset with coordinates, or ask an admin to configure a campus map centre."
                action={
                  canRegister ? (
                    <Link className="button button-primary" to="/assets/new">
                      Register the first asset
                    </Link>
                  ) : null
                }
              />
            )}
          </div>
        </section>
      ) : null}
    </>
  );
}
